"""A pretend campus model service, so that tests need no key, no VPN and no model.

It speaks what Hive uses of the campus service: the model list, chat answers (streamed or not), the `/messages` address
and the decision address `/systemone`. It refuses what the real one refuses: too many calls, a wrong key, no VPN. The
forms and limits are from https://docs.arc.vt.edu/ai/011_llm_api_arc_vt_edu.html, read on December 27, 2026. Every answer
is made up. A test that passes here says nothing about the real service or about any model.

In a test:   with PretendCampus(answer=my_answers) as campus: ... campus.endpoint, campus.keys()
By hand:     uv run python -m hive_models.pretend_campus --port 8791
"""

import argparse
import json
import os
import threading
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from hive_common.model_slots import Keys
from hive_common.model_wire import FORM_WORDS, texts

PRETEND_KEY = "pretend-key"  # the only key it takes, so nobody has a reason to give it a real one
VETO_MODEL = "decision.vllm-sr/d3-mini"
DEEPSEEK, GLM = "DeepSeek-V4.1-Flash", "GLM-5.3"
MODELS = (DEEPSEEK, f"{DEEPSEEK}-thinking-low", f"{DEEPSEEK}-thinking-max", GLM, f"{GLM}-thinking-high",
          "gpt-oss-120b", "gpt-oss-120b-thinking-low", "gpt-oss-120b-thinking-high", VETO_MODEL)
UNSTREAMED_TOKENS = 8000  # ARC's limit for an answer that is not streamed
BODY_BYTES = 8 * 1024 * 1024  # ARC's limit for one request to the decision address
MAX_PICTURES = 8
PICTURE_TOKENS = 206  # one picture of 640 x 480 for DeepSeek-V4.1-Flash
CHARS_PER_TOKEN = 4  # rough; only for the made-up token counts
# The words of the VPN refusal are the real ones, seen on December 27, 2026. The other two are made up.
REFUSALS = {
    "vpn": (403, "API access is restricted to the VT Campus VPN. Please connect to the VPN and retry."),
    "wrong_key": (401, "Your session has expired or the token is invalid."),
    "switched_off": (403, "Use of API keys is not enabled for this account."),
}


@dataclass(frozen=True)
class Limits:
    """How many calls one person may have running at the campus service."""

    total: int = 20
    per_model: int = 10
    veto: int = 4


@dataclass(frozen=True)
class Reply:
    """One made-up answer. A `status` other than 200 is an error with `error` as its words."""

    text: str = ""
    tool: tuple[str, dict] | None = None  # name and arguments of a tool call
    score: float = 0.9  # only the decision address: the number for yes
    thinking: str = ""
    thinking_tokens: int = 0  # written before the first word of the answer; they count against max_tokens
    delay_s: float = 0.0  # before the first word
    breaks_off: bool = False  # the stream closes in the middle
    sources: bool = False  # the stream begins with a list of sources and no choices, as Open WebUI can do
    status: int = 200
    error: str = ""
    retry_after_s: float | None = None


Answer = Callable[[dict], Reply]  # from the JSON body of a request; it is called from several threads


def plain_answer(body: dict) -> Reply:
    """The shortest answer in the asked form: the first tool, the first allowed word, else "OK"."""
    if body.get("tools"):
        tool = body["tools"][0]
        tool = tool.get("function", tool)  # the /messages address has no "function" around it
        return Reply(tool=(tool["name"], fitting(tool.get("parameters") or tool.get("input_schema") or {})))
    _, asked, form = next(iter(texts(body.get("messages", []))), "").rpartition(FORM_WORDS)
    form = json.loads(form) if asked else None
    return Reply(json.dumps(fitting(form)) if form else "OK")


def fitting(schema: dict, root: dict | None = None) -> Any:
    """The smallest value that has the form of a JSON schema. Only what Hive's schemas use."""
    root = root or schema
    if "$ref" in schema:
        return fitting(root["$defs"][schema["$ref"].rpartition("/")[2]], root)
    if options := schema.get("anyOf") or schema.get("oneOf"):
        return fitting(options[0], root)
    if "const" in schema or "enum" in schema:
        return schema["const"] if "const" in schema else schema["enum"][0]
    kind = schema.get("type", "object")
    if isinstance(kind, list):
        kind = "null" if "null" in kind else kind[0]
    if kind == "object":
        fields = schema.get("properties", {})
        return {name: fitting(fields.get(name, {}), root) for name in schema.get("required", [])}
    if kind == "array":
        return [fitting(schema.get("items", {}), root)] * schema.get("minItems", 0)
    if kind == "string":
        return "x" * schema.get("minLength", 0)
    return {"boolean": False, "integer": schema.get("minimum", 0), "number": schema.get("minimum", 0)}.get(kind)


@dataclass
class PretendCampus:
    answer: Answer = plain_answer
    limits: Limits = field(default_factory=Limits)
    models: tuple[str, ...] = MODELS
    port: int = 0  # 0: any free port
    hides_list: bool = False  # as HokieAI does: a 403 without a word to the question for the model list
    refuse: str | None = None  # "vpn", "wrong_key" or "switched_off"; may change while it runs
    calls: list[tuple[str, dict]] = field(default_factory=list)  # address and body of every call that was let in
    most: Counter = field(default_factory=Counter)  # highest number of calls at once: "total" and each model
    too_many: int = 0  # how many calls got a 429

    def __post_init__(self) -> None:
        self._lock = threading.Lock()
        self._open: Counter = Counter()
        self._stopping = threading.Event()
        self._server: ThreadingHTTPServer | None = None

    @property
    def endpoint(self) -> str:
        return f"http://127.0.0.1:{self.port}/api/v1"

    def keys(self) -> Keys:
        return Keys({self.endpoint: PRETEND_KEY})

    def __enter__(self) -> "PretendCampus":
        self._stopping.clear()
        self._server = _Server(("127.0.0.1", self.port), type("Handler", (_Handler,), {"campus": self}))
        self.port = self._server.server_address[1]
        threading.Thread(target=self._server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        return self

    def __exit__(self, *_: object) -> None:
        self._stopping.set()
        self._server.shutdown()
        self._server.server_close()

    def enter(self, model: str) -> str | None:
        """Takes a place for one call. When there is none, it gives the service's word for the limit that was hit."""
        # The campus page leaves the limit of the thinking levels empty. Here they share the limit of their model: the
        # stricter reading.
        shared = model.partition("-thinking-")[0]
        most = self.limits.veto if model == VETO_MODEL else self.limits.per_model
        with self._lock:
            if (full := self._open["total"] >= self.limits.total) or self._open[shared] >= most:
                self.too_many += 1
                return "user_concurrent" if full or model == VETO_MODEL else "user_concurrent_backend"
            self._open.update(("total", shared))
            self.most |= self._open
            return None

    def leave(self, model: str) -> None:
        with self._lock:
            self._open.subtract(("total", model.partition("-thinking-")[0]))

    def note(self, path: str, body: dict) -> bool:
        """Keeps the call. True when the same one was here before, so its beginning would come from the cache."""
        with self._lock:
            seen = (path, body) in self.calls
            self.calls.append((path, body))
            return seen

    def wait(self, seconds: float) -> None:
        self._stopping.wait(seconds)


class _Server(ThreadingHTTPServer):
    request_queue_size = 128
    daemon_threads = True
    block_on_close = False
    # On Windows this option would let a second program take a port that is in use.
    allow_reuse_address = os.name == "posix"

    def handle_error(self, request: object, client_address: object) -> None:
        """A caller that hangs up is normal here: Hive cancels calls."""


class _Handler(BaseHTTPRequestHandler):
    campus: PretendCampus

    def log_message(self, *_: object) -> None:
        """Nothing is logged: a request holds a key."""

    def do_GET(self) -> None:
        if self._let_in():
            if self.path == "/api/v1/models" and self.campus.hides_list:
                self.send_response(403)
                self.send_header("Content-Length", "0")
                self.end_headers()
            elif self.path == "/api/v1/models":
                self._json({"object": "list", "data": [
                    {"id": name, "object": "model", "owned_by": "pretend"} for name in self.campus.models]})
            else:
                self._error(404, "Not Found")

    def do_POST(self) -> None:
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))  # always read, or the caller sees a reset
        if not self._let_in():
            return
        routes = {"/api/v1/chat/completions": self._chat, "/api/v1/messages": self._messages,
                  "/api/v1/systemone": self._decide}
        route = routes.get(self.path)
        if route is None:
            return self._error(404, "Not Found")
        if route == self._decide and len(raw) > BODY_BYTES:
            return self._error(413, "Request body too large")
        try:
            body = json.loads(raw)
            model = body["model"]
        except (ValueError, KeyError, TypeError):
            return self._error(400, "The body is not a JSON object with a model.")
        if model not in self.campus.models:
            return self._error(404, "Model not found")
        if limit := self.campus.enter(model):
            # Only the decision address says how long to wait, and it calls its word "reason" and not "code".
            decides = {"reason": limit, "retry_after_s": 1} if model == VETO_MODEL else {"code": limit}
            return self._error(429, "Too many requests in progress.", **decides)
        self._model, self._inside = model, True
        try:
            cached = self.campus.note(self.path, body)
            reply = self.campus.answer(body)
            self.campus.wait(reply.delay_s)
            if reply.status != 200:
                self._error(reply.status, reply.error, retry_after_s=reply.retry_after_s)
            else:
                route(body, reply, cached)
        finally:
            self._leave()

    def _leave(self) -> None:
        """Gives the place back once, and before the caller sees the end: it may send its next call at once."""
        if self._inside:
            self._inside = False
            self.campus.leave(self._model)

    def _let_in(self) -> bool:
        refuse = self.campus.refuse
        given = (self.headers.get("Authorization", "").removeprefix("Bearer ") or self.headers.get("x-api-key", "")
                 or self.headers.get("api-key", ""))  # the last one is HokieAI's
        if refuse is None and given != PRETEND_KEY:
            refuse = "wrong_key"
        if refuse is not None:
            status, words = REFUSALS[refuse]
            self._send(status, {"detail": words})
        return refuse is None

    # The three kinds of answers

    def _decide(self, body: dict, reply: Reply, cached: bool) -> None:
        if len(body.get("images", [])) > MAX_PICTURES:
            return self._error(500, "Too many images")
        # The campus page shows a shortened answer without "usage". The form of the counts is the one Pydantic AI asks for.
        counts = {"input_tokens": _tokens_in(body), "output_tokens": 0}
        self._json({"model": body["model"], "usage": counts, "answers": {name: {"type": "noul", "noul": reply.score}
                                                        for name in body["questions"]}})

    def _chat(self, body: dict, reply: Reply, cached: bool) -> None:
        if self.headers.get("api-key"):  # HokieAI's header: GPT-6 Sol refuses these two there
            for word in ("max_tokens", "temperature"):
                if word in body:
                    return self._error(400, f"'{word}' is not supported with this model.")
        streamed, most = bool(body.get("stream")), body.get("max_tokens") or body.get("max_completion_tokens") or UNSTREAMED_TOKENS
        if not streamed and most > UNSTREAMED_TOKENS and body["model"] == GLM:
            return self._error(413, "Answers of more than 8,000 tokens must be streamed.",
                               code="buffered_max_tokens_exceeded")
        text, finish, usage = _cut(body, reply, most if streamed else min(most, UNSTREAMED_TOKENS), cached)
        head = {"id": "pretend-1", "model": body["model"], "created": 0}
        calls = []
        if reply.tool and finish != "length":
            finish = "tool_calls"
            calls = [{"index": 0, "id": "call_1", "type": "function",
                      "function": {"name": reply.tool[0], "arguments": json.dumps(reply.tool[1])}}]
        if not streamed:
            message = {"role": "assistant", "content": text, "reasoning_content": reply.thinking}
            message |= {"tool_calls": calls} if calls else {}
            return self._json(head | {"object": "chat.completion", "usage": usage, "choices": [
                {"index": 0, "message": message, "finish_reason": finish}]})

        def chunk(delta: dict, finish: str | None = None, **more: Any) -> bytes:
            choice = {"index": 0, "delta": delta, "finish_reason": finish}
            return _event(head | {"object": "chat.completion.chunk", "choices": [choice]} | more)

        pieces = [_event({"sources": []})] if reply.sources else []
        pieces.append(chunk({"role": "assistant", "content": ""}))
        if reply.thinking:
            pieces.append(chunk({"reasoning_content": reply.thinking}))
        pieces += [chunk({"content": part}) for part in _parts(text)]
        pieces += [chunk({"tool_calls": [call]}) for call in calls]
        if reply.breaks_off:
            return self._stream(pieces)
        pieces.append(chunk({}, finish))
        if (body.get("stream_options") or {}).get("include_usage"):
            pieces.append(chunk({}, usage=usage, choices=[]))
        return self._stream([*pieces, b"data: [DONE]\n\n"])

    def _messages(self, body: dict, reply: Reply, cached: bool) -> None:
        text, finish, usage = _cut(body, reply, body["max_tokens"], cached)
        blocks: list[dict] = [{"type": "text", "text": text}] if text else []
        if reply.tool and finish != "length":
            blocks.append({"type": "tool_use", "id": "call_1", "name": reply.tool[0], "input": reply.tool[1]})
        why = {"length": "max_tokens"}.get(finish) or ("tool_use" if reply.tool else "end_turn")
        counts = {"input_tokens": usage["prompt_tokens"], "output_tokens": usage["completion_tokens"]}
        message = {"id": "pretend-1", "type": "message", "role": "assistant", "model": body["model"], "usage": counts}
        if not body.get("stream"):
            return self._json(message | {"content": blocks, "stop_reason": why})
        pieces = [_named({"type": "message_start", "message": message | {"content": [], "stop_reason": None}})]
        for number, block in enumerate(blocks):
            words = block["type"] == "text"
            start = {"type": "text", "text": ""} if words else block | {"input": {}}
            delta = ({"type": "text_delta", "text": text} if words
                     else {"type": "input_json_delta", "partial_json": json.dumps(block["input"])})
            pieces += [_named({"type": "content_block_start", "index": number, "content_block": start}),
                       _named({"type": "content_block_delta", "index": number, "delta": delta}),
                       _named({"type": "content_block_stop", "index": number})]
        if not reply.breaks_off:
            pieces += [_named({"type": "message_delta", "delta": {"stop_reason": why}, "usage": counts}),
                       _named({"type": "message_stop"})]
        return self._stream(pieces)

    # Sending

    def _stream(self, pieces: list[bytes]) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for piece in pieces[:-1]:
            self.wfile.write(piece)
        self._leave()
        self.wfile.write(pieces[-1])

    def _json(self, data: dict) -> None:
        self._send(200, data)

    def _error(self, status: int, words: str, retry_after_s: float | None = None, **more: str) -> None:
        waits = {} if retry_after_s is None else {"retry_after_s": retry_after_s}
        self._send(status, {"error": {"message": words} | more | waits},
                   {"Retry-After": f"{retry_after_s:g}"} if waits else {})

    def _send(self, status: int, data: dict, headers: dict[str, str] | None = None) -> None:
        raw = json.dumps(data).encode()
        self.send_response(status)
        for name, value in {"Content-Type": "application/json", "Content-Length": str(len(raw)), **(headers or {})}.items():
            self.send_header(name, value)
        self.end_headers()
        if getattr(self, "_inside", False):
            self._leave()
        self.wfile.write(raw)


def _cut(body: dict, reply: Reply, most: int, cached: bool) -> tuple[str, str, dict]:
    """The text that fits into `most` tokens with the thinking in front of it, why it ended, and made-up counts."""
    room = max(most - reply.thinking_tokens, 0) * CHARS_PER_TOKEN
    words = reply.text + (json.dumps(reply.tool) if reply.tool else "")
    finish = "length" if len(words) > room or reply.thinking_tokens > most else "stop"
    thought = min(reply.thinking_tokens, most)
    text = reply.text[:room]
    asked = _tokens_in(body)
    return text, finish, {
        "prompt_tokens": asked, "completion_tokens": thought + -(-min(len(words), room) // CHARS_PER_TOKEN),
        "completion_tokens_details": {"reasoning_tokens": thought},
        "prompt_tokens_details": {"cached_tokens": asked if cached else 0},
    }


def _tokens_in(body: dict) -> int:
    pictures = 0

    def texts(value: Any) -> Iterator[int]:
        nonlocal pictures
        if isinstance(value, str):
            yield len(value)
        elif isinstance(value, dict) and value.get("type") in ("image_url", "image"):
            pictures += 1
        elif isinstance(value, dict | list):
            for part in value.values() if isinstance(value, dict) else value:
                yield from texts(part)

    letters = sum(texts([body.get(name) for name in ("system", "messages", "tools", "state", "questions")]))
    return letters // CHARS_PER_TOKEN + (pictures + len(body.get("images", []))) * PICTURE_TOKENS


def _parts(text: str, size: int = 12) -> list[str]:
    return [text[at:at + size] for at in range(0, len(text), size)]


def _event(data: dict) -> bytes:
    return b"data: " + json.dumps(data).encode() + b"\n\n"


def _named(data: dict) -> bytes:
    return f"event: {data['type']}\n".encode() + _event(data)


def main() -> None:
    parser = argparse.ArgumentParser(description="A pretend campus model service. Every answer is made up.")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--delay-s", type=float, default=0.0, help="seconds before each answer")
    parser.add_argument("--refuse", choices=REFUSALS, help="refuse every call in this way")
    given = parser.parse_args()

    def slowly(body: dict) -> Reply:
        plain = plain_answer(body)
        return Reply(plain.text, plain.tool, delay_s=given.delay_s)

    with PretendCampus(slowly, port=given.port, refuse=given.refuse) as campus:
        print(f"Pretend campus service on {campus.endpoint}. It takes only the key {PRETEND_KEY!r}. Stop with Ctrl+C.",
              flush=True)
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            print("Stopped.")


if __name__ == "__main__":
    main()
