"""What the feeds say, and which of it suspends the mission."""

import json
import logging

import pytest

from hive_common import pages
from hive_exec import fold, leases, resume, rules, track
from hive_exec.testing import build
from hive_exec.types import RobotNow

RUN = "rt-90ab"
STILL = {"v_mps": 0, "w_radps": 0}
ROBOTS = ("mule-01", "rover-01", "drone-01")
FETCHED = ("t1", "t2", "t3", "t4", "t5", "t6", "t7", "t8", "t9")  # the box is on the deck
AT_THE_BOXES = FETCHED[:7]


def able(robot_id: str) -> dict:
    """The package of a robot whose skills are all tested."""
    package = build.package(robot_id)
    for skill in package["skills"]:
        skill["state"] = "tested"
    return package


def mission(*done: str):
    """The red box mission with these tasks done. Every robot is connected and rests, and the app is open."""
    ctx = build.make_ctx()
    ctx.mem.executive_epoch = "exec-1"
    ctx.state.plan = build.plan()
    ctx.state.tasks = fold.merged(ctx.state, ctx.state.plan)
    ctx.state.target = "box_17"
    for task_id in done:
        ctx.state.tasks[task_id].state = "done"
    mono = ctx.clock.mono()
    for robot_id in ROBOTS:
        ctx.fleet.robots[robot_id] = RobotNow(
            robot_id, record=build.record(robot_id), package=able(robot_id), heartbeat=build.heartbeat(robot_id),
            heartbeat_mono=mono, gateway=build.gateway(robot_id, measured=STILL), still_mono=mono - 10, runtime_epoch=RUN, stream_open=True)
    ctx.fleet.app_streams, ctx.fleet.app_gone_mono = 1, None
    return ctx


async def start(ctx, task_id: str) -> str:
    """The goal of a task is sent, its agent works on it and has its rights. The calls so far are forgotten."""
    task = ctx.state.tasks[task_id].task
    attempt_id = f"m12.r3.{task_id}.a1"
    goal = build.goal(attempt_id=attempt_id, robot_id=task["robot_id"], kind=task["kind"], success=task["success"], pre=[], hold=[])
    ids = {"attempt_id": attempt_id, "task_id": task_id, "robot_id": task["robot_id"]}
    ctx.write("dispatch_intent", "Sent.", message=goal, **ids)
    ctx.write("agent_event", "Taken.", message=build.status(attempt_id, "working", robot_id=task["robot_id"], at=ctx.clock.now()), **ids)
    await leases.give(ctx, attempt_id)
    ctx.agents.calls.clear()
    ctx.rows.clear()
    return attempt_id


async def feed(ctx, robot_id: str, **over) -> None:
    await track.on_gateway(ctx, robot_id, pages.check(build.gateway(robot_id, **{"measured": STILL} | over)))


async def beat(ctx, robot_id: str, **over) -> None:
    await track.on_beat(ctx, robot_id, pages.check(build.heartbeat(robot_id, at=ctx.clock.now(), **over)))


def hello(robot_id: str, **over) -> dict:
    planned = {p["robot_id"]: p["package_hash"] for p in build.plan()["versions"]["packages"]}
    page = build.example("executive", "hello--reconnected") | {"robot_id": robot_id, "runtime_epoch": RUN, "live": []}
    return pages.check(page | {"package_hash": planned[robot_id]} | over)


def events(ctx) -> list[str]:
    return [row["event"] for row in ctx.rows]


def calls(ctx, name: str) -> list[tuple]:
    return [call for call in ctx.agents.calls if call[0] == name]


def suspension(ctx) -> tuple:
    row = next(row for row in ctx.rows if row["event"] == "suspended")
    return row["cause"], row.get("robot_id")


# ---- the causes

LOST = {"link": {"state": "lost", "age_s": 1.2}}


@pytest.mark.parametrize("over, cause", [
    ({"latched": True, "cause": "stop_all"}, "stop_all"),
    ({"latched": True, "cause": "robot_stop"}, "robot_stop"),
    ({"latched": True, "cause": "physical_stop"}, "physical_stop"),
    ({"latched": True, "cause": "robot_fault"}, "safety_stop"),
    ({"latched": True, "cause": "drone_down"}, "safety_stop"),
    ({"latched": True, "cause": "link_lost"}, "link_lost"),
    ({"latched": True, "cause": "app_gone"}, "app_gone"),
    ({"latched": True, "cause": "gateway_start"}, "gateway_down"),
    (LOST, "link_lost"),
    (LOST | {"latched": True, "cause": "link_lost"}, "link_lost"),
    ({"mode": "pilot"}, "manual"),
    ({"mode": "manual", "mode_by": "Sam"}, "manual"),
    ({"mode": "test"}, None),
    ({}, None),
])
async def test_the_cause_of_a_feed(over, cause):
    quiet, news = build.gateway("mule-01"), build.gateway("mule-01", **over)
    assert track.cause_of(news, quiet) == track.cause_of(news, None) == cause
    assert track.cause_of(news, news) is None

    ctx = mission(*FETCHED)
    await start(ctx, "t10")
    await feed(ctx, "mule-01", **over)
    if cause is None:
        assert ctx.rows == []
    else:
        assert suspension(ctx) == (cause, None if cause == "stop_all" else "mule-01")
        assert events(ctx).count("suspended") == 1 and "stop_seen" not in events(ctx)


@pytest.mark.parametrize("over", [{"latched": True, "cause": "link_lost"} | LOST, LOST, {"mode": "manual", "mode_by": "Sam"}])
async def test_a_robot_that_a_person_step_covers_does_not_suspend(over):
    ctx = mission("t1", "t2", "t3", "t4", "t5")
    ctx.state.tasks["t6"].state = "running"  # a person changes the drone battery
    await feed(ctx, "drone-01", **over)
    assert ctx.state.state == "executing"
    assert [(row["event"], row["words"]) for row in ctx.rows] == ([("stop_seen", "drone-01 is stopped.")] if over.get("latched") else [])
    ctx.clock.set(30)
    ctx.fleet.robots["mule-01"].heartbeat_mono = ctx.fleet.robots["rover-01"].heartbeat_mono = ctx.clock.mono()
    await track.on_stream(ctx, "drone-01", False)
    await track.on_gateway_stream(ctx, "drone-01", False)
    ctx.clock.set(32)
    await track.on_tick(ctx)
    assert "suspended" not in events(ctx)


async def test_a_battery_change_after_the_flight_does_not_cover_the_flight():
    ctx = mission("t1", "t2")
    await start(ctx, "t3")
    await feed(ctx, "drone-01", latched=True, cause="physical_stop")
    assert suspension(ctx) == ("physical_stop", "drone-01")


async def test_a_robot_outside_the_plan_does_not_suspend():
    ctx = mission(*FETCHED)
    await feed(ctx, "mule-02", latched=True, cause="robot_stop")
    assert events(ctx) == ["stop_seen"]


async def test_stop_all_counts_also_from_a_robot_outside_the_plan():
    ctx = mission(*FETCHED)
    await feed(ctx, "mule-02", latched=True, cause="stop_all")
    assert suspension(ctx) == ("stop_all", None)


async def test_the_latch_of_the_robot_that_suspended_the_mission_gets_no_second_row():
    ctx = mission(*FETCHED)
    await start(ctx, "t10")
    await feed(ctx, "mule-01", **LOST)
    await feed(ctx, "mule-01", latched=True, cause="link_lost", **LOST)
    assert suspension(ctx) == ("link_lost", "mule-01")
    assert events(ctx).count("suspended") == 1 and "stop_seen" not in events(ctx)


async def test_a_drone_that_comes_down_during_a_suspension_stops_the_others_once():
    ctx = mission("t1", "t2")
    ctx.write("suspended", "Sam holds the mission.", cause="lead_hold")
    await feed(ctx, "drone-01", latched=True, cause="drone_down")
    assert sorted((call[1], call[2]["cause"]) for call in ctx.gateways.calls) == [("mule-01", "drone_down"), ("rover-01", "drone_down")]
    await feed(ctx, "mule-01", latched=True, cause="drone_down")  # the stop that the Executive sent itself
    assert len(ctx.gateways.calls) == 2


async def test_nothing_is_written_without_an_open_mission():
    ctx = mission()
    ctx.state.state = None
    await feed(ctx, "mule-01", latched=True, cause="stop_all")
    await feed(ctx, "mule-01")
    assert ctx.rows == []


# ---- STOP ALL

async def test_stop_all_with_three_feeds():
    ctx = mission(*FETCHED)
    await start(ctx, "t10")
    for robot_id in ROBOTS:
        await feed(ctx, robot_id, latched=True, cause="stop_all")
    assert events(ctx)[:3] == ["suspended", "stop_seen", "stop_seen"]
    assert [row["words"] for row in ctx.rows[1:3]] == ["rover-01 is stopped too.", "drone-01 is stopped too."]
    assert "robot_id" not in ctx.rows[0]
    assert sorted(events(ctx)[3:]) == ["cancel_intent", "revoke"]
    assert len(calls(ctx, "put_session")) == 3
    assert [call[0] for call in ctx.agents.calls[-2:]] == ["revoke", "cancel"]


async def test_stop_all_tells_the_agents_also_when_one_latch_never_comes():
    ctx = mission(*FETCHED)
    await start(ctx, "t10")
    await feed(ctx, "mule-01", latched=True, cause="stop_all")
    assert ctx.agents.calls == []
    ctx.clock.set(1)
    await track.on_tick(ctx)
    assert len(calls(ctx, "cancel")) == 1


async def test_the_same_latch_is_written_once_and_a_new_one_again():
    ctx = mission(*FETCHED)
    ctx.write("suspended", "Stop.", cause="lead_hold")
    for _ in range(3):
        await feed(ctx, "rover-01", latched=True, cause="robot_stop")
    await feed(ctx, "rover-01", rearmed_by="Sam")
    await feed(ctx, "rover-01", latched=True, cause="physical_stop")
    assert events(ctx)[1:] == ["stop_seen", "rearm_seen", "stop_seen"]
    assert ctx.rows[2]["words"] == "Sam re-armed rover-01." and ctx.rows[2]["operator_name"] == "Sam"
    assert ctx.rows[1]["cause"] == "robot_stop"


async def test_a_hand_back_is_written():
    ctx = mission("t1", "t2")
    await start(ctx, "t3")
    await feed(ctx, "drone-01", mode="pilot")
    await feed(ctx, "drone-01", mode_by="Sam")
    assert ctx.rows[-1]["event"] == "handed_back"
    assert ctx.rows[-1]["words"] == "Sam handed drone-01 back."


async def test_still_counts_from_the_first_slow_feed():
    ctx = mission()
    robot = ctx.fleet.robots["mule-01"]
    await feed(ctx, "mule-01", measured={"v_mps": 0.2, "w_radps": 0})
    assert robot.still_mono is None
    ctx.clock.set(1)
    await feed(ctx, "mule-01")
    ctx.clock.set(2)
    await feed(ctx, "mule-01")
    assert robot.still_mono == ctx.clock.mono() - 1


# ---- streams and time limits

async def alive(ctx, t: float, *silent: str) -> None:
    """Moves the clock; every robot but the silent ones has sent a heartbeat."""
    ctx.clock.set(t)
    for robot_id in ROBOTS:
        if robot_id not in silent:
            await beat(ctx, robot_id, grants_held=["motion-1"] if robot_id == "mule-01" else [])


async def test_a_short_gap_in_the_stream_does_nothing_and_a_long_one_suspends():
    ctx = mission(*FETCHED)
    attempt = await start(ctx, "t10")
    await track.on_stream(ctx, "mule-01", False)
    await alive(ctx, 0.6, "mule-01")
    await track.on_tick(ctx)
    await track.on_stream(ctx, "mule-01", True)
    await alive(ctx, 2)
    await track.on_tick(ctx)
    assert ctx.rows == []

    await track.on_stream(ctx, "mule-01", False)
    await alive(ctx, 2.5, "mule-01")
    await track.on_stream(ctx, "mule-01", False)  # a failed try does not start the time again
    await alive(ctx, 3, "mule-01")
    await track.on_tick(ctx)
    assert suspension(ctx) == ("agent_down", "mule-01")
    assert ctx.state.attempts[attempt].state == "unknown"
    assert {call[1] for call in calls(ctx, "put_session")} == {"rover-01", "drone-01"}


async def test_a_weak_link_gives_the_gateway_time_to_decide():
    ctx = mission(*FETCHED)
    await start(ctx, "t10")
    await feed(ctx, "mule-01", link={"state": "amber", "age_s": 0.4})
    await track.on_stream(ctx, "mule-01", False)
    await alive(ctx, 1.5, "mule-01")
    await track.on_tick(ctx)
    assert ctx.rows == []
    await feed(ctx, "mule-01", **LOST)
    assert suspension(ctx) == ("link_lost", "mule-01")


async def test_a_silent_agent_suspends():
    ctx = mission(*FETCHED)
    await start(ctx, "t10")
    await alive(ctx, 2.9, "mule-01")
    await track.on_tick(ctx)
    assert ctx.rows == []
    await alive(ctx, 3, "mule-01")
    await track.on_tick(ctx)
    assert suspension(ctx) == ("agent_silent", "mule-01")


async def test_a_closed_feed_suspends_and_its_last_state_no_longer_counts():
    ctx = mission(*FETCHED)
    await start(ctx, "t10")
    await track.on_gateway_stream(ctx, "mule-01", False)
    await alive(ctx, 0.6)
    await track.on_tick(ctx)
    assert ctx.rows == []
    await alive(ctx, 1)
    await track.on_tick(ctx)
    assert suspension(ctx) == ("gateway_down", "mule-01")
    assert ctx.fleet.robots["mule-01"].gateway is None


async def test_no_app_for_ten_seconds_suspends_and_stops_every_robot():
    ctx = mission(*FETCHED)
    await start(ctx, "t10")
    await track.on_app_streams(ctx, 0)
    await alive(ctx, 9.9)
    await track.on_tick(ctx)
    assert ctx.rows == []
    await alive(ctx, 10)
    await track.on_tick(ctx)
    assert suspension(ctx) == ("app_gone", None)
    assert sorted((call[1], call[2]["cause"]) for call in ctx.gateways.calls) == [(robot_id, "app_gone") for robot_id in sorted(ROBOTS)]


@pytest.mark.parametrize("state", ["awaiting_approval", "fresh_look"])
async def test_no_app_suspends_only_a_mission_that_runs(state):
    ctx = mission(*FETCHED)
    ctx.state.state = state
    await track.on_app_streams(ctx, 0)
    await alive(ctx, 10)
    await track.on_tick(ctx)
    assert ctx.rows == [] and ctx.gateways.calls == []


async def test_the_silence_of_an_agent_counts_from_the_moment_its_stream_opens():
    ctx = mission(*FETCHED)
    await start(ctx, "t10")
    mule = ctx.fleet.robots["mule-01"]
    mule.heartbeat, mule.heartbeat_mono, mule.stream_open = None, 0.0, False  # it has never been heard
    await alive(ctx, 2, "mule-01")
    await track.on_stream(ctx, "mule-01", True)
    await track.on_tick(ctx)
    assert ctx.rows == []
    await alive(ctx, 5, "mule-01")
    await track.on_tick(ctx)
    assert suspension(ctx) == ("agent_silent", "mule-01")


async def test_a_right_of_the_composer_that_ran_out_is_dropped_at_the_tick():
    ctx = mission(*FETCHED)
    ctx.mem.composer_grant = {"grant_id": "motion-7", "robot_id": "mule-01", "expires_mono_s": ctx.clock.mono() + 3}
    await alive(ctx, 2.9)
    await track.on_tick(ctx)
    assert ctx.mem.composer_grant
    await alive(ctx, 3)
    await track.on_tick(ctx)
    assert ctx.mem.composer_grant is None


async def test_an_app_that_comes_back_in_time_stops_nothing():
    ctx = mission(*FETCHED)
    await track.on_app_streams(ctx, 0)
    await alive(ctx, 9)
    await track.on_app_streams(ctx, 1)
    await alive(ctx, 15)
    await track.on_tick(ctx)
    assert ctx.rows == []


async def test_a_slow_attempt_is_only_logged(caplog):
    ctx = mission(*FETCHED)
    await start(ctx, "t10")
    await alive(ctx, 200)
    with caplog.at_level(logging.INFO):
        await track.on_tick(ctx)
        await track.on_tick(ctx)
    assert [r.message for r in caplog.records].count("m12.r3.t10.a1 takes longer than 180 s.") == 1
    assert ctx.rows == []


async def test_a_claim_is_written_again_at_half_its_life_while_its_attempt_runs():
    ctx = mission(*FETCHED)
    attempt = await start(ctx, "t10")
    ctx.mem.claims["t10"] = {"kind": "path", "valid_until_mono_s": ctx.clock.mono() + rules.PATH_VALID_S}
    sent = []

    async def call(service, request):
        sent.append((service, request["plans"]))
        return ctx.world.default(service)

    ctx.world.call = call
    await alive(ctx, 80)
    await track.on_tick(ctx)
    assert sent == []
    await alive(ctx, 91)
    await track.on_tick(ctx)
    assert sent[0][1][0]["valid_until_mono_s"] == ctx.mem.claims["t10"]["valid_until_mono_s"] == ctx.clock.mono() + rules.PATH_VALID_S

    ctx.state.attempts[attempt].state = "completed"
    await alive(ctx, 200)
    await track.on_tick(ctx)
    assert len(sent) == 1


# ---- hello

async def test_a_new_run_makes_the_attempt_unknown():
    ctx = mission(*FETCHED)
    attempt = await start(ctx, "t10")
    await track.on_hello(ctx, "mule-01", hello("mule-01", runtime_epoch="rt-0002"))
    assert suspension(ctx) == ("agent_down", "mule-01")
    assert ctx.state.attempts[attempt].state == "unknown"
    assert ctx.fleet.robots["mule-01"].heartbeat is None


async def test_a_new_run_that_still_held_a_right_suspends_too():
    ctx = mission(*FETCHED)
    attempt = await start(ctx, "t10")
    await track.on_status(ctx, "mule-01", build.status(attempt, "completed", robot_id="mule-01", at=ctx.clock.now()))
    assert ctx.state.live_attempt("mule-01") is None and ctx.state.held("motion")
    await track.on_hello(ctx, "mule-01", hello("mule-01", runtime_epoch="rt-0002"))
    assert suspension(ctx) == ("agent_down", "mule-01")


async def test_the_first_hello_after_a_restart_of_the_executive_names_the_run_that_got_the_right():
    ctx = mission(*FETCHED)
    await start(ctx, "t10")
    ctx.mem.replies.clear()  # the notes of the Executive are gone
    ctx.fleet.robots["mule-01"].runtime_epoch = None
    ctx.clock.set(5)
    await track.on_hello(ctx, "mule-01", hello("mule-01", started_at=ctx.clock.now() - 60))
    await beat(ctx, "mule-01")
    assert events(ctx) == ["released"]


async def test_the_same_run_again_does_nothing():
    ctx = mission(*FETCHED)
    await start(ctx, "t10")
    await track.on_hello(ctx, "mule-01", hello("mule-01", grants_held=["motion-1"]))
    assert ctx.rows == []


async def test_a_hello_during_a_suspension_gets_the_session_the_revoke_and_the_cancel():
    ctx = mission(*FETCHED)
    await start(ctx, "t10")
    await track.on_stream(ctx, "mule-01", False)
    await alive(ctx, 1, "mule-01")
    await track.on_tick(ctx)
    ctx.agents.calls.clear()
    await track.on_hello(ctx, "mule-01", hello("mule-01", grants_held=["motion-1"]))
    assert [call[:2] for call in ctx.agents.calls] == [("put_session", "mule-01"), ("revoke", "mule-01"), ("cancel", "mule-01")]


async def test_a_new_run_during_a_suspension_gets_the_session_the_revoke_and_the_cancel():
    ctx = mission(*FETCHED)
    await start(ctx, "t10")
    await track.on_stream(ctx, "mule-01", False)
    await alive(ctx, 1, "mule-01")
    await track.on_tick(ctx)
    ctx.agents.calls.clear()
    await track.on_hello(ctx, "mule-01", hello("mule-01", runtime_epoch="rt-0002"))
    assert [call[:2] for call in ctx.agents.calls] == [("put_session", "mule-01"), ("revoke", "mule-01"), ("cancel", "mule-01")]


async def test_another_package_than_planned_asks_the_lead():
    ctx = mission(*FETCHED)
    await track.on_hello(ctx, "rover-01", hello("rover-01", package_hash="sha256:" + "9" * 64))
    assert [(row["event"], row["reason"], row["class"], row["decided_by"]) for row in ctx.rows] == [
        ("recovery", "package_mismatch", "hive_fault", "code")]
    assert ctx.state.state == "recovering"


# ---- statuses and proofs

async def test_a_status_that_comes_again_writes_one_row():
    ctx = mission(*FETCHED)
    attempt = await start(ctx, "t10")
    ctx.clock.set(5)
    old = build.status(attempt, "working", robot_id="mule-01", at=ctx.clock.now() - 5)
    done = build.status(attempt, "completed", robot_id="mule-01", at=ctx.clock.now())
    for status in (old, done, done, old):
        await track.on_status(ctx, "mule-01", status)
    assert events(ctx) == ["agent_event"]
    assert ctx.rows[0]["words"] == "mule-01 says that t10 is done."


async def test_a_status_of_an_unknown_attempt_is_ignored():
    ctx = mission(*FETCHED)
    attempt = await start(ctx, "t10")
    await track.on_status(ctx, "mule-01", build.status("m12.r3.t10.a9", "failed", robot_id="mule-01", reason="MOTOR_FAULT"))
    await track.on_status(ctx, "rover-01", build.status(attempt, "failed", robot_id="rover-01", reason="MOTOR_FAULT"))
    assert ctx.rows == []


async def test_a_proof_that_comes_again_writes_one_row():
    ctx = mission(*FETCHED)
    attempt = await start(ctx, "t10")
    proof = build.proof(attempt, "mule-01")
    await track.on_proof(ctx, "mule-01", proof)
    await track.on_proof(ctx, "mule-01", proof)
    assert events(ctx) == ["proof"]


async def test_a_proof_of_an_attempt_whose_outcome_is_unknown_is_not_written():
    ctx = mission(*FETCHED)
    attempt = await start(ctx, "t10")
    ctx.write("suspended", "The agent of mule-01 is gone.", cause="agent_down", robot_id="mule-01")
    ctx.rows.clear()
    assert ctx.state.attempts[attempt].state == "unknown"
    await track.on_proof(ctx, "mule-01", build.proof(attempt, "mule-01"))
    assert ctx.rows == []


async def fail(ctx, attempt: str, robot_id: str, reason: str) -> None:
    handed_up = build.example("executive", "status--grasp-failed")["hand_up"]
    status = build.status(attempt, "failed", robot_id=robot_id, at=ctx.clock.now(), reason=reason, hand_up=handed_up)
    await track.on_status(ctx, robot_id, pages.check(status))


@pytest.mark.parametrize("reason, klass", [("MOTOR_FAULT", "robot_health"), ("STALE_SENSOR", "robot_health"), ("RECORD_FAILED", "hive_fault")])
async def test_a_sick_robot_or_program_suspends_as_a_failure(reason, klass):
    ctx = mission(*FETCHED)
    attempt = await start(ctx, "t10")
    await fail(ctx, attempt, "mule-01", reason)
    assert events(ctx)[:3] == ["agent_event", "recovery", "suspended"]
    assert (ctx.rows[1]["reason"], ctx.rows[1]["class"], ctx.rows[1]["decided_by"]) == (reason, klass, "code")
    assert suspension(ctx) == ("failure", "mule-01")
    assert ctx.rows[2]["attempt_id"] == attempt
    tried = build.example("executive", "status--grasp-failed")["hand_up"]["tried"]
    assert ctx.rows[1]["observation_ids"] == [o for entry in tried for o in entry["observation_ids"]]


async def test_the_first_stale_session_only_sends_the_task_again():
    ctx = mission(*FETCHED)
    attempt = await start(ctx, "t10")
    status = build.status(attempt, "rejected", robot_id="mule-01", at=ctx.clock.now(), reason="stale_session",
                          words="The goal carries an old mission number.")
    await track.on_status(ctx, "mule-01", pages.check(status))
    assert events(ctx) == ["agent_event"]
    assert (ctx.state.state, ctx.state.tasks["t10"].state) == ("executing", "waiting")


@pytest.mark.parametrize("reason, cause", [
    ("MODEL_OUTAGE", "model_outage"), ("LINK_LOST", "link_lost"), ("MANUAL_OVERRIDE", "manual"), ("SAFETY_STOP", "safety_stop")])
async def test_these_failures_have_a_cause_of_their_own(reason, cause):
    ctx = mission(*FETCHED)
    attempt = await start(ctx, "t10")
    await fail(ctx, attempt, "mule-01", reason)
    assert events(ctx)[:2] == ["agent_event", "suspended"]
    assert "recovery" not in events(ctx)
    assert suspension(ctx) == (cause, "mule-01")


async def test_a_safety_stop_takes_the_cause_of_the_latch():
    ctx = mission(*FETCHED)
    attempt = await start(ctx, "t10")
    ctx.fleet.robots["mule-01"].gateway |= {"latched": True, "cause": "physical_stop"}
    await fail(ctx, attempt, "mule-01", "SAFETY_STOP")
    assert suspension(ctx) == ("physical_stop", "mule-01")


async def test_a_stale_session_that_comes_as_a_status_sends_the_session_again():
    """The receipt was lost, so the refusal arrives in the stream. The second goal needs the session first."""
    ctx = mission(*AT_THE_BOXES)
    attempt = await start(ctx, "t8")
    rover = ctx.fleet.robots["rover-01"]
    rover.session_sent = ("m12", 1, False)
    refused = build.status(attempt, "rejected", robot_id="rover-01", at=ctx.clock.now(), reason="stale_session", words="Another mission.")
    await track.on_status(ctx, "rover-01", refused)
    assert rover.session_sent is None and ctx.state.tasks["t8"].state == "waiting"


async def test_a_failed_grip_is_left_to_the_flow():
    ctx = mission(*AT_THE_BOXES)
    attempt = await start(ctx, "t8")
    await fail(ctx, attempt, "rover-01", "GRASP_FAILED")
    assert events(ctx) == ["agent_event"]
    assert ctx.state.state == "executing"


# ---- heartbeats

def checked(version: str, passed: bool = True) -> list[dict]:
    return [{"job": "decide", "model_id": "example-model", "at": 1798113000, "passed": passed, "version_seen": version,
             **({} if passed else {"words": "It called no skill."})}]


async def test_a_new_model_version_writes_one_row():
    ctx = mission(*FETCHED)
    for version in ("v1", "v1", "v2", "v2"):
        await beat(ctx, "rover-01", model_checks=checked(version))
    assert events(ctx) == ["model_checked"]
    assert ctx.rows[0]["message"]["last_check"]["version_seen"] == "v2"
    assert ctx.rows[0]["words"] == "The model of rover-01 changed from v1 to v2 and passed its check."


async def test_a_new_model_version_after_the_mission_writes_nothing():
    ctx = mission(*FETCHED)
    ctx.state.state = "ended"
    for version in ("v1", "v2"):
        await beat(ctx, "rover-01", model_checks=checked(version))
    assert ctx.rows == []


async def test_a_failed_model_check_makes_the_robot_not_ready():
    ctx = mission(*FETCHED)
    assert ctx.fleet.ready("rover-01", ctx.clock.mono(), ctx.margins) is None
    await beat(ctx, "rover-01", model_checks=checked("v1", passed=False))
    assert "It called no skill." in ctx.fleet.ready("rover-01", ctx.clock.mono(), ctx.margins)


async def test_a_stuck_robot_gets_one_cancel_with_its_reason():
    ctx = mission(*FETCHED)
    attempt = await start(ctx, "t10")
    for _ in range(2):
        await beat(ctx, "mule-01", yield_state="stuck", grants_held=["motion-1"])
    assert events(ctx) == ["cancel_intent"]
    assert ctx.rows[0]["reason"] == "PATH_BLOCKED"
    await track.on_status(ctx, "mule-01", build.status(attempt, "canceled", robot_id="mule-01", at=ctx.clock.now()))
    assert (ctx.state.tasks["t10"].state, ctx.state.tasks["t10"].reason) == ("failed", "PATH_BLOCKED")


@pytest.mark.parametrize("state", ["paused", "asked_to_move"])
async def test_a_robot_that_waits_is_left_alone(state):
    ctx = mission(*FETCHED)
    await start(ctx, "t10")
    await beat(ctx, "rover-01", yield_state=state)
    assert ctx.rows == [] and calls(ctx, "cancel") == []


async def test_after_a_restart_the_world_is_asked_once_where_the_box_is():
    ctx = mission(*FETCHED)
    ctx.write("suspended", "The Executive restarted. The mission is suspended.", cause="executive_restart")
    for _ in range(2):
        await beat(ctx, "mule-01")
    asked = [call[2] for call in ctx.world.calls if call[1] == "query"]
    assert [(q["question"], q["name"], q["relation"], q["other"]) for q in asked] == [("get_relations", "box_17", "on", "mule-01/deck")]


# ---- the Composer

async def test_a_paused_skill_that_a_waiting_task_needs_asks_the_lead():
    ctx = mission(*AT_THE_BOXES)
    paused = pages.check(build.record("mule-01", paused=[{"skill": "navigate_to", "says": "The calibration is old."}]))
    await track.on_record(ctx, paused)
    assert [(r["event"], r["reason"], r["class"], r["decided_by"], r["task_id"], r["robot_id"]) for r in ctx.rows] == [
        ("recovery", "SKILL_PAUSED", "cannot_here", "code", "t10", "mule-01")]
    assert " any more. The calibration is old. No other robot " in ctx.rows[0]["words"]


async def test_a_record_that_changes_while_a_goal_runs_waits_for_its_end():
    ctx = mission(*AT_THE_BOXES)
    attempt = await start(ctx, "t8")
    paused = build.record("mule-01", paused=[{"skill": "navigate_to", "says": "The calibration is old."}])
    await track.on_record(ctx, paused)
    assert ctx.rows == []
    ctx.state.attempts[attempt].state = "completed"
    await track.on_tick(ctx)
    assert events(ctx) == ["recovery"]


async def test_a_record_that_changes_during_a_person_step_waits_for_its_proof():
    ctx = mission(*AT_THE_BOXES)
    step = next(rec for rec in ctx.state.tasks.values() if rec.task["kind"] == "person")
    step.state = "running"
    await track.on_record(ctx, build.record("mule-01", paused=[{"skill": "navigate_to", "says": "The calibration is old."}]))
    await track.on_tick(ctx)
    assert ctx.rows == []
    step.state = "done"
    await track.on_tick(ctx)
    assert events(ctx) == ["recovery"]


async def test_a_record_that_changes_nothing_writes_nothing():
    ctx = mission(*AT_THE_BOXES)
    await track.on_record(ctx, build.record("mule-01"))
    assert ctx.rows == []


async def test_a_new_version_brings_its_package():
    ctx = mission(*FETCHED)
    record = build.record("mule-02")
    ctx.composer.down = True
    await track.on_record(ctx, record)
    assert ctx.fleet.robots["mule-02"].package is None
    ctx.composer.down = False
    await track.on_record(ctx, record)
    await track.on_record(ctx, record)
    assert ctx.fleet.robots["mule-02"].package["robot_id"] == "mule-02"
    assert len([call for call in ctx.composer.calls if call[0] == "package"]) == 2


async def test_a_package_that_did_not_come_is_fetched_at_the_next_tick():
    ctx = mission(*FETCHED)
    ctx.fleet.composer_ok = ctx.composer.down = True
    await track.on_record(ctx, build.record("mule-01", version=9))
    assert ctx.fleet.robots["mule-01"].package is None  # the one of the version before says nothing about this one
    await track.on_tick(ctx)
    ctx.composer.down = False
    await track.on_tick(ctx)
    assert ctx.fleet.robots["mule-01"].package["robot_id"] == "mule-01"
    asked = len(ctx.composer.calls)
    await track.on_tick(ctx)
    assert len(ctx.composer.calls) == asked


async def test_an_attempt_that_its_agent_forgot_does_not_hold_back_the_question():
    ctx = mission(*AT_THE_BOXES)
    attempt = await start(ctx, "t8")
    ctx.state.attempts[attempt].state = "unknown"
    ctx.fleet.robots["rover-01"].heartbeat = {k: v for k, v in build.heartbeat("rover-01").items() if k != "attempt_id"}
    await track.on_record(ctx, build.record("mule-01", paused=[{"skill": "navigate_to", "says": "The calibration is old."}]))
    assert events(ctx) == ["recovery"]


async def test_a_lost_skill_is_asked_about_again_when_shared_perception_was_down():
    ctx = mission(*AT_THE_BOXES)
    twin = json.loads(json.dumps(able("mule-01")).replace("mule-01", "mule-02"))
    ctx.fleet.robots["mule-02"] = RobotNow("mule-02", record=build.record("mule-02"), package=twin)
    ctx.world.down = True
    await track.on_record(ctx, build.record("mule-01", paused=[{"skill": "navigate_to", "says": "The calibration is old."}]))
    assert ctx.mem.planning_for is None and list(ctx.jobs) == []
    ctx.world.down = False
    await track.on_tick(ctx)
    assert ctx.mem.planning_for == "t10" and list(ctx.jobs) == ["planner"]
    ctx.drop_job("planner")


def test_the_mule_is_covered_until_a_person_has_placed_it():
    ctx = mission("t1")
    assert resume.covered(ctx.state, "mule-01") and resume.covered(ctx.state, "drone-01")
    ctx.state.tasks["t2"].state = "done"
    assert not resume.covered(ctx.state, "drone-01")
    assert not resume.covered(ctx.state, "rover-01")


async def test_when_another_robot_can_take_the_task_the_planner_is_asked():
    ctx = mission(*AT_THE_BOXES)
    twin = json.loads(json.dumps(able("mule-01")).replace("mule-01", "mule-02"))
    ctx.fleet.robots["mule-02"] = RobotNow("mule-02", record=build.record("mule-02"), package=twin)
    await track.on_record(ctx, build.record("mule-01", paused=[{"skill": "navigate_to", "says": "The calibration is old."}]))
    assert ctx.rows == []
    assert ctx.mem.planning_for == "t10"
    assert list(ctx.jobs) == ["planner"]
    ctx.drop_job("planner")
