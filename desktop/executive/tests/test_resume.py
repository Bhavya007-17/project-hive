"""Resume: what refuses it, and the looks that must follow it before anything is planned."""

import pytest

from hive_common import pages
from hive_exec import dispatch, flow, fold, resume, track
from hive_exec.errors import Refused
from hive_exec.testing import build
from hive_exec.types import RobotNow

ACT = {"act_id": "a1", "operator_name": "Sam"}
STILL = {"v_mps": 0, "w_radps": 0}
AT_THE_BOXES = ("t1", "t2", "t3", "t4", "t5", "t6", "t7")
SESSION = "m12.s1"


def suspended(*done: str, begun: str | None = None, cause: str = "lead_hold", **row):
    """The red box mission, stopped after these tasks while `begun` was running. Every robot is ready again."""
    ctx = build.make_ctx()
    ctx.state.plan = build.plan()
    ctx.state.tasks = fold.merged(ctx.state, ctx.state.plan)
    ctx.state.target = "box_17"
    ctx.mem.map_session = SESSION
    for task_id in done:
        ctx.state.tasks[task_id].state = "done"
    if begun:
        task = ctx.state.tasks[begun].task
        ids = {"attempt_id": f"m12.r3.{begun}.a1", "task_id": begun, "robot_id": task["robot_id"]}
        ctx.write("dispatch_intent", "Sent.", message=build.goal(attempt_id=ids["attempt_id"], robot_id=task["robot_id"]), **ids)
    ctx.write("suspended", "The mission is suspended.", cause=cause, **row)
    mono = ctx.clock.mono()
    for robot_id in ("mule-01", "rover-01", "drone-01"):
        ctx.fleet.robots[robot_id] = RobotNow(
            robot_id, record=build.record(robot_id), package=build.package(robot_id), heartbeat=build.heartbeat(robot_id),
            heartbeat_mono=mono, gateway=build.gateway(robot_id, measured=STILL), still_mono=mono - 10, runtime_epoch="rt-90ab",
            stream_open=True)
    ctx.fleet.app_streams, ctx.fleet.app_gone_mono = 1, None
    ctx.rows.clear()
    return ctx


def blocked(ctx) -> tuple[str, str] | None:
    return resume.blocked_by(ctx.state, ctx.fleet, ctx.clock.mono(), ctx.margins)


# ---- before Resume

async def test_resume_writes_who_pressed_it():
    ctx = suspended(*AT_THE_BOXES)
    ctx.mem.tried["AskPlanner"] = ctx.clock.mono()
    await resume.on_resume(ctx, ACT)
    assert [(row["event"], row["words"], row["operator_name"]) for row in ctx.rows] == [("resume_requested", "Sam pressed Resume.", "Sam")]
    assert ctx.state.state == "fresh_look"
    assert ctx.mem.tried == {}
    assert ctx.mem.planner_test_due  # the mission goes on, so the planner gets its test steps again


@pytest.mark.parametrize("state", [None, "executing", "fresh_look", "ending", "ended"])
async def test_only_a_suspended_mission_can_be_resumed(state):
    ctx = suspended(*AT_THE_BOXES)
    ctx.state.state = state
    with pytest.raises(Refused) as refused:
        await resume.on_resume(ctx, ACT)
    assert refused.value.refusal == "wrong_state"
    assert ctx.rows == []


def not_connected(robot):
    robot.stream_open = False


def latched(robot):
    robot.gateway |= {"latched": True, "cause": "stop_all"}


def by_hand(robot):
    robot.gateway["mode"] = "manual"


def weak_link(robot):
    robot.gateway["link"] = {"state": "amber", "age_s": 0.5}


def without_feed(robot):
    robot.gateway = None


def without_heartbeat(robot):
    robot.heartbeat = None


def silent(robot):
    robot.heartbeat_mono -= 3


def rolling(robot):
    robot.gateway["measured"], robot.still_mono = {"v_mps": 0.2, "w_radps": 0}, None


def just_stopped(robot):
    robot.still_mono += 9.5


def not_held(robot):
    robot.heartbeat["holding_still"] = False


def paused(robot):
    robot.record["state"] = "paused"


@pytest.mark.parametrize("change", [
    not_connected, latched, by_hand, weak_link, without_feed, without_heartbeat, silent, rolling, just_stopped, not_held, paused])
async def test_every_robot_with_work_left_must_be_ready_and_still(change):
    ctx = suspended(*AT_THE_BOXES)
    assert blocked(ctx) is None
    change(ctx.fleet.robots["mule-01"])
    refusal, words = blocked(ctx)
    assert refusal == "robot_not_ready"
    assert "mule-01" in words
    with pytest.raises(Refused) as refused:
        await resume.on_resume(ctx, ACT)
    assert refused.value.refusal == "robot_not_ready"
    assert ctx.rows == []


def test_a_robot_without_work_left_may_be_off():
    ctx = suspended(*AT_THE_BOXES, "t8", "t9")
    not_connected(ctx.fleet.robots["rover-01"])
    assert blocked(ctx) is None


def test_a_failure_that_a_later_plan_settled_keeps_no_robot_waiting():
    ctx = suspended(*AT_THE_BOXES, "t8")
    rec = ctx.state.tasks["t9"]
    rec.state, rec.recovered = "failed", True
    not_connected(ctx.fleet.robots["rover-01"])
    assert blocked(ctx) is None
    rec.recovered = False
    assert blocked(ctx)[0] == "robot_not_ready"


def test_a_robot_that_a_person_will_bring_back_may_be_off():
    ctx = suspended("t1", "t2", "t3", "t4", "t5")
    latched(ctx.fleet.robots["drone-01"])
    not_connected(ctx.fleet.robots["mule-01"])
    assert blocked(ctx) is None
    ctx.state.tasks["t6"].state = "done"
    assert blocked(ctx)[0] == "robot_not_ready"


def test_a_flying_drone_must_land_first_unless_the_pilot_has_it():
    ctx = suspended(*AT_THE_BOXES, "t8", "t9", "t10", "t11")
    drone = ctx.fleet.robots["drone-01"]
    drone.gateway["drone"]["landed_state"] = "in_air"
    assert blocked(ctx)[0] == "drone_in_air"
    drone.gateway["mode"] = "pilot"
    assert blocked(ctx) is None


def test_the_model_that_was_silent_must_answer_again():
    ctx = suspended(*AT_THE_BOXES, cause="model_outage", robot_id="rover-01")
    ctx.fleet.robots["rover-01"].heartbeat["model_state"] = "slow"
    assert blocked(ctx) == ("robot_not_ready", "The model of rover-01 does not answer yet.")
    ctx.fleet.robots["rover-01"].heartbeat["model_state"] = "ok"
    assert blocked(ctx) is None


async def test_another_map_ends_the_mission_as_map_lost():
    pytest.importorskip("hive_exec.ending")
    ctx = suspended(*AT_THE_BOXES)
    ctx.mem.map_session = "m12.s0"
    await resume.on_resume(ctx, ACT)
    assert [(row["event"], row.get("end_reason")) for row in ctx.rows] == [("ending", "map_lost")]
    assert (ctx.state.state, ctx.state.ending_reason) == ("ending", "map_lost")


async def test_an_answer_that_the_session_guard_refuses_ends_the_mission_too():
    pytest.importorskip("hive_exec.ending")
    ctx = suspended(*AT_THE_BOXES)
    ctx.mem.map_session = "m12.s0"
    ctx.world = dispatch.SessionGuard(ctx.world, lambda: ctx)  # the world port as the engine wires it
    await resume.on_resume(ctx, ACT)
    assert (ctx.state.state, ctx.state.ending_reason) == ("ending", "map_lost")


async def test_without_shared_perception_there_is_no_resume():
    ctx = suspended(*AT_THE_BOXES)
    ctx.world.down = True
    with pytest.raises(Refused) as refused:
        await resume.on_resume(ctx, ACT)
    assert refused.value.refusal == "robot_not_ready"  # the route may refuse only with a refusal of its own list
    assert ctx.state.state == "suspended"


# ---- which pictures

WRIST = ("rover-01", "wrist_camera")


@pytest.mark.parametrize("done, begun, looks", [
    ((), None, []),  # the box is still on the floor
    ((), "t8", [("wrist_box", *WRIST)]),  # the grip was cut off
    (("t8",), None, [("relations", *WRIST), ("deck_view", *WRIST)]),  # the rover holds it, and the deck is next
    (("t8",), "t9", [("relations", *WRIST), ("deck_view", *WRIST)]),
    (("t8", "t9"), "t10", []),  # it is on the deck: a question to the store, no picture
])
def test_the_looks_follow_the_place_of_the_box(done, begun, looks):
    assert resume.looks_needed(suspended(*AT_THE_BOXES, *done, begun=begun).state) == looks


# ---- the looks after Resume

async def resumed(ctx, gripper: dict | None = None):
    """Resume at 0 s, and now it is 1.5 s later. The rover's jaws were read after Resume."""
    await resume.on_resume(ctx, ACT)
    ctx.rows.clear()
    ctx.world.calls.clear()
    ctx.clock.set(1.5)
    ctx.fleet.robots["rover-01"].gateway["gripper"] = {"gap_m": 0.127, "stalled": True, "seen_at": ctx.clock.now()} | (gripper or {})
    ctx.world.answers["query"] = lambda request: answer(ctx, request)
    ctx.world.answers["run_filter"] = lambda request: {"observations": seen(ctx, request)}
    return ctx


def answer(ctx, request: dict) -> dict:
    if request["question"] == "get_robot_pose":
        number = {"mule-01": 1, "rover-01": 2, "drone-01": 3}[request["name"]]
        return {"robots": [ctx.world.default("query") | {"robot_id": request["name"], "captured_at": ctx.clock.now() - 0.3,
                                                          "observation_id": f"o10{number}"}]}
    if request["question"] == "get_relations":
        return {"objects": [{"name": "box_17", "beliefs": [
            {"subject": "box_17", "relation": "on", "value": "mule-01/deck", "captured_at": ctx.clock.now() - 0.2,
             "confidence": 0.95, "observation_ids": ["o90", "o80"]}]}]}
    return {}


def seen(ctx, request: dict) -> list[dict]:
    number = {"relations": 201, "deck_view": 202, "wrist_box": 203}[request["filter_id"]]
    return [{"observation_id": f"o{number}", "captured_at": ctx.clock.now() - 0.2}]


def filters(ctx) -> list[dict]:
    return [call[2] for call in ctx.world.calls if call[1] == "run_filter"]


async def test_the_row_names_every_look_that_was_used():
    ctx = await resumed(suspended(*AT_THE_BOXES, "t8", begun="t9"))
    await resume.fresh_looks(ctx)
    assert [(row["event"], row["words"]) for row in ctx.rows] == [("fresh_look", "The looks after Resume are in.")]
    assert ctx.rows[0]["observation_ids"] == ["o101", "o102", "o103", "o201", "o202"]
    assert [(f["filter_id"], f["robot_id"], f["stream"], f["max_age_s"]) for f in filters(ctx)] == [
        ("relations", "rover-01", "wrist_camera", 1), ("deck_view", "rover-01", "wrist_camera", 1)]
    assert ctx.state.looked and ctx.mem.replies["not_seen"] == []


async def test_no_look_in_the_first_second_after_resume():
    ctx = await resumed(suspended(*AT_THE_BOXES))
    ctx.state.resumed_at = ctx.clock.now() - 0.9
    await resume.fresh_looks(ctx)
    assert ctx.rows == [] and ctx.world.calls == []
    assert flow.name_of(flow.FreshLooks()) in ctx.mem.tried


@pytest.mark.parametrize("gripper, looked", [
    ({"gap_m": 0.14, "stalled": False}, False),  # open and empty
    ({"gap_m": 0.0, "stalled": False}, False),  # closed on nothing
    ({"gap_m": 0.126, "stalled": True}, True),
    ({"gap_m": 0.05, "stalled": True}, True),  # they stalled on something that is not as wide as the box
    ({"gap_m": 0.127, "stalled": False}, True),
])
async def test_open_empty_jaws_need_no_picture(gripper, looked):
    ctx = await resumed(suspended(*AT_THE_BOXES, begun="t8"), gripper)
    await resume.fresh_looks(ctx)
    assert [f["filter_id"] for f in filters(ctx)] == (["wrist_box"] if looked else [])
    assert ctx.rows[0]["event"] == "fresh_look"
    assert ctx.mem.replies["not_seen"] == []


@pytest.mark.parametrize("gripper, place", [
    ({"gap_m": 0.126, "stalled": True}, ("gripper", "rover-01")),
    ({"gap_m": 0.14, "stalled": False}, ("floor", None)),
    ({"gap_m": 0.0, "stalled": False}, ("floor", None)),
    ({"gap_m": 0.127, "stalled": False}, ("unknown", None)),  # as wide as the box, but nothing holds the jaws open
    ({"gap_m": 0.05, "stalled": True}, ("unknown", None)),
    ({"gap_m": 0.126, "stalled": True, "seen_at": 0.0}, ("unknown", None)),  # read before Resume
])
async def test_after_a_grip_that_was_stopped_the_jaws_say_where_the_box_is(gripper, place):
    ctx = await resumed(suspended(*AT_THE_BOXES, begun="t8"), gripper)
    assert resume.box_by_the_jaws(ctx) == place


async def test_without_a_grip_that_was_stopped_a_missing_reading_raises_no_doubt():
    ctx = await resumed(suspended(*AT_THE_BOXES), {"seen_at": 0.0})
    assert resume.box_by_the_jaws(ctx) == ("floor", None)


async def test_jaws_that_were_read_before_the_box_was_lost_say_nothing(monkeypatch):
    ctx = await resumed(suspended(*AT_THE_BOXES))
    assert resume.box_by_the_jaws(ctx) == ("gripper", "rover-01")
    monkeypatch.setattr(resume, "lost_at", lambda state, name: ctx.clock.now() + 1)
    assert resume.box_by_the_jaws(ctx) == ("floor", None)


async def test_a_box_on_the_deck_is_looked_up_in_the_store():
    ctx = await resumed(suspended(*AT_THE_BOXES, "t8", "t9", begun="t10"))
    await resume.fresh_looks(ctx)
    asked = next(call[2] for call in ctx.world.calls if call[2].get("question") == "get_relations")
    assert (asked["name"], asked["relation"], asked["other"], asked["max_age_s"], asked["min_confidence"]) == (
        "box_17", "on", "mule-01/deck", 300, 0.9)
    assert "o90" in ctx.rows[0]["observation_ids"] and "o80" not in ctx.rows[0]["observation_ids"]


async def test_a_look_from_before_resume_is_not_named():
    ctx = await resumed(suspended(*AT_THE_BOXES, "t8", "t9", begun="t10"))
    old = {"subject": "box_17", "relation": "on", "value": "mule-01/deck", "captured_at": ctx.state.resumed_at - 1,
           "confidence": 0.95, "observation_ids": ["o90"]}
    ctx.world.answers["query"] = lambda request: (
        {"objects": [{"name": "box_17", "beliefs": [old]}]} if request["question"] == "get_relations" else answer(ctx, request))
    await resume.fresh_looks(ctx)
    assert "o90" not in ctx.rows[0]["observation_ids"]
    assert ctx.mem.replies["not_seen"] == ["Nobody has seen box_17 on mule-01/deck since Resume."]


async def test_a_box_that_nobody_sees_on_the_deck_is_said():
    ctx = await resumed(suspended(*AT_THE_BOXES, "t8", "t9", begun="t10"))
    ctx.world.answers["query"] = lambda request: {} if request["question"] == "get_relations" else answer(ctx, request)
    await resume.fresh_looks(ctx)
    assert ctx.mem.replies["not_seen"] == ["Nobody has seen box_17 on mule-01/deck since Resume."]


async def test_jaws_that_were_not_read_since_resume_are_waited_for_and_then_the_picture_decides():
    ctx = await resumed(suspended(*AT_THE_BOXES, begun="t8"), {"gap_m": 0.14, "stalled": False})
    ctx.fleet.robots["rover-01"].gateway["gripper"]["seen_at"] = ctx.state.resumed_at - 1
    await resume.fresh_looks(ctx)
    assert ctx.rows == []
    ctx.clock.set(10)
    await resume.fresh_looks(ctx)
    assert ctx.mem.replies["not_seen"] == ["The gripper of rover-01 has sent no reading."]
    assert [f["filter_id"] for f in filters(ctx)] == ["wrist_box"]


async def test_what_was_not_seen_is_said_and_stops_nothing():
    ctx = await resumed(suspended(*AT_THE_BOXES, "t8", begun="t9"))
    ctx.world.answers["run_filter"] = lambda request: {"observations": []}
    await resume.fresh_looks(ctx)
    missing = ["The wrist camera of rover-01 did not show what its jaws hold.", "The wrist camera of rover-01 did not show the deck."]
    assert ctx.mem.replies["not_seen"] == missing
    assert ctx.rows[0]["words"] == " ".join(["The looks after Resume are in.", *missing])


async def test_a_picture_from_before_resume_does_not_count():
    ctx = await resumed(suspended(*AT_THE_BOXES, "t8", begun="t9"))
    ctx.world.answers["run_filter"] = lambda request: {"observations": [{"observation_id": "o7", "captured_at": ctx.state.resumed_at - 0.1}]}
    await resume.fresh_looks(ctx)
    assert "o7" not in ctx.rows[0]["observation_ids"]
    assert len(ctx.mem.replies["not_seen"]) == 2


async def test_a_place_from_before_resume_is_waited_for_but_not_forever():
    ctx = await resumed(suspended(*AT_THE_BOXES))
    ctx.world.answers["query"] = lambda request: {
        "robots": [{"robot_id": request["name"], "captured_at": ctx.state.resumed_at - 1, "observation_id": "o5"}]}
    await resume.fresh_looks(ctx)
    ctx.clock.set(9.9)
    await resume.fresh_looks(ctx)
    assert ctx.rows == []
    ctx.clock.set(10)
    await resume.fresh_looks(ctx)
    assert ctx.rows[0]["observation_ids"] == []
    assert "The place of mule-01 is not known since Resume." in ctx.rows[0]["words"]


async def test_what_the_running_filters_saw_since_resume_is_named_too():
    ctx = await resumed(suspended(*AT_THE_BOXES))
    box = build.example("perception", "observation--red_from_drone")
    now = ctx.clock.now()
    for number, subject, at in ((301, "box_17", now - 2), (302, "box_17", now - 0.4), (303, "box_17", now - 0.3), (304, "box_19", now)):
        ctx.mem.observations[f"o{number}"] = box | {"observation_id": f"o{number}", "subject": subject, "captured_at": at}
    ctx.mem.observations["o300"] = box | {"observation_id": "o300", "subject": "box_17", "kind": "pose", "captured_at": now - 2}
    await resume.fresh_looks(ctx)
    assert ctx.rows[0]["observation_ids"] == ["o101", "o102", "o103", "o303"]
    pages.check(ctx.rows[0])


# ---- every latch leads to a stop with words

@pytest.mark.parametrize("latch", pages.values("gateway:latch_cause"))
async def test_every_latch_of_a_gateway_suspends_with_words_and_gets_a_row_when_it_comes_second(latch):
    listed = [c for c in pages.values("executive:suspend_cause") if latch in pages.entry("executive:suspend_cause", c)["latch_causes"]]
    assert len(listed) == 1  # one meaning for each latch
    ctx = suspended(*AT_THE_BOXES)
    ctx.state.state, ctx.state.agents_suspended = "executing", False
    ctx.mem.executive_epoch = ctx.ids.epoch()
    for robot_id in ("mule-01", "rover-01"):  # the first one suspends the mission, the second one is latched too
        await track.on_gateway(ctx, robot_id, pages.check(build.gateway(robot_id, latched=True, cause=latch)))
    assert ctx.state.state == "suspended"
    rows = [pages.check(row, "hive.log_event/v1") for row in ctx.rows if row["event"] in ("suspended", "stop_seen")]
    assert [(row["event"], row["cause"]) for row in rows] == [("suspended", listed[0]), ("stop_seen", listed[0])]
    assert rows[1]["robot_id"] == "rover-01"
    for row in rows:
        assert row["words"].endswith(".") and "_" not in row["words"] and "{" not in row["words"]
