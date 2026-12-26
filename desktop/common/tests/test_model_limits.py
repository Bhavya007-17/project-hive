"""The limits on calls at the same time, for many random orders of starts, ends, failures and cancellations."""

import asyncio
import json
import random
import time
from collections import Counter

import httpx
import pytest

from hive_common import models
from hive_common.model_slots import Keys, SlotReader
from hive_common.model_types import ModelAsk
from hive_common.models import ModelClient, Shares

ARC, OTHER = "https://llm-api.arc.vt.edu/api/v1", "https://api.example.com/v1"
MODELS = {"planner": ("big", ARC), "decide": ("big", ARC), "look": ("small", ARC), "code_reader": ("small", OTHER), "veto": ("judge", ARC)}
WAYS = ("answers", "answers", "answers", "hangs", "breaks off", "is gone", "has no room")
SHARES = Shares(total=3, per_model=2, veto=1)
ANSWER = 'data: {"choices": [{"delta": {"content": "Yes."}, "finish_reason": "stop"}]}\n\ndata: [DONE]\n\n'
FAST = 2000.0  # seconds of the client's clock in one second, so that a call that hangs ends in a tenth of a second


class Clock:
    def time(self):
        return 1798113661.9 + self.monotonic()

    def monotonic(self):
        return time.monotonic() * FAST


class Service(httpx.AsyncBaseTransport):
    """Counts the requests that are open at the same time: all, per model and for the veto."""

    def __init__(self, rng, ways=WAYS):
        self.rng, self.ways = rng, ways
        self.open, self.most = Counter(), Counter()

    async def handle_async_request(self, request):
        model, way = json.loads(request.content)["model"], self.rng.choice(self.ways)
        names = ("total", (request.url.host, model))
        self.open.update(names)
        self.most |= self.open
        try:
            await asyncio.sleep(self.rng.random() * 0.004)
            if way == "hangs":
                await asyncio.Event().wait()
            if way == "is gone":
                raise httpx.ReadError("gone")
            if way == "has no room":
                return httpx.Response(429, headers={"Retry-After": self.rng.choice(["1", "9", "soon"])})
            if model == "judge":
                return httpx.Response(200, json={"answers": {"check": {"type": "noul", "noul": 0.5}}})
            return httpx.Response(200, text="" if way == "breaks off" else ANSWER)
        finally:
            self.open.subtract(names)


def client_for(tmp_path, service):
    slots = [{"schema": "hive.model_slot/v1", "job": job, "endpoint": endpoint, "model_id": model, "runs_on": "campus", "chosen_by": "Sam"}
             for job, (model, endpoint) in MODELS.items()]
    file = tmp_path / "slots.json"
    file.write_text(json.dumps(slots), "utf-8")
    return ModelClient("executive", SlotReader(file), Keys({ARC: "one", OTHER: "two"}), clock=Clock(),
                       http=httpx.AsyncClient(transport=service), shares=SHARES)


def question(job):
    return ModelAsk(job=job, messages=[{"role": "user", "content": "Is it there?"}], schema=None, temperature=0, max_output=10, prompt_version="prompt@1")


def all_places_are_free(client):
    gates = client._gates
    free = gates._total._value, gates._veto._value, {gate._value for gate in gates._models.values()} or {SHARES.per_model}
    return free == (SHARES.total, SHARES.veto, {SHARES.per_model})


@pytest.mark.parametrize("seed", range(12))
async def test_the_limits_hold_and_every_place_comes_back(tmp_path, monkeypatch, seed):
    monkeypatch.setattr(models, "TICK_S", 0.001)
    rng = random.Random(seed)
    service = Service(rng)
    client = client_for(tmp_path, service)
    calls = []
    for _ in range(40):
        calls.append(asyncio.create_task(client.ask(question(rng.choice(list(MODELS))))))
        if rng.random() < 0.3:
            await asyncio.sleep(rng.random() * 0.004)
        if rng.random() < 0.3:
            rng.choice(calls).cancel()
    _, waiting = await asyncio.wait(calls, timeout=20)
    assert not waiting
    assert all(call.cancelled() or call.result().result == "answered" or call.result().reason for call in calls)
    assert service.most["total"] == SHARES.total  # the limit was reached, and nothing went over it
    assert service.most[("llm-api.arc.vt.edu", "judge")] == SHARES.veto
    assert max(most for name, most in service.most.items() if name != "total") == SHARES.per_model
    assert not any(service.open.values())
    assert all_places_are_free(client)


@pytest.mark.parametrize("job", ["planner", "veto"])
@pytest.mark.parametrize("way", sorted(set(WAYS)))
async def test_a_call_that_is_canceled_at_any_moment_gives_its_place_back(tmp_path, monkeypatch, job, way):
    monkeypatch.setattr(models, "TICK_S", 0)
    service = Service(random.Random(1), (way,))
    service.rng.random = lambda: 0.0
    client = client_for(tmp_path, service)
    for turns in range(60):
        call = asyncio.create_task(client.ask(question(job)))
        for _ in range(turns):
            await asyncio.sleep(0)
        call.cancel()
        await asyncio.wait([call], timeout=5)
        assert call.done()
        assert not any(service.open.values())
        assert all_places_are_free(client)
