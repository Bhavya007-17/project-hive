"""A suspension: rows first, then every robot that can be reached holds, and its goal and its right to move are taken back."""

import pytest

from hive_common import pages
from hive_exec import flow, fold, leases, suspend, track
from hive_exec.testing import build
from hive_exec.types import RobotNow

RUN = "rt-90ab"
STILL = {"v_mps": 0, "w_radps": 0}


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
    for robot_id in ("mule-01", "rover-01", "drone-01"):
        ctx.fleet.robots[robot_id] = RobotNow(
            robot_id, heartbeat=build.heartbeat(robot_id), heartbeat_mono=mono, gateway=build.gateway(robot_id, measured=STILL),
            still_mono=mono - 10, runtime_epoch=RUN, stream_open=True)
    ctx.fleet.app_streams, ctx.fleet.app_gone_mono = 1, None
    return ctx


async def start(ctx, task_id: str, state: str = "working") -> str:
    """The goal of a task is sent, its agent has taken it and has its rights. The calls so far are forgotten."""
    task = ctx.state.tasks[task_id].task
    attempt_id = f"m12.r3.{task_id}.a1"
    goal = build.goal(attempt_id=attempt_id, robot_id=task["robot_id"], kind=task["kind"], success=task["success"], pre=[], hold=[])
    ids = {"attempt_id": attempt_id, "task_id": task_id, "robot_id": task["robot_id"]}
    ctx.write("dispatch_intent", "Sent.", message=goal, **ids)
    ctx.write("agent_event", "Taken.", message=build.status(attempt_id, state, robot_id=task["robot_id"], at=ctx.clock.now()), **ids)
    await leases.give(ctx, attempt_id)
    ctx.agents.calls.clear()
    ctx.rows.clear()
    return attempt_id


def events(ctx) -> list[str]:
    return [row["event"] for row in ctx.rows]


def calls(ctx, name: str) -> list[tuple]:
    return [call for call in ctx.agents.calls if call[0] == name]


@pytest.mark.parametrize("cause", pages.values("executive:suspend_cause"))
def test_every_cause_has_words_for_a_robot_and_for_none(cause):
    for robot_id in (None, "mule-01", "drone-01"):
        for name in (None, "Sam"):
            words = suspend.words_for(cause, robot_id, name)
            assert words.endswith("The mission is suspended.")
            assert "None" not in words and "{" not in words


def test_words_name_the_person():
    assert suspend.words_for("stop_all", None, "Sam") == "STOP ALL by Sam. The mission is suspended."
    assert suspend.words_for("manual", "drone-01", None) == "The safety pilot flies drone-01 by hand. The mission is suspended."


async def test_rows_come_before_the_calls_and_the_revoke_before_the_cancel():
    ctx = mission("t1", "t2", "t8", "t9")
    attempt = await start(ctx, "t10")
    seen_at_first_call = []
    put_session = ctx.agents.put_session

    async def noted(robot_id, session):
        seen_at_first_call.append(events(ctx))
        await put_session(robot_id, session)

    ctx.agents.put_session = noted
    await suspend.suspend(ctx, "lead_hold", act={"act_id": "a1", "operator_name": "Sam"})
    assert seen_at_first_call[0] == ["suspended"]
    assert ctx.rows[0]["operator_name"] == "Sam"
    assert sorted(events(ctx)[1:]) == ["cancel_intent", "revoke"]
    assert [call[0] for call in ctx.agents.calls[-2:]] == ["revoke", "cancel"]
    assert all(call[2]["suspended"] and call[2]["mission_epoch"] == 2 for call in calls(ctx, "put_session"))
    assert {call[1] for call in calls(ctx, "put_session")} == {"mule-01", "rover-01", "drone-01"}
    assert calls(ctx, "cancel")[0][2]["attempt_id"] == attempt
    assert calls(ctx, "cancel")[0][2]["words"] == "The mission is suspended: a person holds the mission."


@pytest.mark.parametrize("state", [None, "suspended", "ending", "ended"])
async def test_nothing_happens_without_an_open_mission(state):
    ctx = mission("t1")
    ctx.state.state = state
    await suspend.suspend(ctx, "lead_hold")
    assert ctx.rows == [] and ctx.agents.calls == []


async def test_the_planner_and_the_questions_are_dropped():
    ctx = mission("t1", "t2")
    asked = build.example("executive", "status--asks")["hand_up"]
    attempt = await start(ctx, "t3")
    ctx.write("agent_event", "Asks.", message=build.status(attempt, "input_required", robot_id="drone-01", at=ctx.clock.now(), hand_up=asked),
              attempt_id=attempt, task_id="t3", robot_id="drone-01")

    async def job():
        return None

    ctx.mem.planner_busy, ctx.mem.planning_for, generation = True, "t3", ctx.mem.planner_gen
    ctx.start_job("planner", job())
    ctx.start_job(f"handup:{attempt}", job())
    await suspend.suspend(ctx, "lead_hold")
    assert ctx.jobs == {}
    assert (ctx.mem.planner_busy, ctx.mem.planning_for, ctx.mem.planner_gen) == (False, None, generation + 1)


async def test_the_deck_right_is_kept():
    ctx = mission("t1", "t2", "t8")
    await start(ctx, "t9", "submitted")
    await suspend.suspend(ctx, "lead_hold")
    assert [call[2] for call in calls(ctx, "revoke")] == ["motion-1"]
    assert ctx.state.held("mule_deck").state == "held"


async def test_an_ended_attempt_gets_only_the_revoke():
    ctx = mission("t1", "t2", "t8", "t9")
    attempt = await start(ctx, "t10")
    ctx.write("agent_event", "Failed.", message=build.status(attempt, "failed", robot_id="mule-01", at=ctx.clock.now(), reason="MODEL_OUTAGE"),
              attempt_id=attempt, task_id="t10", robot_id="mule-01", reason="MODEL_OUTAGE")
    await suspend.suspend(ctx, "model_outage", robot_id="mule-01", attempt_id=attempt)
    assert "cancel_intent" not in events(ctx)
    assert calls(ctx, "cancel") == []
    assert len(calls(ctx, "revoke")) == 1


async def test_no_answer_to_the_cancel_keeps_the_attempt_and_its_right():
    ctx = mission("t1", "t2", "t8", "t9")
    attempt = await start(ctx, "t10")
    ctx.agents.break_("mule-01")
    await suspend.suspend(ctx, "lead_hold")
    assert ctx.state.attempts[attempt].state == "working"
    assert ctx.state.held("motion").state == "revoking"

    ctx.agents.fix("mule-01")
    ctx.agents.calls.clear()
    await suspend.clean_up(ctx, "mule-01")  # its next hello
    assert [call[0] for call in ctx.agents.calls] == ["put_session", "revoke", "cancel"]
    assert events(ctx).count("cancel_intent") == events(ctx).count("revoke") == 1

    ctx.agents.calls.clear()
    await suspend.clean_up(ctx, "mule-01")
    assert ctx.agents.calls == []


async def test_already_terminal_reads_how_the_attempt_ended():
    ctx = mission("t1", "t2", "t8", "t9")
    attempt = await start(ctx, "t10")
    ctx.agents.cancel_answers[attempt] = {"schema": "hive.cancel_answer/v1", "cancel_id": "can-1", "attempt_id": attempt,
                                          "result": "already_terminal"}
    done = build.status(attempt, "completed", robot_id="mule-01", at=ctx.clock.now())
    ctx.agents.attempts["mule-01", attempt] = (done, build.proof(attempt, "mule-01"))
    await suspend.suspend(ctx, "lead_hold")
    assert events(ctx)[-2:] == ["proof", "agent_event"]  # "completed" without its proof would count as failed
    assert ctx.state.attempts[attempt].state == "completed"
    assert ctx.state.attempts[attempt].agent_proof


async def test_app_gone_stops_every_robot():
    ctx = mission("t1", "t2", "t8", "t9")
    await start(ctx, "t10")
    await suspend.suspend(ctx, "app_gone")
    stopped = sorted((call[1], call[2]["cause"]) for call in ctx.gateways.calls)
    assert stopped == [("drone-01", "app_gone"), ("mule-01", "app_gone"), ("rover-01", "app_gone")]  # safety.app-gone, step 5


async def test_a_drone_that_came_down_stops_the_others():
    ctx = mission("t1", "t2")
    await start(ctx, "t3")
    ctx.fleet.robots["drone-01"].gateway |= {"latched": True, "cause": "drone_down"}
    await suspend.suspend(ctx, "safety_stop", robot_id="drone-01")
    assert sorted((call[1], call[2]["cause"]) for call in ctx.gateways.calls) == [("mule-01", "drone_down"), ("rover-01", "drone_down")]


async def test_a_ground_robot_that_was_stopped_for_the_drone_stops_nobody():
    ctx = mission("t1", "t2")
    await start(ctx, "t3")
    ctx.fleet.robots["mule-01"].gateway |= {"latched": True, "cause": "drone_down"}  # the stop that the Executive sent
    await suspend.suspend(ctx, "safety_stop", robot_id="mule-01")
    assert ctx.gateways.calls == []


async def test_a_robot_that_is_latched_too_gets_one_row_for_its_latch():
    ctx = mission("t1", "t2", "t8", "t9")
    await start(ctx, "t10")
    ctx.fleet.robots["rover-01"].gateway |= {"latched": True, "cause": "robot_stop"}
    await suspend.suspend(ctx, "lead_hold")
    assert events(ctx)[:2] == ["suspended", "stop_seen"]
    assert [(row["robot_id"], row["cause"]) for row in ctx.rows if row["event"] == "stop_seen"] == [("rover-01", "robot_stop")]

    ctx.state.state, ctx.state.agents_suspended = "executing", False  # the mission went on while the rover stayed latched
    await suspend.suspend(ctx, "lead_hold")
    assert events(ctx).count("suspended") == 2 and events(ctx).count("stop_seen") == 1


async def test_nothing_is_taken_back_once_the_mission_has_ended():
    ctx = mission("t1", "t2", "t8", "t9")
    await start(ctx, "t10")
    ctx.state.state = "ended"
    await suspend.clean_up(ctx, "mule-01")
    await suspend.clean_up(ctx)
    assert ctx.rows == [] and ctx.agents.calls == []


# ---- a person drives

async def test_manual_waits_for_the_agent_that_ends_its_attempt_itself():
    ctx = mission("t1", "t2")
    attempt = await start(ctx, "t3")
    await suspend.suspend(ctx, "manual", robot_id="drone-01")
    assert calls(ctx, "cancel") == [] and calls(ctx, "revoke") == []
    assert len(calls(ctx, "put_session")) == 3

    await track.on_status(ctx, "drone-01", build.status(attempt, "failed", robot_id="drone-01", at=ctx.clock.now(), reason="MANUAL_OVERRIDE"))
    assert calls(ctx, "cancel") == []
    assert len(calls(ctx, "revoke")) == 1
    assert "cancel_intent" not in events(ctx)


async def test_manual_cancels_when_the_agent_says_nothing():
    ctx = mission("t1", "t2")
    await start(ctx, "t3")
    await suspend.suspend(ctx, "manual", robot_id="drone-01")
    ctx.clock.set(0.9)
    await track.on_tick(ctx)
    assert calls(ctx, "cancel") == []
    ctx.clock.set(1)
    await track.on_tick(ctx)
    assert len(calls(ctx, "cancel")) == 1


# ---- after a restart of the Executive

async def restarted(ctx) -> None:
    """What restart.load leaves behind: the row, and robots that have not said hello yet."""
    ctx.write("suspended", "The Executive restarted. The mission is suspended.", cause="executive_restart")
    ctx.rows.clear()
    ctx.mem.replies.clear()


async def test_after_a_restart_a_live_attempt_is_canceled():
    ctx = mission("t1", "t2", "t8", "t9")
    attempt = await start(ctx, "t10")
    await restarted(ctx)
    ctx.agents.live["mule-01"] = [build.status(attempt, "working", robot_id="mule-01")]
    await suspend.clean_up(ctx, "mule-01")
    # The case executive-restart, lines 289 to 291: here the cancel goes before the revoke.
    assert [call[0] for call in ctx.agents.calls] == ["put_session", "live_attempts", "cancel", "revoke"]
    assert calls(ctx, "cancel")[0][2]["words"] == "The mission is suspended: the Executive restarted."


async def test_after_a_restart_an_attempt_that_ended_meanwhile_is_read_and_not_canceled():
    ctx = mission("t1", "t2", "t8", "t9")
    attempt = await start(ctx, "t10")
    await restarted(ctx)
    ctx.agents.attempts["mule-01", attempt] = (build.status(attempt, "completed", robot_id="mule-01", at=ctx.clock.now()), None)
    await suspend.clean_up(ctx, "mule-01")
    assert calls(ctx, "cancel") == []
    assert ctx.state.attempts[attempt].state == "completed"


async def test_when_the_mission_ends_the_goal_is_taken_back_with_other_words():
    ctx = mission("t1", "t2", "t8", "t9")
    await start(ctx, "t10")
    ctx.write("ending", "Sam ends the mission.", end_reason="ended_by_lead")
    await suspend.clean_up(ctx)
    assert calls(ctx, "cancel")[0][2]["words"] == "The mission ends."


async def test_the_last_landing_is_not_taken_back_when_its_agent_connects_again():
    ctx = mission("t1", "t2", "t3")
    landing = await start(ctx, "t5")
    ctx.write("ending", "Sam ends the mission.", end_reason="ended_by_lead", robot_id="drone-01", task_id="t5")
    await suspend.clean_up(ctx, "drone-01")
    assert calls(ctx, "cancel") == calls(ctx, "revoke") == []
    ctx.mem.waits[flow.CHECKLIST] = ctx.clock.mono()
    await suspend.clean_up(ctx, "drone-01")
    assert [call[2]["attempt_id"] for call in calls(ctx, "cancel")] == [landing] and len(calls(ctx, "revoke")) == 1
