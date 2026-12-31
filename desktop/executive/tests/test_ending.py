"""The end of a mission: when it may be called done, the order of the checklist, and what each of the 14 points says."""

import json
import sqlite3
import sys
from dataclasses import replace
from pathlib import Path

import pytest
from hive_common import pages

from hive_exec import ending, flow, fold, leases, log, rules
from hive_exec import events as ev
from hive_exec.engine import Engine
from hive_exec.errors import Refused
from hive_exec.margins import Margins
from hive_exec.settings import Settings
from hive_exec.testing import build
from hive_exec.testing.fakes import FakeAgents, FakeComposer, FakeGateways, FakeModels, FakeSlots, FakeWorld

sys.path.append(str(Path(__file__).parent))  # pytest's import mode "importlib" does not add it
from test_fold import BUDGETS, script_rows
from test_persons import ROBOTS, act, later, make, pose

SCRIPTS = ("good", "box-not-on-deck", "robot-changed", "nothing-red")
LANDS_S = 120 + 90  # the longest hover (M-hover-cap) and the time of a landing


def saved(code="ok", sentence=""):
    head = {"code": code, "sentence": sentence, "mission_id": "m12", "map_session": "m12.s1", "store_version": 860, "answered_at": 1798114795.3}
    return {"answer": head, "contents_file": "/var/hive/missions/m12/contents.json"}


def write_contents(folder, name="mission_folder--red_box_done"):
    """The list of the saved files, as shared perception leaves it in the folder of the mission."""
    (folder / "m12" / "contents.json").write_text(json.dumps(build.example("perception", name)), "utf-8")


def context(tmp_path, rows):
    """The mission after these rows, with its log on the disk. Every robot is connected, stands still and is seen well."""
    ctx = make(fold.rebuild(rows, BUDGETS), rows[-1]["at"] + 1)
    ctx.settings = replace(ctx.settings, missions_dir=tmp_path)
    (tmp_path / "m12").mkdir()
    mission_log = log.MissionLog.create(tmp_path / "m12", "m12")
    for row in rows:
        mission_log.append(row)
    fake_write = ctx.write

    def write(event, words, **fields):
        row = fake_write(event, words, **fields)
        mission_log.append(row)
        return row

    ctx.write, ctx.log = write, mission_log
    ctx.mem.executive_epoch = ctx.ids.epoch()
    held = frozenset(grant.grant_id for grant in ctx.state.grants.values() if grant.state != "back")
    for robot in ctx.fleet.robots.values():
        robot.stream_open, robot.runtime_epoch, robot.still_mono, robot.hello_grants = True, "run-1", 0.0, held
    fresh(ctx)
    ctx.world.answers["close_mission"] = lambda request: saved()
    return ctx


def fresh(ctx):
    """New places and new readings of the jaws."""
    for robot in ctx.fleet.robots.values():
        robot.pose = pose(robot.robot_id, ctx.clock.now())
        if "gripper" in (robot.gateway or {}):
            robot.gateway["gripper"]["seen_at"] = ctx.clock.now()


def before_end(tmp_path, name="good"):
    """A mission of the script just before its row `ending`, and its row `ended`."""
    rows, _ = script_rows(name)
    at = next(i for i, row in enumerate(rows) if row["event"] == "ending")
    return context(tmp_path, rows[:at]), rows


def in_work(tmp_path, task_id="t15"):
    """The good mission while the rover does this task: it holds the right to move, for t15 also the one to the deck."""
    rows, _ = script_rows("good")
    at = max(i for i, row in enumerate(rows) if row["event"] == "grant" and f".{task_id}." in row["message"]["holder"])
    return context(tmp_path, rows[:at + 1])


async def beat(ctx, robot_id="rover-01"):
    """The agent says that it holds no right any more."""
    robot = ctx.fleet.robots[robot_id]
    robot.heartbeat = build.heartbeat(robot_id, at=ctx.clock.now(), grants_held=[])
    await leases.on_beat(ctx, robot_id)


async def closed(ctx):
    """The closing job runs to its end, as in the engine."""
    event = await ctx.jobs.pop("close")
    await ending.on_closed(ctx, event.answer)


async def finish(ctx, unplaced=(), seconds=3):
    """The whole checklist with agents that answer. Nobody knows where the robots `unplaced` are. Gives the row `ended`."""
    for _ in range(seconds):
        for robot_id in unplaced:
            ctx.fleet.robots[robot_id].pose = None
        await ending.go_on(ctx)
        if "close" in ctx.jobs:
            break
        later(ctx, 1)
        for robot_id in ROBOTS:
            await beat(ctx, robot_id)
        fresh(ctx)
    write_contents(ctx.settings.missions_dir)
    await closed(ctx)
    return ctx.rows[-1]


async def restarted(tmp_path, rows, composer=None):
    """The real engine on fakes, after a restart with these rows on the disk."""
    (tmp_path / "m12").mkdir()
    mission_log = log.MissionLog.create(tmp_path / "m12", "m12")
    for row in rows:
        mission_log.append(row)
    mission_log.close()
    write_contents(tmp_path)
    world, composer = FakeWorld(), composer or FakeComposer()
    world.answers["close_mission"] = lambda request: saved()
    composer.records = [build.record(robot_id) for robot_id in ROBOTS]
    engine = Engine(Settings(missions_dir=tmp_path), Margins(build.margins()), world.clock, build.FakeIds(), agents=FakeAgents(),
                    gateways=FakeGateways(), composer=composer, world=world, models=FakeModels(), slots=FakeSlots())
    await engine.start()
    return engine


async def pressed_end(engine, *before, seconds=30):
    """The lead presses End. Gives the seconds until the mission has ended, at most `seconds`."""
    for event in (*before, ev.End(act())):
        engine.put(event)
    await engine.drain()
    for passed in range(seconds):
        if engine.ctx.state.state == "ended":
            return passed
        await tick(engine)
    return seconds


async def tick(engine):
    later(engine.ctx, 1)
    engine.put(ev.Tick())
    await engine.drain()


def on_disk(tmp_path):
    mission_log = log.MissionLog.open(tmp_path / "m12")
    try:
        return mission_log.rows()
    finally:
        mission_log.close()


def results(row):
    return {point["point"]: point["result"] for point in row["points"]}


def words(row, name):
    return next(point for point in row["points"] if point["point"] == name).get("words", "")


def events(ctx):
    return [row["event"] for row in ctx.rows]


# ---- the missions of the script

@pytest.mark.parametrize("name", SCRIPTS)
async def test_the_ends_of_the_script(tmp_path, name):
    ctx, rows = before_end(tmp_path, name)
    script = {row["event"]: row for row in rows if row["event"] in ("ending", "ended")}
    if name == "robot-changed":
        ctx.fleet.robots["mule-01"].record["paused"] = [{"skill": "dock_to", "says": "The place of the LiDAR changed since the approval."}]
    reason = script["ended"]["end_reason"]
    await ending.begin(ctx, reason, act() if reason == "ended_by_lead" else None)
    row = await finish(ctx, unplaced=["mule-01"] if name == "nothing-red" else [])  # the mule still stands beside the arena
    assert (row["event"], row["end_reason"], row.get("operator_name")) == ("ended", reason, script["ended"].get("operator_name"))
    assert [p["point"] for p in row["points"]] == list(pages.values("executive:end_point"))
    assert results(row) == results(script["ended"])
    assert words(row, "poses_written") == words(script["ended"], "poses_written")
    assert ctx.rows[0]["words"] == script["ending"]["words"]
    assert ctx.state.state == "ended"


async def test_a_good_end_says_so_and_asks_for_the_floor(tmp_path):
    ctx, _ = before_end(tmp_path)
    await ending.begin(ctx, "done")
    row = await finish(ctx)
    assert events(ctx) == ["ending", "ended"]
    assert row["words"] == "The red box is in home base."
    assert words(row, "arena_handed_back") == "Take the box off the mule and clear the floor."
    sessions = [call for call in ctx.agents.calls if call[0] == "put_session"]
    assert {(robot_id, page["mission_epoch"], page["suspended"], "mission_id" in page) for _, robot_id, page in sessions} == {
        (robot_id, 0, False, False) for robot_id in ROBOTS}


async def test_words_for_a_box_that_was_never_touched_and_a_changed_robot(tmp_path):
    ctx, _ = before_end(tmp_path, "robot-changed")
    ctx.fleet.robots["mule-01"].record["paused"] = [{"skill": "dock_to", "says": "The place of the LiDAR changed since the approval."}]
    await ending.begin(ctx, "ended_by_lead", act())
    row = await finish(ctx)
    assert row["words"] == "Ended by Sam. The box was not moved."
    assert words(row, "box_state") == "The box was never touched. It stands in its place."
    assert words(row, "arena_handed_back") == "Clear the floor. Add the mule again before the next mission."


async def test_words_when_nothing_red_was_found(tmp_path):
    ctx, _ = before_end(tmp_path, "nothing-red")
    await ending.begin(ctx, "object_not_found")
    row = await finish(ctx)
    assert words(row, "box_state") == "No red box was found. A person checks where it is."
    assert words(row, "arena_handed_back") == "Clear the floor. For a new run, put the red box out."


async def test_words_for_a_box_that_was_seen_but_not_tied_to_the_map(tmp_path):
    rows, _ = script_rows("good")
    at = next(i for i, row in enumerate(rows) if row["event"] == "proof" and row["message"]["checks"][0]["check"]["pred"] == "bound")
    ctx = context(tmp_path, rows[:at])
    await ending.begin(ctx, "ended_by_lead", act())
    row = await finish(ctx)
    assert words(row, "box_state") == "A red box was seen, but nobody knows which box of the map it is. A person checks where it is."


def at_first(rows, *names):
    return next(i for i, row in enumerate(rows) if row["event"] in names)


@pytest.mark.parametrize("until", [("plan_approved",), ("dispatch_intent", "person_step")])
async def test_an_end_before_the_first_task_asks_nobody_to_look_for_a_box(tmp_path, until):
    rows, _ = script_rows("good")
    ctx = context(tmp_path, rows[:at_first(rows, *until)])
    await ending.begin(ctx, "ended_by_lead", act())
    row = await finish(ctx)
    assert (results(row)["box_state"], results(row)["arena_handed_back"]) == ("done", "done")
    assert words(row, "box_state") == "No robot got a task, so this mission moved nothing."
    assert words(row, "arena_handed_back") == "No robot got a task, so there is nothing to clear."


async def test_an_end_before_the_first_task_still_says_what_a_person_must_do(tmp_path):
    rows, _ = script_rows("good")
    ctx = context(tmp_path, rows[:at_first(rows, "plan_approved")])
    ctx.fleet.robots["mule-01"].record["paused"] = [{"skill": "dock_to", "says": "The place of the LiDAR changed since the approval."}]
    ctx.fleet.robots["rover-01"].gateway["gripper"]["stalled"] = True
    await ending.begin(ctx, "ended_by_lead", act())
    row = await finish(ctx)
    assert (results(row)["box_state"], words(row, "box_state")) == ("needs_person", "The rover still holds the box.")
    assert results(row)["arena_handed_back"] == "needs_person"
    assert words(row, "arena_handed_back").startswith("Press the robot's red button")
    ctx.fleet.robots["rover-01"].gateway["gripper"]["stalled"] = False
    assert next(p for p in ending.points(ctx.state, ctx.fleet, replace(ctx.mem, end_points={})) if p["point"] == "arena_handed_back") == {
        "point": "arena_handed_back", "result": "needs_person", "words": "Add the mule again before the next mission."}


# ---- begin

@pytest.mark.parametrize("state", [None, "ending", "ended"])
async def test_what_is_over_cannot_be_ended(state):
    ctx = build.make_ctx()
    ctx.state.state = state
    with pytest.raises(Refused) as refused:
        await ending.begin(ctx, "ended_by_lead", act())
    assert (refused.value.refusal, ctx.rows) == ("wrong_state", [])


@pytest.mark.parametrize("state", [s for s in pages.values("executive:mission_state") if s not in ("ending", "ended")])
async def test_end_is_possible_in_every_other_state(state):
    ctx = build.make_ctx()
    ctx.state.state = state
    gen = ctx.mem.planner_gen
    await ending.begin(ctx, "ended_by_lead", act("The room is needed."))
    assert (ctx.state.state, ctx.state.ending_reason) == ("ending", "ended_by_lead")
    assert ctx.rows[-1]["words"] == "Sam ends the mission: The room is needed. The checklist runs."
    assert ctx.mem.planner_gen == gen + 1  # an answer of the planner that comes now is dropped


def last_look(ctx):
    """The proof of the last look, which shows all checks of the goal."""
    return ctx.state.tasks["t18"].proof["checks"]


@pytest.mark.parametrize("spoil", ["unproven", "failed", "missing", "moved"])
@pytest.mark.parametrize("looks_left", [1, 0])
async def test_done_needs_every_check_of_the_goal(tmp_path, spoil, looks_left):
    """The planner hears first what is open, and the lead when no extra look is left."""
    ctx, _ = before_end(tmp_path)
    ctx.state.budgets["M-budget-look-again"] = looks_left
    ctx.world.answers["query"] = lambda request: {"zones": [], "find_status": "not_found", "objects": []}
    if spoil == "missing":
        ctx.state.tasks["t18"].proof = None
    elif spoil == "moved":  # the picture is older than the carry
        for entry in last_look(ctx):
            entry["evidence"][0]["captured_at"] = ctx.state.started_at
    else:
        last_look(ctx)[0]["verdict"] = spoil
    await ending.begin(ctx, "done")
    row = ctx.rows[-1]
    assert (events(ctx), row["reason"], row["decided_by"]) == (["recovery"], "PROOF_FAILED", "model" if looks_left else "code")
    assert "It is not proved that the box is in home base." in row["words"]
    assert ctx.mem.planner_busy == bool(looks_left)
    if looks_left:
        assert ctx.state.state == "executing"
        ctx.jobs.pop("planner").close()
    else:
        assert (ctx.state.state, ctx.state.ask["reason"]) == ("recovering", "PROOF_FAILED")


async def test_what_is_open_comes_with_what_the_newest_proof_says(tmp_path):
    ctx, _ = before_end(tmp_path)
    assert ending.still_open(ctx.state) == []
    number = next(i for i, entry in enumerate(last_look(ctx)) if entry["check"]["pred"] == "in_zone")
    last_look(ctx)[number] |= {"verdict": "unproven", "words": "The look is too old."}
    assert ending.still_open(ctx.state) == ["It is not proved that the box is in home base.", "The check says: The look is too old."]


async def test_a_check_that_the_lead_gave_up_is_named(tmp_path):
    ctx, _ = before_end(tmp_path)
    extra = {"pred": "in_zone", "args": ["rover-01", "home_base"], "fresh": {"after": "move_end", "max_age": "M-age-telemetry"}, "prover": "executive"}
    ctx.state.goal_pins = [*ctx.state.goal_pins, extra]
    ctx.state.plan["cannot_prove"] = ["No task proves that the rover is in home base."]
    await ending.begin(ctx, "done")
    assert events(ctx) == ["ending"]
    assert ctx.rows[-1]["words"] == (
        "The plan is done. The lead approved it as it is: No task proves that the rover is in home base. The end checklist begins.")


JAMMED = "The next team needs the room, and the box still hangs between the arm of the rover and the mule."


@pytest.mark.parametrize(("said", "shown"), [
    (" ".join([JAMMED] * 3), f"{JAMMED} {JAMMED}"), (JAMMED.rstrip("."), JAMMED), ("Why does it hang?", "Why does it hang?")])
async def test_the_row_of_the_end_shortens_only_the_words_of_the_lead(tmp_path, said, shown):
    ctx, _ = before_end(tmp_path)
    await ending.begin(ctx, "ended_by_lead", act(said))
    assert ctx.rows[-1]["words"] == f"Sam ends the mission: {shown} The checklist runs."


# ---- the order of the checklist

async def test_first_the_work_then_the_rights_then_the_files(tmp_path):
    ctx = in_work(tmp_path)
    await ending.begin(ctx, "ended_by_lead", act())
    await ending.go_on(ctx)
    calls = [(call[0], call[2] if call[0] == "revoke" else call[1]) for call in ctx.agents.calls]
    assert [name for name, _ in calls] == ["cancel", "revoke", "revoke"]
    assert [ctx.state.grants[grant_id].resource for name, grant_id in calls if name == "revoke"] == ["motion", "mule_deck"]
    assert events(ctx) == ["ending", "cancel_intent", "revoke", "revoke"]
    assert ctx.jobs == {}
    later(ctx, 1)
    await ending.go_on(ctx)
    assert (len(ctx.agents.calls), ctx.jobs) == (3, {})  # nothing is sent twice, and the files wait for the rights


async def test_nothing_opens_the_gripper_and_nobody_drives(tmp_path):
    ctx = in_work(tmp_path)
    await ending.begin(ctx, "ended_by_lead", act())
    later(ctx, 1)
    attempt = ctx.state.live_attempt()
    await ending.go_on(ctx)
    ctx.write("agent_event", "The rover stopped.", message=build.status(attempt.attempt_id, "canceled", robot_id="rover-01", at=ctx.clock.now()))
    ctx.fleet.robots["rover-01"].gateway["gripper"] |= {"gap_m": 0.126, "stalled": True}
    row = await finish(ctx)
    assert {call[0] for call in ctx.agents.calls} == {"cancel", "revoke", "put_session"}
    assert ctx.gateways.calls == []
    assert results(row) | {"load_safe": "", "box_state": "", "arena_handed_back": ""} == dict.fromkeys(results(row), "done") | {
        "load_safe": "", "box_state": "", "arena_handed_back": ""}
    assert [results(row)[p] for p in ("load_safe", "box_state", "arena_handed_back")] == ["needs_person"] * 3
    assert words(row, "load_safe") == words(row, "box_state") == "The rover still holds the box."
    assert "open the breaker" in words(row, "arena_handed_back")


async def test_a_lost_agent_leaves_points_unknown_and_does_not_block_the_end(tmp_path):
    ctx = in_work(tmp_path)
    ctx.agents.break_("rover-01")
    ctx.fleet.robots["rover-01"].stream_open = False
    await ending.begin(ctx, "ended_by_lead", act())
    await ending.go_on(ctx)
    ctx.clock.set(ctx.clock.t + ctx.margins.number("M-agent-silent") - 0.1)
    await ending.go_on(ctx)
    assert ctx.jobs == {}
    ctx.clock.set(ctx.clock.t + 0.2)
    fresh(ctx)
    row = await finish(ctx)
    assert {name for name, result in results(row).items() if result == "unknown"} == {"rights_back", "attempts_closed", "agents_told"}
    assert "rover-01" in words(row, "rights_back")
    assert words(row, "agents_told") == "The agent of rover-01 was not told that the mission is over."
    assert events(ctx)[-1] == "ended"


async def test_an_attempt_marked_unknown_is_closed(tmp_path):
    ctx = in_work(tmp_path)
    attempt = ctx.state.live_attempt()
    ctx.write("suspended", "The agent died.", cause="agent_down", robot_id="rover-01")
    await ending.begin(ctx, "ended_by_lead", act())
    await ending.go_on(ctx)
    later(ctx, ctx.margins.number("M-agent-silent"))
    row = await finish(ctx)
    assert ctx.state.attempts[attempt.attempt_id].state == "unknown"
    assert results(row)["attempts_closed"] == "done"
    assert words(row, "attempts_closed") == f"{attempt.attempt_id} is marked unknown."


# ---- what the robots show at the end

@pytest.mark.parametrize(("drone", "mode", "result"), [
    ({"landed_state": "in_air", "armed": True}, "agent", "needs_person"), ({"landed_state": "landing", "armed": True}, "agent", "needs_person"),
    ({"landed_state": "on_ground", "armed": True}, "agent", "needs_person"), ({"landed_state": "unknown"}, "agent", "unknown"),
    ({"landed_state": "in_air", "armed": True}, "pilot", "done")])
async def test_a_drone_in_the_air_is_landed_by_the_pilot(tmp_path, drone, mode, result):
    ctx, _ = before_end(tmp_path)
    gateway = ctx.fleet.robots["drone-01"].gateway
    gateway["drone"] |= drone
    gateway["mode"] = mode
    await ending.begin(ctx, "ended_by_lead", act())
    flies = mode == "agent" and drone["landed_state"] != "on_ground"
    pressed = ctx.clock.mono()
    row = await finish(ctx, seconds=LANDS_S + 1 if flies else 1)
    assert ctx.clock.mono() - pressed == (LANDS_S if flies else 0)
    assert results(row)["drone_down"] == result
    assert words(row, "arena_handed_back").startswith("Wait until the safety pilot has landed the drone.")  # nobody walks under it
    assert not [call for call in ctx.agents.calls if call[0] == "put_attempt"]


async def test_nobody_walks_under_a_drone_whose_gateway_is_gone(tmp_path):
    ctx, _ = before_end(tmp_path)
    ctx.fleet.robots["drone-01"].gateway = None  # as track.py leaves it when the gateway stays away
    await ending.begin(ctx, "ended_by_lead", act())
    row = await finish(ctx)
    assert (results(row)["drone_down"], words(row, "drone_down")) == ("unknown", "drone-01 does not report whether it flies.")
    assert words(row, "arena_handed_back").startswith("Wait until the safety pilot says that the drone is on the ground.")


@pytest.mark.parametrize("silent", ["robots", "package"])
async def test_nobody_walks_under_a_drone_that_the_composer_does_not_describe(tmp_path, silent):
    """The Executive restarts during a flight, and the Composer does not answer. Only the names say what the robots are."""
    async def down(*about):
        raise OSError("The Composer does not answer.")

    rows, _ = script_rows("good")
    flight = max(i for i, row in enumerate(rows) if row["event"] == "grant" and row["message"]["robot_id"] == "drone-01")
    composer = FakeComposer()
    setattr(composer, silent, down)
    engine = await restarted(tmp_path, rows[:flight + 1], composer)
    assert not any(robot.package for robot in engine.ctx.fleet.robots.values())
    waited = await pressed_end(engine, seconds=2 * LANDS_S)
    end = engine.ctx.state.end
    await engine.stop()
    assert waited >= LANDS_S
    assert words(end, "drone_down") == "drone-01 does not report whether it flies. The safety pilot looks and lands it."
    assert words(end, "load_safe") == "The gripper of rover-01 is not reported."
    assert words(end, "arena_handed_back").startswith("Wait until the safety pilot has landed the drone.")


def in_a_flight(tmp_path, task_id="t3"):
    """The good mission while the drone does this task."""
    ctx = in_work(tmp_path, task_id)
    ctx.fleet.robots["drone-01"].gateway["drone"] |= {"landed_state": "in_air", "armed": True}
    return ctx


async def test_a_flying_drone_gets_the_time_for_its_landing_and_everybody_else_stops(tmp_path):
    ctx = in_a_flight(tmp_path, "t8")
    landing = ctx.state.live_attempt().attempt_id
    await ending.begin(ctx, "ended_by_lead", act("The rover smells burnt."))
    row = ctx.rows[-1]
    assert (row["robot_id"], row["task_id"]) == ("drone-01", "t8")
    assert row["words"] == "Sam ends the mission: The rover smells burnt. The drone lands first, then the checklist runs."
    await ending.go_on(ctx)
    assert events(ctx) == ["ending"] and not ctx.jobs, "neither the goal nor the right is taken back"
    ctx.fleet.robots["drone-01"].gateway["drone"] |= {"landed_state": "on_ground", "armed": False}
    await ending.go_on(ctx)
    assert events(ctx) == ["ending"] and not ctx.jobs, "its agent has not said yet how the landing ended"
    later(ctx, 3)
    await ending.go_on(ctx)
    assert events(ctx) == ["ending", "cancel_intent", "revoke"]
    row = await finish(ctx, seconds=4)
    assert ctx.state.attempts[landing].cancel_asked and ctx.state.tasks["t8"].state == "interrupted"
    assert (row["event"], results(row)["drone_down"]) == ("ended", "done")
    assert not [note for note in ctx.mem.waits if note.startswith(flow.CHECKLIST)]


@pytest.mark.parametrize("why", ["the map is lost", "the mission is suspended", "a person is on the floor", "no landing is left"])
async def test_without_a_landing_that_may_go_out_the_drone_comes_down_by_itself(tmp_path, why):
    ctx = in_a_flight(tmp_path)
    if why == "the mission is suspended":
        ctx.write("suspended", "Sam holds the mission.", cause="lead_hold")
    elif why == "a person is on the floor":
        ctx.state.tasks["t9"].state = "running"
    elif why == "no landing is left":
        for task_id in ("t8", "t19"):
            ctx.state.tasks[task_id].state = "skipped"
    before = len(ctx.rows)
    await ending.begin(ctx, *(["map_lost"] if why == "the map is lost" else ["ended_by_lead", act()]))
    row = ctx.rows[before]
    assert row["robot_id"] == "drone-01" and "task_id" not in row
    assert row["words"].endswith("The drone lands by itself, then the end checklist begins." if why == "the map is lost"
                                 else "The drone lands by itself, then the checklist runs.")
    later(ctx, LANDS_S - 1)
    await ending.go_on(ctx)
    assert not ctx.jobs and ctx.state.live_attempt().cancel_asked
    ctx.fleet.robots["drone-01"].gateway["drone"] |= {"landed_state": "on_ground", "armed": False}
    row = await finish(ctx, seconds=5)
    assert (row["event"], results(row)["drone_down"]) == ("ended", "done")


async def test_a_drone_that_takes_off_while_its_goal_is_taken_back_is_waited_for(tmp_path):
    ctx = in_work(tmp_path, "t3")
    await ending.begin(ctx, "ended_by_lead", act())
    assert ctx.rows[-1]["words"] == "Sam ends the mission. The checklist runs."
    await ending.go_on(ctx)
    ctx.fleet.robots["drone-01"].gateway["drone"] |= {"landed_state": "taking_off", "armed": True}
    for _ in range(10):
        later(ctx, 1)
        await ending.go_on(ctx)
    assert not ctx.jobs and ctx.state.state == "ending"
    ctx.fleet.robots["drone-01"].gateway["drone"] |= {"landed_state": "on_ground", "armed": False}
    assert results(await finish(ctx, seconds=5))["drone_down"] == "done"


async def test_a_flying_drone_whose_link_is_lost_needs_a_person(tmp_path):
    ctx = in_a_flight(tmp_path)
    ctx.fleet.robots["drone-01"].gateway["link"] = {"state": "lost", "age_s": 9.0}
    await ending.begin(ctx, "ended_by_lead", act())
    row = await finish(ctx, seconds=LANDS_S + 5)
    assert (results(row)["drone_down"], words(row, "drone_down")) == (
        "needs_person", "drone-01 does not report whether it flies. The safety pilot looks and lands it.")


async def test_a_flight_of_the_pilot_is_no_matter_of_a_mission_that_moved_nothing(tmp_path):
    rows, _ = script_rows("good")
    ctx = context(tmp_path, rows[:at_first(rows, "plan_approved")])
    ctx.fleet.robots["drone-01"].gateway["drone"] |= {"landed_state": "in_air", "armed": True}
    ctx.fleet.robots["drone-01"].gateway["mode"] = "pilot"
    await ending.begin(ctx, "ended_by_lead", act())
    assert words(await finish(ctx), "arena_handed_back") == "No robot got a task, so there is nothing to clear."


@pytest.mark.parametrize(("gateway", "still_mono", "result"), [
    ({}, None, "needs_person"), ({"latched": True, "stop_state": "confirmed"}, None, "done"),
    ({"latched": True, "stop_state": "stopping"}, None, "needs_person"), ({"link": {"state": "lost", "age_s": 9.0}}, 0.0, "unknown"), (None, None, "unknown")])
async def test_standing_still_is_read_from_the_robot(tmp_path, gateway, still_mono, result):
    ctx, _ = before_end(tmp_path)
    mule = ctx.fleet.robots["mule-01"]
    mule.gateway, mule.still_mono = gateway if gateway is None else mule.gateway | gateway, still_mono
    await ending.begin(ctx, "done")
    row = await finish(ctx)
    assert results(row)["robots_still"] == result
    assert ("mule-01" in words(row, "robots_still")) == (result != "done")


@pytest.mark.parametrize(("gripper", "result"), [
    ({"gap_m": 0.14, "stalled": False}, "done"), ({"gap_m": 0.126, "stalled": False}, "needs_person"),
    ({"gap_m": 0.056, "stalled": True}, "needs_person"), ({"gap_m": 0.14, "stalled": False, "seen_at": 1798113600.0}, "unknown"), (None, "unknown")])
async def test_only_jaws_seen_empty_are_safe(tmp_path, gripper, result):
    ctx, _ = before_end(tmp_path)
    rover = ctx.fleet.robots["rover-01"].gateway
    if gripper is None:
        del rover["gripper"]
    else:
        rover["gripper"] |= gripper
    await ending.begin(ctx, "done")
    assert results(await finish(ctx))["load_safe"] == result


@pytest.mark.parametrize(("before_the_state_s", "since_the_state_s", "result"), [(0.1, 0.95, "done"), (1.5, 0.1, "unknown"), (0.1, 3.5, "unknown")])
async def test_jaws_are_read_as_often_as_the_gateway_sends_its_state(tmp_path, before_the_state_s, since_the_state_s, result):
    """The state comes once a second, so just before the next one its reading is older than M-age-gripper (1 s)."""
    ctx, _ = before_end(tmp_path)
    await ending.begin(ctx, "done")
    rover, sent_at = ctx.fleet.robots["rover-01"].gateway, ctx.clock.now() - since_the_state_s
    rover["sent_at"], rover["gripper"]["seen_at"] = sent_at, sent_at - before_the_state_s
    assert results(await finish(ctx))["load_safe"] == result


async def test_old_places_are_not_the_last_places(tmp_path):
    ctx, _ = before_end(tmp_path)
    await ending.begin(ctx, "done")
    ctx.fleet.robots["mule-01"].pose = pose("mule-01", ctx.clock.now() - 12)
    ctx.fleet.robots["drone-01"].pose = None
    row = await finish(ctx)
    assert results(row)["poses_written"] == "unknown"
    assert words(row, "poses_written") == "The newest place of mule-01 is 12 s old. The place of drone-01 was never reported."


async def test_the_place_of_a_box_that_was_moved_but_not_delivered(tmp_path):
    ctx, _ = before_end(tmp_path, "box-not-on-deck")
    await ending.begin(ctx, "ended_by_lead", act("The box is jammed between the rover and the mule."))
    row = await finish(ctx)
    assert row["words"] == "Ended by Sam. The box was not delivered."
    assert words(row, "box_state") == "The box was moved, and nobody saw where it is now. A person looks for it."
    assert "red button" in words(row, "arena_handed_back")


async def test_a_box_with_a_new_name_after_a_failed_grip_was_touched(tmp_path):
    """The jaws push the box away. The drone finds it half a metre further, and the map calls it by a new name."""
    ctx = in_work(tmp_path, "t14")
    lost = build.status(ctx.state.live_attempt().attempt_id, "failed", robot_id="rover-01", reason="OBJECT_LOST", at=ctx.clock.now())
    ctx.write("agent_event", "The box is gone.", message=lost)
    ctx.state.target = "box_23"
    await ending.begin(ctx, "ended_by_lead", act())
    row = await finish(ctx)
    assert row["words"] == "Ended by Sam. The box was not delivered."
    assert (results(row)["box_state"], words(row, "box_state")) == ("needs_person", "A robot tried to move the box. A person checks where it is.")
    assert "red button" in words(row, "arena_handed_back")


async def test_a_box_that_the_drone_found_again_under_its_old_name(tmp_path):
    rows, _ = script_rows("grip-fails")
    rows = json.loads(json.dumps(rows).replace("box_23", "box_17"))
    found = max(i for i, row in enumerate(rows) if row["event"] == "proof" and row["words"].endswith("tied to box_17."))
    ctx = context(tmp_path, rows[:found + 1])
    await ending.begin(ctx, "ended_by_lead", act())
    row = await finish(ctx)
    assert words(row, "box_state") == "A robot tried to move the box. A person checks where it is."


async def test_a_box_that_fell_off_the_mule_is_not_on_the_mule(tmp_path):
    ctx = in_work(tmp_path, "t16")
    lost = build.status(ctx.state.live_attempt().attempt_id, "failed", robot_id="mule-01", reason="OBJECT_LOST", at=ctx.clock.now())
    ctx.write("agent_event", "The box is gone.", message=lost)
    await ending.begin(ctx, "ended_by_lead", act())
    row = await finish(ctx)
    assert words(row, "box_state") == "The box was moved, and nobody saw where it is now. A person looks for it."
    assert words(row, "arena_handed_back").startswith("Press the red button of each robot that touches the box.")


# ---- the files

async def closing(tmp_path):
    ctx, _ = before_end(tmp_path)
    await ending.begin(ctx, "done")
    await ending.go_on(ctx)
    return ctx


async def test_the_list_of_the_files_is_waited_for(tmp_path):
    ctx = await closing(tmp_path)
    await closed(ctx)
    (tmp_path / "m12" / "contents.json").write_text('{"schema": "hive.mission_fol', "utf-8")
    later(ctx, 1)
    await ending.go_on(ctx)
    assert events(ctx) == ["ending"]
    write_contents(tmp_path)
    later(ctx, 1)
    fresh(ctx)
    await ending.go_on(ctx)
    assert events(ctx) == ["ending", "ended"]
    assert results(ctx.rows[-1])["files_copied"] == "done"


@pytest.mark.parametrize("name", [None, "bad/mission_folder--cut_recording", "bad/mission_folder--no_world_log"])
async def test_the_wait_for_a_complete_list_ends(tmp_path, name):
    ctx = await closing(tmp_path)
    if name:
        write_contents(tmp_path, name)
    await closed(ctx)
    later(ctx, rules.CLOSE_TIMEOUT_S - 1)
    await ending.go_on(ctx)
    assert events(ctx) == ["ending"]
    later(ctx, 1)
    await ending.go_on(ctx)
    row = ctx.rows[-1]
    assert [results(row)[p] for p in ("world_saved", "recording_closed", "files_copied", "log_saved")] == ["unknown"] * 3 + ["done"]


async def test_no_answer_from_shared_perception_does_not_stop_the_end(tmp_path):
    ctx = await closing(tmp_path)
    ctx.world.down = True
    await closed(ctx)
    row = ctx.rows[-1]
    assert (row["event"], results(row)["world_saved"], results(row)["agents_told"]) == ("ended", "unknown", "done")


async def test_a_file_that_could_not_be_saved_needs_a_person(tmp_path):
    ctx = await closing(tmp_path)
    ctx.world.answers["close_mission"] = lambda request: saved("save_failed", "The map file is damaged.")
    await closed(ctx)
    for point in ("world_saved", "recording_closed", "files_copied"):
        assert (results(ctx.rows[-1])[point], words(ctx.rows[-1], point)) == ("needs_person", "The map file is damaged.")


MISSING = "The last rows of the mission log may be missing on the disk. Check the disk."
STOPPED = {"latched": True, "cause": "red_button", "stop_state": "confirmed"}


async def test_rows_that_are_gone_from_the_file_are_told(tmp_path):
    ctx, _ = before_end(tmp_path)
    ctx.log.append = lambda row: None
    await ending.begin(ctx, "done")
    row = await finish(ctx)
    assert (results(row)["log_saved"], words(row, "log_saved")) == ("needs_person", MISSING)


def disk(monkeypatch, *refuses):
    """The disk refuses one row for each of these events and takes every other one."""
    real, left = log.MissionLog.append, list(refuses)

    def append(self, row):
        if row["event"] in left:
            left.remove(row["event"])
            raise OSError("No space left on device")
        real(self, row)

    monkeypatch.setattr(log.MissionLog, "append", append)
    return left


async def before_the_end(tmp_path):
    """An open mission that waits for the lead, with the state of one gateway."""
    rows, _ = script_rows("nothing-red")
    engine = await restarted(tmp_path, rows[:next(i for i, row in enumerate(rows) if row["event"] == "ending")])
    engine.put(ev.GatewayState("rover-01", build.gateway("rover-01")))
    await engine.drain()
    return engine


@pytest.mark.parametrize("refuses", [("ended",), ("ended",) * 4, ("stop_seen",), ("ending",), ("stop_seen", "ending", "ended")])
async def test_an_end_says_that_the_log_is_saved_when_the_disk_takes_rows_again(tmp_path, monkeypatch, refuses):
    engine = await before_the_end(tmp_path)
    left = disk(monkeypatch, *refuses)
    red_button = ev.GatewayState("rover-01", build.gateway("rover-01", **STOPPED))
    await pressed_end(engine, *[red_button] * ("stop_seen" in refuses))
    if engine.ctx.state.state != "ended":  # the press on End was refused with its row
        await pressed_end(engine)
    state = engine.ctx.state
    await engine.stop()
    assert (left, state.state, results(state.end)["log_saved"]) == ([], "ended", "done")
    assert [row["seq"] for row in on_disk(tmp_path)] == list(range(1, state.last_event + 1))


@pytest.mark.parametrize("seconds, result", [(3, "done"), (1000, "needs_person")])
async def test_an_end_waits_for_a_disk_that_is_away(tmp_path, monkeypatch, seconds, result):
    """The file can be neither read nor written for so many seconds after the press on End."""
    engine = await before_the_end(tmp_path)
    back = engine.ctx.clock.mono() + seconds

    def away(real):
        def call(*args):
            if engine.ctx.state.state == "ending" and engine.ctx.clock.mono() < back:
                raise sqlite3.OperationalError("disk I/O error")
            return real(*args)
        return call

    for name in ("append", "last_seq"):
        monkeypatch.setattr(log.MissionLog, name, away(getattr(log.MissionLog, name)))
    waited = await pressed_end(engine)
    state = engine.ctx.state
    await engine.stop()
    assert (state.state, results(state.end)["log_saved"]) == ("ended", result) and waited >= min(seconds, rules.DISK_WAIT_S)
    assert on_disk(tmp_path)[-1]["event"] == ("ended" if result == "done" else "ending")


async def test_a_refusal_long_before_the_end_is_forgotten(tmp_path, monkeypatch):
    engine = await before_the_end(tmp_path)
    disk(monkeypatch, "stop_seen")
    engine.put(ev.GatewayState("rover-01", build.gateway("rover-01", **STOPPED)))
    await engine.drain()
    for _ in range(5):
        await tick(engine)
    await pressed_end(engine)
    state = engine.ctx.state
    await engine.stop()
    assert results(state.end)["log_saved"] == "done" and on_disk(tmp_path)[-1]["event"] == "ended"


@pytest.mark.parametrize("refuses", [("ended",), ("ending", "ended"), ("stop_seen", "ended")])
async def test_an_end_that_the_disk_refuses_for_long_says_so(tmp_path, monkeypatch, refuses):
    """The mission does not hang on a full disk. When the disk takes rows again, it gets the end too."""
    engine = await before_the_end(tmp_path)
    left = disk(monkeypatch, *refuses, *["ended"] * 1000)
    red_button = ev.GatewayState("rover-01", build.gateway("rover-01", **STOPPED))
    waited = await pressed_end(engine, *[red_button] * ("stop_seen" in refuses))
    if engine.ctx.state.state != "ended":
        waited = await pressed_end(engine)
    assert rules.DISK_WAIT_S <= waited <= rules.DISK_WAIT_S + 3
    assert (engine.ctx.state.state, words(engine.ctx.state.end, "log_saved")) == ("ended", MISSING)
    assert on_disk(tmp_path)[-1]["event"] == "ending"
    left.clear()
    await tick(engine)
    rows = on_disk(tmp_path)
    await engine.stop()
    assert rows[-1]["event"] == "ended" and len(rows) == engine.ctx.state.last_event


async def test_the_job_is_started_once_and_its_notes_are_gone_after_the_end(tmp_path):
    ctx = await closing(tmp_path)
    job = ctx.jobs["close"]
    later(ctx, 1)
    await ending.go_on(ctx)
    assert ctx.jobs["close"] is job
    write_contents(tmp_path)
    fresh(ctx)
    await closed(ctx)
    assert [call[1] for call in ctx.world.calls if call[0] == "call"] == ["close_mission"]
    assert (ctx.mem.end_points, ctx.mem.closing) == ({}, False)
    await ending.on_closed(ctx, saved())
    assert events(ctx) == ["ending", "ended"]


def test_a_restart_in_the_middle_leaves_no_point_out():
    ctx = build.make_ctx()
    found = ending.points(ctx.state, ctx.fleet, ctx.mem)
    assert [p["point"] for p in found] == list(pages.values("executive:end_point"))
    assert next(p for p in found if p["point"] == "log_saved") == {"point": "log_saved", "result": "unknown", "words": "It was not checked."}
