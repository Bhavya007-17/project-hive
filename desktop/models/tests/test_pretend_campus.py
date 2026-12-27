"""The pretend service against the built client: it answers in the forms and refuses at the limits that are written down."""

import asyncio
import re
import time

import httpx
import pytest

from hive_common import models
from hive_common.model_slots import Keys
from hive_common.model_types import ModelAsk
from hive_common.models import ModelClient, Shares
from hive_models.pretend_campus import DEEPSEEK, GLM, PRETEND_KEY, VETO_MODEL, Limits, PretendCampus, Reply, fitting
from hive_models.slots import FixedSlots, slot

FORM = {"type": "object", "properties": {"tool": {"type": "string", "enum": ["wait", "ask"]}}, "required": ["tool"]}
HEADERS = {"Authorization": f"Bearer {PRETEND_KEY}"}
HELLO = [{"role": "user", "content": "Hello"}]


def client_for(campus, model=DEEPSEEK, keys=None, **over):
    slots = FixedSlots(slot("decide", model, campus.endpoint), slot("veto", VETO_MODEL, campus.endpoint))
    return ModelClient("executive", slots, keys or campus.keys(), **over)


def ask(job="decide", **over):
    return ModelAsk(**{"job": job, "messages": HELLO, "schema": FORM} | over)


async def test_the_built_client_reads_a_streamed_answer_and_a_score():
    with PretendCampus() as campus:
        client = client_for(campus)
        answer, score = await client.ask(ask()), await client.ask(ask("veto", schema=None))
        await client.aclose()
    assert (answer.result, answer.data) == ("answered", {"tool": "wait"})
    assert answer.record["model_ran"] == DEEPSEEK and answer.record["tokens_out"] > 0
    assert (score.result, score.data["yes_score"]) == ("answered", 0.9)
    assert [path for path, _ in campus.calls] == ["/api/v1/chat/completions", "/api/v1/systemone"]


async def test_the_model_list_needs_the_key():
    with PretendCampus() as campus:
        async with httpx.AsyncClient(trust_env=False) as http:
            listed = await http.get(f"{campus.endpoint}/models", headers=HEADERS)
            wrong = await http.get(f"{campus.endpoint}/models", headers={"Authorization": "Bearer another"})
            campus.refuse = "vpn"
            no_vpn = await http.get(f"{campus.endpoint}/models", headers=HEADERS)
            campus.refuse = "switched_off"
            off = await http.get(f"{campus.endpoint}/models", headers=HEADERS)
    assert DEEPSEEK in [one["id"] for one in listed.json()["data"]]
    assert wrong.status_code == 401 and "another" not in wrong.text
    assert no_vpn.status_code == 403 and "VT Campus VPN" in no_vpn.text
    assert off.status_code == 403 and "VPN" not in off.text


async def test_the_client_is_refused_with_a_wrong_key():
    with PretendCampus() as campus:
        client = client_for(campus, keys=Keys({campus.endpoint: "another"}))
        assert (await client.ask(ask())).result == "refused"
        await client.aclose()
    assert campus.calls == []


@pytest.mark.parametrize("model, path, limit, wait, error", [
    (DEEPSEEK, "chat/completions", 10, None, {"code": "user_concurrent_backend"}),
    (VETO_MODEL, "systemone", 4, "1", {"reason": "user_concurrent", "retry_after_s": 1}),
])
async def test_one_call_too_many_gets_a_429(model, path, limit, wait, error):
    body = {"model": model, "messages": HELLO, "questions": {"check": {"type": "noul", "instructions": "Is it?"}}}
    with PretendCampus(lambda body: Reply("OK", delay_s=0.5)) as campus:
        async with httpx.AsyncClient(trust_env=False, headers=HEADERS, timeout=10) as http:
            calls = [http.post(f"{campus.endpoint}/{path}", json=body) for _ in range(limit + 1)]
            answers = await asyncio.gather(*calls)
    refused = [answer for answer in answers if answer.status_code == 429]
    assert len(refused) == campus.too_many == 1 and campus.most[model] == limit
    assert refused[0].headers.get("Retry-After") == wait
    assert refused[0].json()["error"] == {"message": "Too many requests in progress."} | error


async def test_twenty_calls_at_once_in_all_and_thinking_levels_share_a_model():
    names = [DEEPSEEK, f"{DEEPSEEK}-thinking-max", GLM, "gpt-oss-120b"]
    with PretendCampus(lambda body: Reply("OK", delay_s=0.5)) as campus:
        async with httpx.AsyncClient(trust_env=False, headers=HEADERS, timeout=10) as http:
            async def one(name):
                answer = await http.post(f"{campus.endpoint}/chat/completions", json={"model": name, "messages": HELLO})
                return answer.status_code
            assert sorted(await asyncio.gather(*(one(name) for name in names[:2] * 6))) == [200] * 10 + [429] * 2
            assert sorted(await asyncio.gather(*(one(name) for name in names[1:] * 8)))[20:] == [429] * 4
    assert campus.most["total"] == 20


async def test_four_programs_with_the_built_shares_never_see_a_429(monkeypatch):
    monkeypatch.setattr(models, "TICK_S", 0.01)
    with PretendCampus(lambda body: Reply('{"tool": "wait"}', delay_s=0.02)) as campus:
        programs = [client_for(campus) for _ in range(4)]
        answers = await asyncio.gather(*(client.ask(ask(job, schema=FORM if job == "decide" else None))
                                         for client in programs for job in ("decide", "decide", "decide", "veto")))
        for client in programs:
            await client.aclose()
    assert {answer.result for answer in answers} == {"answered"} and campus.too_many == 0
    assert campus.most[DEEPSEEK] <= 8 and campus.most[VETO_MODEL] <= 4


async def test_a_429_is_waited_out(monkeypatch):
    monkeypatch.setattr(models, "TICK_S", 0.01)
    monkeypatch.setattr(models, "BUSY_WAITS_S", (0.1,))
    monkeypatch.setattr(models, "SHORTEST_WAIT_S", 0.1)
    with PretendCampus(lambda body: Reply('{"tool": "wait"}', delay_s=0.3), limits=Limits(per_model=1)) as campus:
        client = client_for(campus, shares=Shares(total=2, per_model=2))
        answers = await asyncio.gather(client.ask(ask()), client.ask(ask()))
        await client.aclose()
    assert [answer.result for answer in answers] == ["answered", "answered"] and campus.too_many >= 1


async def test_thinking_uses_up_the_tokens():
    with PretendCampus(lambda body: Reply('{"tool": "wait"}', thinking="Hm.", thinking_tokens=6300)) as campus:
        client = client_for(campus)
        short, enough = await client.ask(ask()), await client.ask(ask(max_output=16_000))
        await client.aclose()
    assert short.result == "unreadable" and "cut at 2000 tokens" in short.reason
    assert enough.data == {"tool": "wait"} and enough.record["tokens_thinking"] == 6300


async def test_a_broken_off_stream_and_an_error():
    replies = iter([Reply('{"tool": "wait"}', breaks_off=True), Reply(status=502, error="Bad gateway")])
    with PretendCampus(lambda body: next(replies)) as campus:
        client = client_for(campus)
        broken, error = await client.ask(ask()), await client.ask(ask())
        await client.aclose()
    assert broken.result == "quiet" and "broke off" in broken.reason
    assert error.result == "quiet" and "HTTP 502: Bad gateway" in error.reason


async def test_answers_that_are_not_streamed_stop_at_8000_tokens():
    with PretendCampus(lambda body: Reply("x" * 40_000)) as campus:
        async with httpx.AsyncClient(trust_env=False, headers=HEADERS) as http:
            async def one(model, most):
                return await http.post(f"{campus.endpoint}/chat/completions",
                                       json={"model": model, "messages": HELLO, "max_tokens": most})
            glm, deepseek = await one(GLM, 9000), await one(DEEPSEEK, 9000)
    assert glm.status_code == 413 and glm.json()["error"]["code"] == "buffered_max_tokens_exceeded"
    assert deepseek.json()["choices"][0]["finish_reason"] == "length"
    assert deepseek.json()["usage"]["completion_tokens"] == 8000


async def test_too_many_pictures_and_too_many_bytes():
    question = {"check": {"type": "noul", "instructions": "Is it?"}}
    with PretendCampus() as campus:
        async with httpx.AsyncClient(trust_env=False, headers=HEADERS, timeout=10) as http:
            async def one(images):
                answer = await http.post(f"{campus.endpoint}/systemone",
                                         json={"model": VETO_MODEL, "questions": question, "images": images})
                return answer.status_code
            assert [await one(["x"] * 8), await one(["x"] * 9), await one(["x" * 9_000_000])] == [200, 500, 413]


def test_only_one_program_gets_a_port_and_stopping_does_not_wait():
    with PretendCampus(lambda body: Reply(delay_s=60)) as campus:
        with pytest.raises(OSError):
            PretendCampus(port=campus.port).__enter__()
        with pytest.raises(httpx.ReadTimeout):
            httpx.post(f"{campus.endpoint}/chat/completions", json={"model": DEEPSEEK, "messages": HELLO},
                       headers=HEADERS, timeout=0.2, trust_env=False)
        started = time.monotonic()
    assert time.monotonic() - started < 5
    assert re.fullmatch(r"http://127\.0\.0\.1:\d+/api/v1", campus.endpoint)


@pytest.mark.parametrize("schema, value", [
    ({"type": "object", "properties": {"a": {"type": "string"}, "b": {"type": "number"}}, "required": ["a"]}, {"a": ""}),
    ({"type": "array", "items": {"type": "integer", "minimum": 3}, "minItems": 2}, [3, 3]),
    ({"$defs": {"One": {"const": 1}}, "anyOf": [{"$ref": "#/$defs/One"}, {"type": "null"}]}, 1),
    ({"type": "boolean"}, False),
    ({"type": ["number", "null"]}, None),
])
def test_the_shortest_answer_in_a_form(schema, value):
    assert fitting(schema) == value
