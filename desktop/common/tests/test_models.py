import asyncio
import base64
import json

import httpx
import pytest

from hive_common import models, pages
from hive_common.model_slots import Keys, SlotReader
from hive_common.model_types import ModelAsk
from hive_common.models import ModelClient, Shares

ARC = "https://llm-api.arc.vt.edu/api/v1"
SECRET = "test-key-7f3a"
FORM = {"type": "object", "properties": {"tool": {"type": "string"}}}
QUESTION = [{"role": "system", "content": "RULES"}, {"role": "user", "content": "GOAL: Bring the red box home."}]
PICTURE = "data:image/jpeg;base64," + base64.b64encode(b"a picture").decode()
WITH_PICTURES = [{"role": "user", "content": [{"type": "text", "text": "Is the gripper holding a box?"},
                                              *[{"type": "image_url", "image_url": {"url": PICTURE}}] * 2]}]


@pytest.fixture(autouse=True)
def quick_ticks(monkeypatch):
    monkeypatch.setattr(models, "TICK_S", 0.0005)


class Clock:
    """Stands in for the module time. Moves only when a test says so."""

    def __init__(self):
        self.t = 0.0

    def time(self):
        return 1798113661.9 + self.t

    def monotonic(self):
        return 500.0 + self.t


class Pieces(httpx.AsyncByteStream):
    """A streamed answer. A piece that is a function runs instead of being sent."""

    def __init__(self, *pieces):
        self.pieces = pieces
        self.closed = False

    async def __aiter__(self):
        for piece in self.pieces:
            if callable(piece):
                await piece()
            else:
                yield piece.encode()
            await asyncio.sleep(0)

    async def aclose(self):
        self.closed = True


def chunk(text=None, finish=None, **over):
    return "data: " + json.dumps({"model": "example-model-1214",
                                  "choices": [{"delta": {"content": text}, "finish_reason": finish}]} | over) + "\n\n"


def good(text='{"tool": "pick", "reason": "It is near."}', finish="stop"):
    usage = {"prompt_tokens": 100, "completion_tokens": 20, "completion_tokens_details": {"reasoning_tokens": 8}}
    return httpx.Response(200, stream=Pieces(chunk(text), chunk(None, finish, usage=usage), "data: [DONE]\n\n"))


class Service:
    """Answers with the next of `answers`; the last one again and again. Keeps the requests."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.requests = []
        self.bodies = []

    async def __call__(self, request):
        self.requests.append(request)
        self.bodies.append(json.loads(request.content))
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, Exception):
            raise answer
        if callable(answer):
            answer = answer()
        return await answer if asyncio.iscoroutine(answer) else answer


def make(tmp_path, *answers, slots=None, **over):
    """A client on a scripted service, with its clock."""
    path = tmp_path / "slots.json"
    path.write_text(json.dumps(slots or [slot(job) for job in ("decide", "look", "planner", "done_judge", "veto", "code_checker")]), "utf-8")
    service, clock = Service(*answers), Clock()
    client = ModelClient("executive", SlotReader(path), Keys({ARC: SECRET}), clock=clock,
                         http=httpx.AsyncClient(transport=httpx.MockTransport(service)), **over)
    return client, service, clock


def slot(job="planner", **over):
    return {"schema": "hive.model_slot/v1", "job": job, "endpoint": ARC, "model_id": "example-model", "runs_on": "campus",
            "chosen_by": "Sam"} | over


def ask(job="planner", **over):
    return ModelAsk(**{"job": job, "messages": QUESTION, "schema": FORM} | over)


def score(value):
    return httpx.Response(200, json={"answers": {"check": {"type": "noul", "noul": value}}})


async def test_an_answer_in_pieces(tmp_path):
    pieces = Pieces(": ping\n\n", 'data: {"choices": [{"delta": {"con', 'tent": "{\\"tool\\": "}}]}\n', "\n",
                    chunk('"pick"}'), chunk(None, "stop"), "data: [DONE]\n\n")
    client, service, _ = make(tmp_path, httpx.Response(200, stream=pieces))
    answer = await client.ask(ask())
    assert (answer.result, answer.data, answer.text) == ("answered", {"tool": "pick"}, '{"tool": "pick"}')
    assert str(service.requests[0].url) == ARC + "/chat/completions"
    assert service.requests[0].headers["Authorization"] == f"Bearer {SECRET}"
    assert service.bodies[0]["response_format"] == {"type": "json_object"}
    assert pieces.closed


@pytest.mark.parametrize("text, finish, words", [
    ('{"tool": "pick"}', "length", "cut at 2000 tokens"), ("I cannot say.", "stop", "not one JSON object"),
    ("", "stop", "empty"),
])
async def test_unreadable(tmp_path, text, finish, words):
    client, service, _ = make(tmp_path, good(text, finish))
    answer = await client.ask(ask())
    assert answer.result == "unreadable" and words in answer.reason and answer.data is None
    assert pages.check(answer.record)["answer"] == (text or "(no text)")
    assert len(service.requests) == 1


async def test_slow_then_quiet_and_never_a_second_question(tmp_path):
    slow = []
    client, service, clock = make(tmp_path, lambda: httpx.Response(200, stream=stream), on_slow=slow.append)

    async def trickle():
        """Words keep coming, so no network time limit would fire."""
        clock.t += 45.0
        await asyncio.sleep(0.002)

    stream = Pieces(*[p for _ in range(20) for p in (chunk("word "), trickle)])
    question = ask()
    answer = await client.ask(question)
    assert answer.result == "quiet" and "No complete answer after 180 s." in answer.reason
    assert slow == [question]
    assert len(service.requests) == 1 and stream.closed
    record = pages.check(answer.record)
    assert record["result"] == "quiet" and "answer" not in record
    assert 180 <= record["ended_at"] - record["sent_at"] <= 240


async def test_slow_is_not_told_at_89_seconds(tmp_path):
    slow = []

    async def think(seconds):
        clock.t += seconds
        await asyncio.sleep(0.003)

    client, _, clock = make(tmp_path, lambda: httpx.Response(200, stream=pieces), on_slow=slow.append)
    pieces = Pieces(lambda: think(89), chunk('{"tool": "look"}', "stop"), "data: [DONE]\n\n")
    assert (await client.ask(ask())).result == "answered" and slow == []
    pieces = Pieces(lambda: think(91), chunk('{"tool": "look"}', "stop"), "data: [DONE]\n\n")
    assert (await client.ask(ask())).result == "answered" and len(slow) == 1


async def test_the_time_limits_come_from_the_margins(tmp_path):
    client, _, clock = make(tmp_path, lambda: asyncio.sleep(3600), slow_s=1.0, quiet_s=5.0)
    waiting = asyncio.create_task(client.ask(ask()))
    await asyncio.sleep(0.002)
    clock.t = 5.0
    assert (await waiting).reason == "No complete answer after 5 s."


async def run_many(client, service_state, asks):
    """Starts all questions, lets them all wait, and gives the highest number that ran at once."""
    tasks = [asyncio.create_task(client.ask(a)) for a in asks]
    await asyncio.sleep(0.01)
    seen = service_state["now"]
    service_state["open"].set()
    answers = await asyncio.gather(*tasks)
    assert all(a.result == "answered" for a in answers)
    assert service_state["most"] == seen
    return seen


def gate(answer):
    """A service that holds every question until `open` is set, and counts how many it holds."""
    state = {"now": 0, "most": 0, "open": asyncio.Event()}

    async def held():
        state["now"] += 1
        state["most"] = max(state["most"], state["now"])
        await state["open"].wait()
        state["now"] -= 1
        return answer()

    return state, held


async def test_two_calls_on_one_model(tmp_path):
    state, held = gate(good)
    client, _, _ = make(tmp_path, held)
    assert await run_many(client, state, [ask(job) for job in ("planner", "decide", "look", "planner", "decide")]) == 2


async def test_four_calls_in_all_and_the_test_client_shares_them(tmp_path):
    state, held = gate(good)
    slots = [slot(job, model_id=f"model-{job}") for job in ("planner", "decide", "look", "done_judge")]
    client, _, _ = make(tmp_path, held, slots=slots)
    other = client.with_slots(SlotReader(tmp_path / "slots.json"))
    asks = [ask(s["job"]) for s in slots] * 2
    late = [asyncio.create_task(other.ask(a)) for a in asks]
    assert await run_many(client, state, asks) == 4
    await asyncio.gather(*late)
    await other.aclose()
    assert (await client.ask(ask())).result == "answered"  # the shared connection is still open


async def test_one_veto_at_a_time_and_other_shares(tmp_path):
    state, held = gate(lambda: score(0.9))
    client, _, _ = make(tmp_path, held)
    assert await run_many(client, state, [ask("veto", messages=WITH_PICTURES, schema=None)] * 3) == 1
    state, held = gate(good)
    client, _, _ = make(tmp_path, held, shares=Shares(total=3, per_model=3))
    assert await run_many(client, state, [ask()] * 5) == 3


async def test_busy_waits_as_long_as_the_service_says(tmp_path):
    busy = httpx.Response(429, headers={"Retry-After": "20"}, json={"error": {"message": "too many"}})
    client, service, clock = make(tmp_path, busy, httpx.Response(429), good())
    waiting = asyncio.create_task(client.ask(ask()))
    await asyncio.sleep(0.005)
    clock.t = 19.0
    await asyncio.sleep(0.005)
    assert len(service.requests) == 1
    clock.t = 20.5
    await asyncio.sleep(0.005)
    assert len(service.requests) == 2  # the second busy answer names no time: 4 s
    clock.t = 25.0
    assert (await waiting).result == "answered"
    assert len(service.requests) == 3


async def test_a_service_that_asks_for_a_tiny_wait_gets_no_flood_of_repeats(tmp_path):
    client, service, clock = make(tmp_path, httpx.Response(429, headers={"Retry-After": "0.001"}), good())
    waiting = asyncio.create_task(client.ask(ask()))
    await asyncio.sleep(0.005)
    clock.t = 0.9
    await asyncio.sleep(0.005)
    assert len(service.requests) == 1
    clock.t = 1.1
    assert (await waiting).result == "answered"


async def test_busy_for_too_long_is_quiet(tmp_path):
    busy = httpx.Response(429, headers={"Retry-After": "600"}, text="too many calls " * 40)
    client, service, clock = make(tmp_path, busy)
    waiting = asyncio.create_task(client.ask(ask()))
    await asyncio.sleep(0.005)
    clock.t = 181.0
    answer = await waiting
    assert answer.result == "quiet" and "too many calls" in answer.reason and len(answer.reason) <= 300
    assert len(service.requests) == 1


@pytest.mark.parametrize("answer, result, words", [
    (httpx.Response(401), "refused", f"The key for {ARC} is wrong or switched off."),
    (httpx.Response(403, text=f"key {SECRET} is off"), "refused", f"The key for {ARC} is wrong or switched off."),
    (httpx.Response(403, json={"detail": "restricted to the VT Campus VPN"}), "refused", "The VT Campus VPN is off"),
    (httpx.Response(404, json={"error": {"message": f"No such model; key {SECRET}"}}), "refused", "HTTP 404: No such model; key [key]"),
    (httpx.Response(307, headers={"Location": "https://evil.example/"}), "refused", "HTTP 307: Temporary Redirect"),
    (httpx.Response(503, text="down " * 200), "quiet", "HTTP 503: down down"),
    (httpx.ConnectError(f"cannot connect with {SECRET}"), "quiet", "ConnectError: cannot connect with [key]"),
    (lambda: httpx.Response(200, stream=Pieces(chunk('{"tool": '))), "quiet", "broke off"),
    (lambda: httpx.Response(200, stream=Pieces('data: {"error": {"message": "crashed"}}\n\n')), "quiet", "crashed"),
    (lambda: httpx.Response(200, stream=Pieces('data: {"choices": [null]}\n\n')), "quiet", "form of a chat answer"),
])
async def test_no_answer_says_why_and_shows_no_key(tmp_path, answer, result, words):
    calls = tmp_path / "calls" / "executive.jsonl"
    client, service, _ = make(tmp_path, answer)
    got = await client.ask(ask(calls_file=calls))
    assert got.result == result and words in got.reason and len(got.reason) <= 300
    assert len(service.requests) == 1
    assert pages.check(got.record)["result"] == result
    assert SECRET not in repr(got) + repr(client) + calls.read_text("utf-8")


async def test_an_answer_that_the_service_stopped_itself_does_not_count(tmp_path):
    """content_filter: what stands there can be a valid object and still miss the end."""
    client, _, _ = make(tmp_path, good('{"yes": true}', "content_filter"))
    got = await client.ask(ask())
    assert got.result == "unreadable" and got.data is None and "content_filter" in got.reason


DEEP = "[" * 100_000


def streamed(*pieces, **headers):
    return lambda: httpx.Response(200, stream=Pieces(*pieces), headers=headers)


@pytest.mark.parametrize("answer, result", [
    (streamed(f"data: {DEEP}\n\n"), "quiet"),
    (httpx.Response(400, text=DEEP), "refused"),
    (httpx.Response(400, content=b"zz", headers={"content-type": "text/html; charset=hex"}), "refused"),
    (streamed(chunk('{"a": 1}', "stop"), **{"content-type": "text/event-stream; charset=utf-16"}), "answered"),
    (streamed('data: {"choices": [{"delta": {"content": "{\\"a\\": \\"x\u2028y\\"}"}, "finish_reason": "stop"}]}\n\n'), "answered"),
    (streamed(chunk('{"a": "\ud83d'), chunk('\ude00"}', "stop")), "answered"),  # one character in two pieces
    (streamed(chunk('{"a": "\ud83d"}', "stop", model="m-\ud83d")), "answered"),
    (streamed(chunk('{"a": "\\ud83d"}', "stop")), "unreadable"),
    (streamed(chunk('{"a": 1e999}', "stop")), "unreadable"),
    (httpx.Response(400, content=b'{"error": {"message": "\\ud83d"}}'), "refused"),
])
async def test_a_strange_answer_ends_with_a_result_that_can_be_stored(tmp_path, answer, result):
    calls = tmp_path / "calls" / "executive.jsonl"
    client, _, _ = make(tmp_path, answer)
    got = await client.ask(ask(calls_file=calls))
    assert got.result == result and (got.reason or result == "answered")
    json.dumps([got.text, got.data, got.reason], ensure_ascii=False, allow_nan=False).encode()
    assert pages.check(json.loads(calls.read_text("utf-8"))) == got.record


async def test_an_answer_without_an_end_is_given_up_before_it_fills_the_memory(tmp_path, monkeypatch):
    monkeypatch.setattr(models, "ANSWER_BYTES", 1000)
    for status in (200, 500):
        client, _, _ = make(tmp_path, httpx.Response(status, stream=Pieces(*["x" * 100] * 11)))
        answer = await client.ask(ask())
        assert answer.result == "quiet" and "larger than" in answer.reason


@pytest.mark.parametrize("text", [f'{{"reason": "The key is {SECRET}."}}', f"no JSON, but {SECRET}", '{"reason": "test-key-\\u0037f3a"}'])
async def test_a_service_that_repeats_the_key_does_not_bring_it_into_a_file(tmp_path, text):
    calls = tmp_path / "calls" / "executive.jsonl"
    client, _, _ = make(tmp_path, streamed(chunk(text[:12]), chunk(text[12:], "stop", model=f"m-{SECRET}")))
    answer = await client.ask(ask(calls_file=calls))
    assert (answer.result, answer.reason) == ("unreadable", "The answer repeated a key, so it was not kept.")
    assert SECRET not in repr(answer) + calls.read_text("utf-8")
    client, _, _ = make(tmp_path, httpx.Response(200, text=SECRET))
    assert SECRET not in repr(await client.ask(ask("veto", messages=WITH_PICTURES, schema=None)))


async def test_a_file_of_calls_that_cannot_be_read_does_not_stop_the_question(tmp_path, monkeypatch):
    calls = tmp_path / "calls" / "executive.jsonl"
    client, _, _ = make(tmp_path, good)
    await client.ask(ask(calls_file=calls))
    again, _, _ = make(tmp_path, good)

    def broken(*_, **__):
        raise OSError(5, "Input/output error")

    monkeypatch.setattr(models.Path, "read_text", broken)
    monkeypatch.setattr(again._slots, "slot", lambda *_: slot())  # the slots file is read by the same function
    assert (await again.ask(ask(calls_file=calls))).result == "answered"


async def test_nothing_is_sent_without_a_slot_a_key_or_with_too_many_pictures(tmp_path):
    changed = [slot(endpoint="https://evil.example/api/v1"), slot("look")]
    client, service, _ = make(tmp_path, good(), slots=changed)
    assert "no key for https://evil.example/api/v1" in (await client.ask(ask())).reason
    assert "No model is chosen" in (await client.ask(ask("decide"))).reason
    nine = [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": PICTURE}}] * 9}]
    refused = await client.ask(ask("look", messages=nine))
    assert refused.result == "refused" and "at most 8" in refused.reason
    assert service.requests == []


async def test_a_refused_request_is_not_sent_in_another_form(tmp_path):
    no = httpx.Response(400, json={"error": {"message": "response_format is not supported"}})
    client, service, _ = make(tmp_path, no, good)
    refused = await client.ask(ask())
    assert (refused.result, refused.reason) == ("refused", "HTTP 400: response_format is not supported")
    assert len(service.bodies) == 1


async def test_thinking_goes_out_only_where_it_is_not_in_the_name(tmp_path):
    slots = [slot(thinking="high"), slot("look", thinking="high", runs_on="cloud")]
    client, service, _ = make(tmp_path, good, slots=slots)
    first = await client.ask(ask())
    await client.ask(ask("look"))
    assert ["reasoning_effort" in body for body in service.bodies] == [False, True]
    assert first.record["thinking"] == "high"


async def test_a_cloud_model_gets_the_words_that_openai_takes(tmp_path):
    """Seen on December 30, 2026: GPT-6 Sol at HokieAI answers HTTP 400 to `max_tokens` and to a temperature of 0."""
    client, service, _ = make(tmp_path, good, slots=[slot(), slot("look", runs_on="cloud")])
    await client.ask(ask())
    await client.ask(ask("look"))
    campus, cloud = service.bodies
    assert "max_tokens" in campus and "temperature" in campus and "max_completion_tokens" not in campus
    assert cloud["max_completion_tokens"] == campus["max_tokens"]
    assert "max_tokens" not in cloud and "temperature" not in cloud


async def test_the_veto_gives_a_number_with_its_limits(tmp_path):
    client, service, _ = make(tmp_path, score(0.94), httpx.Response(200, json={"answers": {}}), httpx.Response(502))
    question = ask("veto", messages=WITH_PICTURES, schema=None)
    answer = await client.ask(question)
    assert str(service.requests[0].url) == ARC + "/systemone"
    assert service.bodies[0]["images"] == [PICTURE] * 2
    assert answer.result == "answered" and answer.data["yes_score"] == 0.94
    assert pages.check(answer.record)["yes_from"] == answer.data["yes_from"]
    unreadable = await client.ask(question)
    assert unreadable.result == "unreadable" and pages.check(unreadable.record)
    assert (await client.ask(question)).result == "quiet"


@pytest.mark.parametrize("after, result", [(score(0.1), "answered"), (httpx.Response(502), "quiet")])
async def test_a_veto_copy_that_is_down_is_asked_once_more(tmp_path, after, result):
    client, service, _ = make(tmp_path, httpx.Response(502, text="bad gateway"), after)
    answer = await client.ask(ask("veto", messages=WITH_PICTURES, schema=None))
    assert answer.result == result and pages.check(answer.record)
    assert len(service.requests) == 2 and service.bodies[0] == service.bodies[1]


async def test_only_the_veto_is_asked_again_when_a_copy_is_down(tmp_path):
    client, service, _ = make(tmp_path, httpx.Response(502), good)
    assert (await client.ask(ask())).result == "quiet"
    assert len(service.requests) == 1


async def test_the_veto_waits_when_its_queue_is_full(tmp_path):
    full = httpx.Response(503, json={"error": {"reason": "queue_timeout", "retry_after_s": 7}})
    client, service, clock = make(tmp_path, full, score(0.1))
    waiting = asyncio.create_task(client.ask(ask("veto", messages=WITH_PICTURES, schema=None)))
    await asyncio.sleep(0.005)
    assert len(service.requests) == 1
    clock.t = 7.5
    assert (await waiting).data["yes_score"] == 0.1


async def test_a_veto_that_is_too_big_is_not_sent(tmp_path):
    client, service, _ = make(tmp_path, score(0.9))
    big = [{"role": "user", "content": [{"type": "text", "text": "Held?"},
                                        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + "A" * 9_000_000}}]}]
    assert (await client.ask(ask("veto", messages=big, schema=None))).result == "refused"
    assert service.requests == []


async def test_the_record_and_its_pictures(tmp_path):
    calls = tmp_path / "m12" / "calls" / "executive.jsonl"
    client, _, _ = make(tmp_path, good)
    answer = await client.ask(ask("decide", messages=[QUESTION[0], *WITH_PICTURES], attempt_id="m12.r1.t11.a1", step=4,
                                  vote=1, pictures=("o721",), calls_file=calls))
    record = pages.check(answer.record)
    assert json.loads(calls.read_text("utf-8")) == record
    assert record["call_id"] == "executive.c1" and record["model_ran"] == "example-model-1214"
    assert (record["tokens_in"], record["tokens_out"], record["tokens_thinking"]) == (100, 20, 8)
    assert record["saw"]["text"] == "Is the gripper holding a box?"  # the fixed text is kept once, not here
    assert record["reason"] == "It is near."
    first, second = record["saw"]["pictures"]
    assert first == {"path": "calls/pictures/executive.c1-1.jpg", "observation_id": "o721"}
    assert second == {"path": "calls/pictures/executive.c1-2.jpg"}
    assert (tmp_path / "m12" / second["path"]).read_bytes() == b"a picture"


async def test_the_record_is_kept_when_a_picture_cannot_be_read(tmp_path):
    calls = tmp_path / "calls" / "executive.jsonl"
    client, _, _ = make(tmp_path, good)
    bad = [{"role": "user", "content": [{"type": "text", "text": "What is this?"},
                                        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,abcde"}}]}]
    answer = await client.ask(ask("look", messages=bad, calls_file=calls))
    assert answer.result == "answered"
    assert pages.check(json.loads(calls.read_text("utf-8")))["call_id"] == "executive.c1"


async def test_numbers_go_on_after_a_restart(tmp_path):
    calls = tmp_path / "calls" / "executive.jsonl"
    client, _, _ = make(tmp_path, good)
    await client.ask(ask(calls_file=calls))
    await client.ask(ask(calls_file=calls))
    with calls.open("a", encoding="utf-8") as file:
        file.write('{"schema": "hive.model_call/v1", "call_')  # a crash in the middle of a line
    again, _, _ = make(tmp_path, good)
    assert (await again.ask(ask(calls_file=calls))).record["call_id"] == "executive.c3"
    assert json.loads(calls.read_text("utf-8").splitlines()[-1])["call_id"] == "executive.c3"


async def test_a_dropped_call_is_written_down(tmp_path):
    calls = tmp_path / "calls" / "executive.jsonl"
    client, _, _ = make(tmp_path, lambda: asyncio.sleep(3600))
    waiting = asyncio.create_task(client.ask(ask(calls_file=calls)))
    await asyncio.sleep(0.005)
    waiting.cancel()
    with pytest.raises(asyncio.CancelledError):
        await waiting
    assert pages.check(json.loads(calls.read_text("utf-8")))["result"] == "dropped"


async def test_a_long_question_keeps_its_end(tmp_path):
    client, _, _ = make(tmp_path, good)
    answer = await client.ask(ask(messages=[{"role": "user", "content": "x" * 90_000 + "GOAL"}]))
    assert pages.check(answer.record)["saw"]["text"].endswith("xGOAL")


@pytest.mark.parametrize("job, age_s, result", [
    ("code_checker", 600.0, "answered"), ("code_checker", 721.0, "quiet"), ("planner", 181.0, "quiet"),
])
async def test_only_the_code_checker_may_wait_in_the_campus_queue(tmp_path, job, age_s, result):
    waited = asyncio.Event()

    async def queued():
        await waited.wait()

    client, _, clock = make(tmp_path, lambda: httpx.Response(200, stream=Pieces(queued, chunk('{"tool": "a"}', "stop"))))
    waiting = asyncio.create_task(client.ask(ask(job)))
    await asyncio.sleep(0.01)
    clock.t = age_s
    await asyncio.sleep(0.01)
    waited.set()
    assert (await waiting).result == result
