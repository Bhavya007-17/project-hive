"""The model client: one question to the one model of a job, with a time limit, a share of the service and a record.

There is no second model and no second address. The same question goes out again only when no model has read it: the
service had no room, it did not take a schema, or the copy of the veto model behind the address was down. `ask` always
comes back with a result; a caller that may ask once more does that itself.
"""

import asyncio
import base64
import copy
import json
import logging
import re
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager, nullcontext
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from . import model_wire
from .model_slots import Keys, SlotReader
from .model_types import ModelAnswer, ModelAsk

log = logging.getLogger(__name__)

SLOW_S = 90.0  # start value of the margin M-slow
QUIET_S = 180.0  # start value of the margin M-quiet
# GLM-5.3 can wait 9 minutes in the campus queue (desktop/executive/TASK.md), then answers within the usual 3. Chosen.
CHECKER_QUIET_S = 720.0
BUSY_WAITS_S = (2.0, 4.0, 8.0)  # chosen; used when the service does not say how long to wait
SHORTEST_WAIT_S = 1.0  # chosen; also when the service asks for less, so that a full service does not get a flood of repeats
TICK_S = 0.25  # chosen; how often a running call looks at the clock
VETO_NO_BELOW, VETO_YES_FROM = 0.2, 0.7  # guessed, from the example model_call--veto-held; labeled frames will set them
VETO_BODY_BYTES = 8 * 1024 * 1024  # ARC's limit for one request to the decision address
ANSWER_BYTES = 16 * 1024 * 1024  # chosen; far more than any answer, and little enough to hold in memory
TEXT_CHARS = 80_000  # hive.model_call/v1: saw.text and answer
REASON_CHARS = 2000  # hive.model_call/v1: reason
NO_TEXT = "(no text)"  # hive.model_call/v1 takes no empty text


@dataclass(frozen=True)
class Shares:
    """How many calls one program may have running. ARC allows 20 for one user, 10 on one model and 4 on the veto
    model; four programs share that."""

    total: int = 4
    per_model: int = 2
    veto: int = 1


SHARES = Shares()


class _Gates:
    def __init__(self, shares: Shares) -> None:
        self._shares = shares
        self._total = asyncio.Semaphore(shares.total)
        self._veto = asyncio.Semaphore(shares.veto)
        self._models: dict[tuple[str, str], asyncio.Semaphore] = {}

    @asynccontextmanager
    async def share(self, slot: dict, job: str) -> AsyncIterator[None]:
        """Waits for the model first and for the total last, so a busy model holds up no other."""
        # The campus service has the thinking level in the model's name, and nothing says that the levels have limits of
        # their own. So they share the share of their model.
        key = (slot["endpoint"].removesuffix("/"), slot["model_id"].partition("-thinking-")[0])
        model = self._models.setdefault(key, asyncio.Semaphore(self._shares.per_model))
        async with self._veto if job == "veto" else nullcontext(), model, self._total:
            yield


class _Numbers:
    """The running number of a call. It goes on after a restart, because a number counts once in a mission."""

    def __init__(self) -> None:
        self._last = 0
        self._files: set[Path] = set()

    def next(self, calls_file: Path | None) -> int:
        if calls_file is not None and calls_file not in self._files:
            self._files.add(calls_file)
            self._last = max(self._last, _last_number(calls_file))
        self._last += 1
        return self._last


def _last_number(calls_file: Path) -> int:
    try:
        text = calls_file.read_text("utf-8", errors="replace") if calls_file.is_file() else ""
    except OSError as wrong:  # the question goes out all the same; _keep then says what could not be kept
        log.error("The model calls in %s cannot be read: %s", calls_file.name, wrong)
        text = ""
    return max((int(number) for number in re.findall(r'"call_id": "[^"]*\.c([0-9]+)"', text)), default=0)


@dataclass
class _Call:
    ask: ModelAsk
    slot: dict
    call_id: str
    sent_at: float
    started: float  # on the steady clock
    reader: model_wire.StreamReader = field(default_factory=model_wire.StreamReader)
    busy: str = ""  # what the service said when it had no room


class ModelClient:
    def __init__(self, caller: str, slots: SlotReader, keys: Keys, *, clock: Any = time,
                 http: httpx.AsyncClient | None = None, on_slow: Callable[[ModelAsk], None] | None = None,
                 shares: Shares = SHARES, slow_s: float = SLOW_S, quiet_s: float = QUIET_S) -> None:
        self._caller = caller
        self._slots = slots
        self._keys = keys
        self._clock = clock
        self._owns_http = http is None
        # trust_env off: no proxy and no .netrc gets between Hive and the address of the slot.
        self._http = http or httpx.AsyncClient(timeout=None, trust_env=False)
        self._on_slow = on_slow
        self._slow_s, self._quiet_s = slow_s, quiet_s
        self._gates = _Gates(shares)
        self._numbers = _Numbers()
        self._plain_json: set[tuple[str, str]] = set()  # models that refused `json_schema`

    def with_slots(self, slots: SlotReader) -> "ModelClient":
        """The same client with other slots, to test a choice. It counts against the same shares."""
        other = copy.copy(self)
        other._slots, other._owns_http, other._on_slow = slots, False, None
        return other

    async def aclose(self) -> None:
        if self._owns_http:
            await self._http.aclose()

    async def ask(self, ask: ModelAsk) -> ModelAnswer:
        """One answer, or the reason why there is none. Never raises for a failing service."""
        slot = self._slots.slot(ask.job, ask.robot_id)
        if slot is None:
            return ModelAnswer("refused", reason=f"No model is chosen for the job {ask.job}.")
        if not self._keys.has(slot["endpoint"]):
            return ModelAnswer("refused", reason=f"There is no key for {slot['endpoint']} on this computer.")
        if len(model_wire.pictures(ask.messages)) > model_wire.MAX_PICTURES:
            return ModelAnswer("refused", reason=f"A question may hold at most {model_wire.MAX_PICTURES} pictures.")
        async with self._gates.share(slot, ask.job):
            return await self._timed(slot, ask)

    async def _timed(self, slot: dict, ask: ModelAsk) -> ModelAnswer:
        """Runs one call on Hive's own clock. A network time limit would never fire while words trickle in."""
        call = _Call(ask, slot, f"{self._caller}.c{self._numbers.next(ask.calls_file)}", self._clock.time(),
                     self._clock.monotonic())
        talk = asyncio.create_task(self._talk(call))
        answer = ModelAnswer("dropped")
        try:
            answer = await self._watch(call, talk)
        finally:
            talk.cancel()
            await asyncio.gather(talk, return_exceptions=True)
            record = self._record(call, answer)
            if ask.calls_file is not None:
                _keep(ask.calls_file, record, model_wire.pictures(ask.messages))
        return ModelAnswer(answer.result, answer.text, answer.data, answer.reason, record)

    async def _watch(self, call: _Call, talk: asyncio.Task[ModelAnswer]) -> ModelAnswer:
        quiet_s = max(self._quiet_s, CHECKER_QUIET_S) if call.ask.job == "code_checker" else self._quiet_s
        told = False
        while not talk.done():
            age = self._clock.monotonic() - call.started
            if age >= quiet_s:
                return ModelAnswer("quiet", reason=self._keys.clean(
                    f"No complete answer after {quiet_s:.0f} s. {call.busy}"))
            if age >= self._slow_s and not told:
                told = True
                if self._on_slow:
                    self._on_slow(call.ask)
            await asyncio.wait({talk}, timeout=TICK_S)
        return talk.result()

    async def _talk(self, call: _Call) -> ModelAnswer:
        try:
            return await self._send(call)
        except (httpx.HTTPError, httpx.StreamError, httpx.InvalidURL) as wrong:
            words = self._keys.clean(f"{type(wrong).__name__}: {wrong}".removesuffix(": "))
            return ModelAnswer("quiet", reason=words)

    async def _send(self, call: _Call) -> ModelAnswer:
        slot, veto = call.slot, call.ask.job == "veto"
        url = slot["endpoint"].removesuffix("/") + ("/systemone" if veto else "/chat/completions")
        name = (slot["endpoint"].removesuffix("/"), slot["model_id"])
        busy, was_down = 0, False
        while True:
            with_schema = not veto and call.ask.schema is not None and name not in self._plain_json
            body = self._body(call, with_schema)
            if veto and len(json.dumps(body)) > VETO_BODY_BYTES:
                return ModelAnswer("refused", reason="The pictures are too big for one request; ARC takes 8 MiB.")
            async with self._http.stream("POST", url, json=body, headers=self._keys.header(slot["endpoint"]),
                                         timeout=None, follow_redirects=False) as response:
                if response.status_code == 200:
                    return await (self._read_score(response) if veto else self._read_text(call, response))
                text = await _text(response)
            status, said = response.status_code, _json(text)
            words = self._keys.clean(f"HTTP {status}: {model_wire.error_text(said) or text or response.reason_phrase}")
            # The decision address says 503 when a question waited 30 s without a start; nothing was answered yet.
            if status == 429 or (veto and status == 503):
                call.busy = f"The service had no room: {words}"
                asked_s = model_wire.retry_after(response.headers.get("Retry-After"), said)
                await self._pause(max(asked_s or BUSY_WAITS_S[min(busy, len(BUSY_WAITS_S) - 1)], SHORTEST_WAIT_S))
                busy += 1
            elif veto and status == 502 and not was_down:
                was_down = True  # this copy of the veto model is down, so the question may reach another one; once
            elif with_schema and status in (400, 422) and re.search(r"response_format|schema", text):
                self._plain_json.add(name)  # the request was turned down before any model ran
            elif status in (401, 403):
                said_text = model_wire.error_text(said) or text
                return ModelAnswer("refused", reason=self._keys.clean(
                    model_wire.key_refusal(slot["endpoint"], status, said_text)))
            else:
                return ModelAnswer("quiet" if status >= 500 else "refused", reason=words)

    def _body(self, call: _Call, with_schema: bool) -> dict:
        model_id = call.slot["model_id"]
        if call.ask.job == "veto":
            return model_wire.decision_body(model_id, call.ask)
        # The campus service has the thinking level in the model's name (hive.model_slot/v1, thinking).
        thinking = None if call.slot["runs_on"] == "campus" else call.slot.get("thinking")
        return model_wire.chat_body(model_id, call.ask, thinking, with_schema)

    async def _pause(self, seconds: float) -> None:
        until = self._clock.monotonic() + seconds
        while (left := until - self._clock.monotonic()) > 0:
            await asyncio.sleep(min(left, TICK_S))

    async def _read_text(self, call: _Call, response: httpx.Response) -> ModelAnswer:
        reader = call.reader
        async for line in _lines(response):
            reader.feed(line)
            if reader.ended or reader.error:
                break
        if not reader.done:
            return ModelAnswer("quiet", reason=self._keys.clean(reader.error or "The answer broke off before its end."))
        text = reader.text
        data = None if call.ask.schema is None else model_wire.read_json(text)
        if self._keys.shown_in(f"{text} {data}"):  # also when the JSON text spells it with escapes
            return ModelAnswer("unreadable", reason="The answer repeated a key, so it was not kept.")
        if reader.cut:
            return ModelAnswer("unreadable", text, reason=f"The answer was cut at {call.ask.max_output} tokens.")
        if not text.strip():
            return ModelAnswer("unreadable", text, reason="The answer was empty.")
        if call.ask.schema is None:
            return ModelAnswer("answered", text)
        if data is None:
            return ModelAnswer("unreadable", text, reason="The answer is not one JSON object.")
        return ModelAnswer("answered", text, data)

    async def _read_score(self, response: httpx.Response) -> ModelAnswer:
        text = await _text(response)
        score = model_wire.read_decision(_json(text))
        if score is None:
            return ModelAnswer("unreadable", self._keys.clean(text), reason="The answer holds no number from 0 to 1.")
        return ModelAnswer("answered", data={"yes_score": score, "no_below": VETO_NO_BELOW, "yes_from": VETO_YES_FROM})

    def _record(self, call: _Call, answer: ModelAnswer) -> dict:
        """hive.model_call/v1. Only what is known goes in; the key is never known here."""
        ask, slot, data = call.ask, call.slot, answer.data or {}
        said = "\n\n".join(model_wire.texts(m for m in ask.messages if m.get("role") != "system"))
        record = {
            "schema": "hive.model_call/v1", "call_id": call.call_id, "job": ask.job, "attempt_id": ask.attempt_id,
            "step": ask.step, "vote": ask.vote, "model_id": slot["model_id"],
            "model_ran": self._keys.clean(call.reader.model_ran or "")[:120] or None, "endpoint": slot["endpoint"],
            "thinking": slot.get("thinking"), "prompt_version": ask.prompt_version, "sent_at": call.sent_at,
            "ended_at": max(self._clock.time(), call.sent_at), **model_wire.tokens(call.reader.usage),
            "saw": {"text": said[-TEXT_CHARS:] or NO_TEXT},  # the end holds the newest question
            "result": answer.result,
        }
        if ask.calls_file is not None and (pictures := _picture_entries(call)):
            record["saw"]["pictures"] = pictures
        if ask.job == "veto":
            record |= data
        elif answer.result in ("answered", "unreadable"):
            record["answer"] = answer.text[:TEXT_CHARS] or NO_TEXT
            if isinstance(data.get("reason"), str) and data["reason"]:
                record["reason"] = data["reason"][:REASON_CHARS]
        return {name: value for name, value in record.items() if value is not None}


async def _pieces(response: httpx.Response) -> AsyncIterator[bytes]:
    size = 0
    async for piece in response.aiter_bytes():
        size += len(piece)
        if size > ANSWER_BYTES:
            raise httpx.StreamError(f"The answer is larger than {ANSWER_BYTES} bytes.")
        yield piece


async def _text(response: httpx.Response) -> str:
    """The body as UTF-8, whatever character set its header names: Python also has codecs that give no text at all."""
    return b"".join([piece async for piece in _pieces(response)]).decode("utf-8", "replace")


async def _lines(response: httpx.Response) -> AsyncIterator[str]:
    """httpx's aiter_lines also cuts at U+2028 and U+0085, which may stand inside the JSON text of a piece."""
    begun: list[bytes] = []
    async for piece in _pieces(response):
        *ends, rest = piece.split(b"\n")
        for end in ends:
            yield b"".join([*begun, end]).decode("utf-8", "replace")
            begun.clear()
        begun.append(rest)
    yield b"".join(begun).decode("utf-8", "replace")


def _json(text: str) -> Any:
    try:
        return json.loads(text)
    except (ValueError, RecursionError):
        return None


def _picture_entries(call: _Call) -> list[dict]:
    """The name of each picture inside the mission folder, with the stored observation it was made from."""
    entries = []
    for number, url in enumerate(model_wire.pictures(call.ask.messages), 1):
        kind = "png" if url.startswith("data:image/png") else "jpg"
        entry = {"path": f"calls/pictures/{call.call_id}-{number}.{kind}"}
        observation = call.ask.pictures[number - 1] if number <= len(call.ask.pictures) else ""
        entries.append(entry | ({"observation_id": observation} if re.fullmatch(r"o[0-9]+", observation) else {}))
    return entries


def _keep(calls_file: Path, record: dict, urls: list[str]) -> None:
    """One line in calls/<caller>.jsonl, and the pictures beside it. A full disk must not stop a mission."""
    try:
        folder = calls_file.parent / "pictures"
        folder.mkdir(parents=True, exist_ok=True)
        with calls_file.open("ab+") as file:
            if file.tell():
                file.seek(-1, 2)
                if file.read(1) != b"\n":  # a line that a crash cut off
                    file.write(b"\n")
            file.write(json.dumps(record, ensure_ascii=False).encode() + b"\n")
        # The line first: a picture that cannot be written must not lose the record.
        for entry, url in zip(record["saw"].get("pictures", []), urls, strict=False):
            (folder / Path(entry["path"]).name).write_bytes(base64.b64decode(url.partition(",")[2]))
    except (OSError, ValueError) as wrong:
        log.error("The model call %s was not kept in full: %s", record["call_id"], wrong)
