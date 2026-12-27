"""The routes of the Models page: every answer and refusal, and that a key can neither come in nor go out."""

import json
from collections.abc import Callable

import httpx
import pytest

from hive_common import pages
from hive_exec import rules
from hive_exec.errors import NotFound, Refused
from hive_exec.http.app import create_app
from hive_exec.http.stream import Presence
from hive_exec.testing import build

SECRET = "sk-very-secret-1234"
SLOTS = "/api/exec/llm/slots"


class Engine:
    ready = True

    def __init__(self) -> None:
        self.ctx = build.make_ctx()
        self.ctx.state.state = None

    def put(self, event) -> None: ...


class Slots:
    """The answers of a SlotStore from a table."""

    def __init__(self) -> None:
        self.calls: list[tuple] = []
        self.refusal: Exception | None = None
        self.shown = build.slot("decide", key_present=True, last_check=build.example("executive", "model_check--name-is-gone"))

    def _call(self, *call) -> dict:
        self.calls.append(call)
        if self.refusal:
            raise self.refusal
        return self.shown

    def answers(self) -> list[dict]:
        return [self.shown]

    async def put(self, slot: dict, mission_open: Callable[[], bool]) -> dict:
        return self._call("put", slot, mission_open())

    async def retest(self, job: str, robot_id: str | None) -> dict:
        return self._call("retest", job, robot_id)

    def delete(self, job: str, robot_id: str | None, mission_open: bool) -> None:
        self._call("delete", job, robot_id, mission_open)


@pytest.fixture
def engine():
    return Engine()


@pytest.fixture
def slots():
    return Slots()


@pytest.fixture
async def http(engine, slots):
    app = create_app(engine, slots, Presence(engine.put))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost:8780",
                                 headers={"origin": rules.APP_ORIGINS[1]}) as client:
        yield client


async def test_all_slots(http, slots):
    answer = await http.get(SLOTS)
    assert answer.status_code == 200
    assert [pages.check(slot, "hive.model_slot/v1") for slot in answer.json()] == [slots.shown]


async def test_put_hands_over_the_page_and_whether_a_mission_is_open(http, slots, engine):
    page = build.slot("decide")
    answer = await http.put(f"{SLOTS}/decide", json=page)
    assert (answer.status_code, answer.json()) == (200, slots.shown)
    for state, is_open in (("executing", True), ("ending", True), ("ended", False)):
        engine.ctx.state.state = state
        await http.put(f"{SLOTS}/decide", json=page)
        assert slots.calls[-1] == ("put", page, is_open)
    assert slots.calls[0] == ("put", page, False)


@pytest.mark.parametrize("change", [
    {"job": "planner"}, {"api_key": SECRET}, {"key": SECRET}, {"endpoint": SECRET}, {"runs_on": "desktop"},
    {"consent": {"by": SECRET}}, {"vendor": SECRET * 1000},
])
async def test_put_refuses_a_bad_page_and_does_not_repeat_it(http, slots, change):
    answer = await http.put(f"{SLOTS}/decide", json=build.slot("decide") | change)
    assert answer.status_code == 422
    assert answer.json()["detail"]
    assert SECRET not in answer.text
    assert slots.calls == []


async def test_cloud_perception_needs_the_consent(http, slots):
    page = build.slot("cloud_perception")
    assert (await http.put(f"{SLOTS}/cloud_perception", json=page)).status_code == 200
    del page["consent"]
    answer = await http.put(f"{SLOTS}/cloud_perception", json=page)
    assert answer.status_code == 422
    assert "'consent' is a required property" in answer.text


@pytest.mark.parametrize("refusal", ["check_failed", "model_not_allowed", "wrong_state"])
async def test_a_refusal_is_a_page(http, slots, refusal):
    slots.refusal = Refused(refusal, "The model did not pass its check. " * 20)
    answer = await http.put(f"{SLOTS}/decide", json=build.slot("decide"))
    assert answer.status_code == 409
    assert pages.check(answer.json(), "hive.exec_refusal/v1")["refusal"] == refusal


async def test_delete(http, slots):
    answer = await http.delete(f"{SLOTS}/look", params={"robot_id": "drone-01"})
    assert (answer.status_code, answer.content) == (204, b"")
    assert (await http.delete(f"{SLOTS}/look")).status_code == 204
    assert slots.calls == [("delete", "look", "drone-01", False), ("delete", "look", None, False)]
    slots.refusal = NotFound("There is no such slot.")
    assert (await http.delete(f"{SLOTS}/look")).status_code == 404
    slots.refusal = Refused("wrong_state", "A mission is open.")
    assert (await http.delete(f"{SLOTS}/look")).status_code == 409


async def test_a_suspended_mission_does_not_run_so_models_can_change(http, slots, engine):
    engine.ctx.state.state = "suspended"
    page = build.slot("decide")
    assert (await http.put(f"{SLOTS}/decide", json=page)).status_code == 200
    assert (await http.delete(f"{SLOTS}/decide")).status_code == 204
    assert slots.calls == [("put", page, False), ("delete", "decide", None, False)]


async def test_the_test_button(http, slots):
    answer = await http.post(f"{SLOTS}/planner/test")
    assert (answer.status_code, answer.json()) == (200, slots.shown)
    await http.post(f"{SLOTS}/decide/test?robot_id=drone-01")
    assert slots.calls == [("retest", "planner", None), ("retest", "decide", "drone-01")]
    slots.refusal = NotFound("There is no such slot.")
    assert (await http.post(f"{SLOTS}/planner/test")).status_code == 404


async def test_an_unknown_job_or_a_wrong_robot_id_reaches_nothing(http, slots):
    for job in ("chat", "..%2f..", "decide%0a"):
        assert (await http.put(f"{SLOTS}/{job}", json=build.slot("decide"))).status_code == 404
        assert (await http.delete(f"{SLOTS}/{job}")).status_code == 404
        assert (await http.post(f"{SLOTS}/{job}/test")).status_code == 404
    for robot in ("../x", "drone", SECRET):
        for answer in (await http.delete(f"{SLOTS}/look", params={"robot_id": robot}),
                       await http.post(f"{SLOTS}/look/test", params={"robot_id": robot})):
            assert answer.status_code == 422
            assert robot not in answer.text
    assert slots.calls == []


def test_the_page_of_a_slot_has_no_place_for_a_key():
    slot = json.loads((pages.FOLDER / "executive" / "model_slot.schema.json").read_text("utf-8"))
    assert [name for name in slot["properties"] if "key" in name] == ["key_present"]
    assert slot["properties"]["key_present"]["type"] == "boolean"
    assert slot["additionalProperties"] is False
