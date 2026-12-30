"""The steps that a person does by hand: the card, the click, the proof after it, and the limit of 60 seconds."""

import sys
import types
from pathlib import Path

import pytest
from hive_common import pages

from hive_exec import fold, persons, rules
from hive_exec.errors import Refused, WorldDown
from hive_exec.testing import build
from hive_exec.types import RobotNow

sys.path.append(str(Path(__file__).parent))  # pytest's import mode "importlib" does not add it
from test_cards import package_of
from test_fold import BUDGETS, script_rows
from test_repair import failed_state, repaired

ROBOTS = ("rover-01", "mule-01", "drone-01")


def act(words=None, name="Sam"):
    page = {"schema": "hive.operator_act/v1", "act_id": "act-6b21", "operator_name": name} | ({"words": words} if words else {})
    return pages.check(page, "hive.operator_act/v1")


def make(state, now):
    """A context at time `now`: every robot is tested and ready, and shared perception knows every place well."""
    ctx = build.make_ctx(state)
    ctx.clock.set(now - ctx.clock.zero)
    for robot_id in ROBOTS:
        ctx.fleet.robots[robot_id] = RobotNow(robot_id, record=build.record(robot_id), package=package_of(robot_id),
                                              heartbeat=build.heartbeat(robot_id), heartbeat_mono=ctx.clock.mono(), gateway=build.gateway(robot_id))
    ctx.world.answers["query"] = lambda request: {"robots": [pose(request["name"], ctx.clock.now())]}
    return ctx


def pose(robot_id, seen_at, sigma=0.02):
    place = {"map_session": "m12.s1", "x_m": 0.0, "y_m": 0.0, "z_m": 0.0, "yaw_rad": 0.0,
             "sigma_x_m": sigma, "sigma_y_m": sigma, "sigma_z_m": sigma, "sigma_yaw_rad": 0.01}
    return {"robot_id": robot_id, "pose": place, "state": "good", "captured_at": seen_at, "corrected_at": seen_at,
            "frame_version": 1, "observation_id": "o621"}


def before(task_id):
    """The good mission just before the card of `task_id` was shown."""
    rows, _ = script_rows("good")
    at = next(i for i, r in enumerate(rows) if r["event"] == "person_step" and r["task_id"] == task_id)
    return make(fold.rebuild(rows[:at], BUDGETS), rows[at - 1]["at"] + 1)


def later(ctx, seconds):
    """Time goes on, and the agents keep sending their heartbeats."""
    ctx.clock.set(ctx.clock.t + seconds)
    for robot in ctx.fleet.robots.values():
        robot.heartbeat_mono = ctx.clock.mono()


async def shown(task_id):
    ctx = before(task_id)
    await persons.show(ctx, task_id)
    return ctx


async def pressed(task_id):
    ctx = await shown(task_id)
    later(ctx, 5)
    await persons.on_done(ctx, task_id, act())
    later(ctx, 1)
    return ctx


@pytest.mark.parametrize(("task_id", "words"), [
    ("t2", "Safety pilot: take the remote, check its switches and press Done when you are ready."),
    ("t9", "Change the drone battery and leave the drone on its pad. Press Done when the app shows its link and clock as good."),
    ("t17", "Safety pilot: press Done when you are ready for the last flight.")])
async def test_the_card_says_what_to_do_and_when_to_press(task_id, words):
    ctx = await shown(task_id)
    assert ctx.rows[-1]["words"] == words
    rec = ctx.state.tasks[task_id]
    assert (rec.state, rec.shown_at, rec.done_at) == ("running", ctx.clock.now(), None)


@pytest.mark.parametrize("task_id", ["t2", "t9", "t10"])
async def test_done_and_proved(task_id):
    ctx = await pressed(task_id)
    await persons.check(ctx, task_id)
    row = ctx.rows[-1]
    assert row["event"] == "proof"
    proof = pages.check(row["message"], "hive.proof/v1")
    assert (proof["verdict"], proof["checks"][0]["anchor_at"]) == ("proved", ctx.state.tasks[task_id].done_at)
    assert ctx.state.tasks[task_id].state == "done"


async def test_nothing_is_written_while_the_place_is_not_known():
    ctx = await pressed("t9")
    ctx.world.answers["query"] = lambda request: {"robots": [pose("drone-01", ctx.clock.now(), sigma=5.0)]}
    count = len(ctx.rows)
    await persons.check(ctx, "t9")
    assert len(ctx.rows) == count
    assert ctx.state.tasks["t9"].state == "running"
    assert "CheckPerson:t9" in ctx.mem.tried


async def test_evidence_from_before_the_click_does_not_count():
    ctx = await pressed("t9")
    old = ctx.state.tasks["t9"].done_at - 1
    ctx.world.answers["query"] = lambda request: {"robots": [pose("drone-01", old)]}
    await persons.check(ctx, "t9")
    assert ctx.state.tasks["t9"].state == "running"


@pytest.mark.parametrize(("task_id", "robot_id"), [("t9", "drone-01"), ("t10", "mule-01")])
async def test_a_robot_that_is_still_stopped_is_not_done(task_id, robot_id):
    ctx = await pressed(task_id)
    ctx.fleet.robots[robot_id].gateway["latched"] = True
    await persons.check(ctx, task_id)
    assert ctx.state.tasks[task_id].state == "running"
    ctx.fleet.robots[robot_id].gateway["latched"] = False
    await persons.check(ctx, task_id)
    assert ctx.state.tasks[task_id].state == "done"


async def test_the_pilot_step_waits_for_the_preflight_check_of_a_drone_on_the_ground():
    ctx = await pressed("t2")
    drone = ctx.fleet.robots["drone-01"].gateway["drone"]
    drone["preflight_ok"] = False
    await persons.check(ctx, "t2")
    assert ctx.state.tasks["t2"].state == "running"
    drone["landed_state"] = "in_air"  # a drone that hovers has no preflight check to pass
    await persons.check(ctx, "t2")
    assert ctx.state.tasks["t2"].state == "done"


async def test_still_open_after_the_wait_asks_the_lead():
    ctx = await pressed("t9")
    ctx.world.answers["query"] = lambda request: {"robots": []}
    later(ctx, rules.PERSON_WAIT_S - 2)
    await persons.check(ctx, "t9")
    assert ctx.rows[-1]["event"] == "person_step"
    later(ctx, 2)
    await persons.check(ctx, "t9")
    row = ctx.rows[-1]
    assert (row["event"], row["reason"], row["class"], row["decided_by"]) == ("recovery", "PRECONDITION_MISSING", "world_changed", "code")
    assert "drone-01" in row["words"] and "Press Done again" in row["words"]
    assert (ctx.state.state, ctx.state.ask["task_id"]) == ("recovering", "t9")


async def test_a_second_done_answers_the_question_about_the_first():
    ctx = await pressed("t9")
    ctx.world.answers["query"] = lambda request: {"robots": []}
    later(ctx, rules.PERSON_WAIT_S)
    await persons.check(ctx, "t9")
    assert ctx.state.state == "recovering"
    await persons.on_done(ctx, "t9", act(name="Alex"))
    assert (ctx.state.state, ctx.state.ask) == ("executing", None)
    ctx.world.answers["query"] = lambda request: {"robots": [pose("drone-01", ctx.clock.now() + 1)]}
    later(ctx, 2)
    await persons.check(ctx, "t9")
    assert ctx.state.tasks["t9"].state == "done"


async def test_a_silent_world_is_an_error_until_the_wait_is_over():
    ctx = await pressed("t9")
    ctx.world.down = True
    with pytest.raises(WorldDown):
        await persons.check(ctx, "t9")
    later(ctx, rules.PERSON_WAIT_S)
    await persons.check(ctx, "t9")
    assert ctx.rows[-1]["event"] == "recovery"


async def test_a_second_done_starts_the_wait_again():
    ctx = await pressed("t9")
    first = ctx.state.tasks["t9"].done_at
    later(ctx, rules.PERSON_WAIT_S - 5)
    await persons.on_done(ctx, "t9", act(name="Alex"))
    rec = ctx.state.tasks["t9"]
    assert (rec.done_at, rec.done_by) == (ctx.clock.now(), "Alex")
    ctx.world.answers["query"] = lambda request: {"robots": [pose("drone-01", first + 1)]}
    later(ctx, 10)
    await persons.check(ctx, "t9")
    assert (rec.state, ctx.rows[-1]["event"]) == ("running", "person_step")


async def test_cannot_suspends_the_mission(monkeypatch):
    ctx = await shown("t9")
    calls = []

    async def suspend(ctx, cause, **fields):
        calls.append((cause, fields))

    monkeypatch.setitem(sys.modules, "hive_exec.suspend", types.SimpleNamespace(suspend=suspend))
    monkeypatch.setattr("hive_exec.suspend", sys.modules["hive_exec.suspend"], raising=False)
    await persons.on_cannot(ctx, "t9", act("There is no charged battery."))
    assert ctx.rows[-1]["words"] == "Sam cannot do this step: There is no charged battery."
    assert ctx.state.tasks["t9"].done_at is None
    [(cause, fields)] = calls
    assert (cause, fields["act"]["operator_name"]) == ("person_step", "Sam")


@pytest.mark.parametrize("task_id", ["t9", "t8", "t99"])
async def test_a_click_on_a_step_that_is_not_open_is_refused(task_id):
    ctx = before("t9")
    for click in (persons.on_done, persons.on_cannot):
        with pytest.raises(Refused) as refused:
            await click(ctx, task_id, act("No."))
        assert refused.value.refusal == "wrong_state"
    assert ctx.rows == []


def floor(ctx, verdict, made_at):
    page = build.example("executive", "arena_report--boxes-too-close" if verdict == "failed" else "arena_report--fine-on-map")
    return page | {"mission_id": ctx.state.mission_id, "made_at": made_at}


async def fixing(monkeypatch, verdict):
    """The mission after a failed floor check, with the step that moves the boxes shown and done."""
    state = failed_state("t3", "PRECONDITION_MISSING")
    state.arena = build.example("executive", "arena_report--boxes-too-close") | {"made_at": state.attempts[state.tasks["t3"].attempt_id].sent_at}
    _, plan = repaired(state, "t3")
    ctx = make(state, state.arena["made_at"] + 5)
    ctx.write("recovery", "The floor does not fit.", reason="PRECONDITION_MISSING", decided_by="lead", task_id="t3", **{"class": "world_changed"})
    ctx.write("plan_proposed", "The floor must be put right first.", message=plan)
    ctx.write("plan_approved", "Sam approves.", operator_name="Sam", message={
        "schema": "hive.approval/v1", "plan_version": plan["plan_version"], "digest": plan["digest"], "decision": "approve",
        "operator_name": "Sam", "allow": []})
    step = next(t["task_id"] for t in plan["tasks"] if t["kind"] == "person" and t["person"]["step"] == "fix_layout")
    await persons.show(ctx, step)
    await persons.on_done(ctx, step, act())
    later(ctx, 2)
    asked = []

    async def check_on_map(c):
        asked.append(c.now)
        return floor(ctx, verdict, c.now)

    monkeypatch.setattr("hive_exec.arena.check_on_map", check_on_map)
    return ctx, step, asked


async def test_moved_boxes_are_proved_by_a_new_report_of_the_floor(monkeypatch):
    ctx, step, asked = await fixing(monkeypatch, "proved")
    await persons.check(ctx, step)
    assert [r["event"] for r in ctx.rows[-2:]] == ["arena_checked", "proof"]
    assert ctx.state.tasks[step].state == "done"
    assert len(asked) == 1


async def test_a_good_report_from_before_the_click_does_not_prove_the_step(monkeypatch):
    ctx, step, _ = await fixing(monkeypatch, "failed")
    ctx.state.arena = floor(ctx, "proved", ctx.state.tasks[step].done_at - 1)

    async def cannot_say(c):
        return floor(ctx, "proved", c.now) | {"verdict": "unproven"}

    monkeypatch.setattr("hive_exec.arena.check_on_map", cannot_say)
    await persons.check(ctx, step)
    assert ctx.rows[-1]["event"] != "proof"
    assert ctx.state.tasks[step].state == "running"


async def test_a_floor_that_still_does_not_fit_is_written_once_and_asks_the_lead(monkeypatch):
    ctx, step, asked = await fixing(monkeypatch, "failed")
    await persons.check(ctx, step)
    assert ctx.rows[-1]["event"] == "person_step"
    later(ctx, rules.PERSON_WAIT_S)
    await persons.check(ctx, step)
    assert [r["event"] for r in ctx.rows[-2:]] == ["arena_checked", "recovery"]
    assert ctx.rows[-1]["reason"] == "PRECONDITION_MISSING"
    assert len(asked) == 2
