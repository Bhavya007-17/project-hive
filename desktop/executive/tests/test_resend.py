"""What was lost on the way to an agent goes out again: under the same id, with the same content, never as a second goal."""

import pytest

from hive_exec import dispatch, flow, leases, resend, suspend
from hive_exec.testing import build

from .test_dispatch import BODIES, FIRST, calls, events, later, mission, run_to

ROVER = "rover-01"


async def lost_goal():
    """The first goal went out, and nobody answered for it."""
    ctx = mission()
    await dispatch.send_session(ctx, ROVER)
    ctx.agents.break_(ROVER)
    await dispatch.send_task(ctx, "t1")
    assert events(ctx) == ["dispatch_intent"]
    ctx.agents.calls.clear()
    return ctx


def names(ctx) -> list[str]:
    return [call[0] for call in ctx.agents.calls]


# ---- goals

async def test_a_goal_that_the_agent_never_got_goes_out_again_unchanged():
    ctx = await lost_goal()
    goal = ctx.rows[-1]["message"]
    await resend.on_tick(ctx)
    assert events(ctx) == ["dispatch_intent"] and names(ctx) == ["get_attempt"]  # still no answer
    ctx.agents.fix(ROVER)
    await resend.on_tick(ctx)
    assert calls(ctx.agents, "put_attempt") == [("put_attempt", ROVER, goal)]
    assert events(ctx) == ["dispatch_intent", "dispatch_receipt"]
    assert ctx.state.attempts[FIRST].receipt and list(ctx.state.attempts) == [FIRST]
    ctx.agents.calls.clear()
    await resend.on_tick(ctx)
    assert names(ctx) == []


async def test_a_goal_that_the_agent_has_gets_only_its_receipt():
    ctx = await lost_goal()
    ctx.agents.fix(ROVER)
    ctx.agents.attempts[ROVER, FIRST] = (build.status(FIRST, "working", robot_id=ROVER), None)
    await resend.on_tick(ctx)
    assert names(ctx) == ["get_attempt"]
    assert ctx.rows[-1]["event"] == "dispatch_receipt" and ctx.state.attempts[FIRST].state == "working"


async def test_a_goal_that_is_already_done_keeps_its_proof():
    ctx = await lost_goal()
    ctx.agents.fix(ROVER)
    proof = next(body for _, body in BODIES if body.get("schema") == "hive.proof/v1" and body["attempt_id"] == FIRST)
    ctx.agents.attempts[ROVER, FIRST] = (build.status(FIRST, "completed", robot_id=ROVER, at=ctx.clock.now()), proof)
    await resend.on_tick(ctx)
    assert ctx.state.attempts[FIRST].state == "completed" and ctx.state.attempts[FIRST].agent_proof
    assert ctx.state.tasks["t1"].state != "failed"


async def test_a_silent_agent_and_a_closed_stream_get_nothing():
    ctx = await lost_goal()
    ctx.agents.fix(ROVER)
    ctx.fleet.robots[ROVER].stream_open = False
    await resend.on_tick(ctx)
    ctx.fleet.robots[ROVER].stream_open = True
    later(ctx, ctx.margins.number("M-agent-silent", ROVER))
    await resend.on_tick(ctx)
    assert names(ctx) == []


async def test_a_goal_waits_for_the_session_and_does_not_go_out_while_the_mission_is_suspended():
    ctx = await lost_goal()
    ctx.agents.fix(ROVER)
    ctx.fleet.robots[ROVER].session_sent = None
    await resend.on_tick(ctx)
    assert names(ctx) == []
    await dispatch.send_session(ctx, ROVER)
    await suspend.suspend(ctx, "lead_hold")
    ctx.agents.calls.clear()
    await resend.on_tick(ctx)
    assert "put_attempt" not in names(ctx)


@pytest.mark.parametrize(("landing", "sent"), [("t1", True), ("t8", False)])
async def test_after_the_row_ending_only_the_last_landing_is_asked_for_and_nobody_gets_a_question(landing, sent):
    """The one lost goal is that of t1, whatever it does: only the name in the row counts here."""
    ctx = await lost_goal()
    ctx.agents.fix(ROVER)
    ctx.agents.attempts[ROVER, FIRST] = (build.status(FIRST, "failed", robot_id=ROVER, reason="MOTOR_FAULT", hand_up=build.example("executive", "hand_up--grasp-failed")), None)
    ctx.write("ending", "Sam ends the mission.", end_reason="ended_by_lead", task_id=landing)
    await resend.on_tick(ctx)
    assert events(ctx) == ["dispatch_intent", "ending", *(["dispatch_receipt"] if sent else [])]
    assert ctx.state.state == "ending"


# ---- cancels

async def test_a_lost_cancel_is_sent_again_under_its_id():
    ctx = mission()
    attempt_id = run_to(ctx, "t14")
    ctx.agents.break_(ROVER)
    await dispatch.cancel_attempt(ctx, attempt_id, "The mule moved.", reason="HANDOFF_BROKEN")
    ctx.agents.fix(ROVER)
    await resend.on_tick(ctx)
    first, second = calls(ctx.agents, "cancel")
    assert first == second and events(ctx).count("cancel_intent") == 1
    await resend.on_tick(ctx)
    assert len(calls(ctx.agents, "cancel")) == 2  # the agent has it now


async def test_no_cancel_goes_out_for_an_attempt_that_is_over():
    ctx = mission()
    attempt_id = run_to(ctx, "t14")
    ctx.agents.break_(ROVER)
    await dispatch.cancel_attempt(ctx, attempt_id, "The mule moved.", reason="HANDOFF_BROKEN")
    ctx.write("agent_event", "Canceled.", message=build.status(attempt_id, "canceled", robot_id=ROVER), attempt_id=attempt_id, task_id="t14",
              robot_id=ROVER)
    ctx.agents.fix(ROVER)
    ctx.agents.calls.clear()
    await resend.on_tick(ctx)
    assert names(ctx) == []


async def test_a_cancel_that_a_suspension_could_not_deliver_is_sent_again():
    ctx = mission()
    attempt_id = run_to(ctx, "t14")
    ctx.agents.break_(ROVER)
    await suspend.suspend(ctx, "lead_hold")
    ctx.agents.fix(ROVER)
    ctx.agents.calls.clear()
    await resend.on_tick(ctx)
    assert [call[2]["attempt_id"] for call in calls(ctx.agents, "cancel")] == [attempt_id]


@pytest.mark.parametrize("arrived_late", [False, True])
async def test_a_goal_that_arrives_after_its_cancel_is_canceled_again(arrived_late):
    """While the robots held, the agent did not know the goal, so there was nothing to cancel. Later the goal gets there after all."""
    ctx = await lost_goal()
    await dispatch.cancel_attempt(ctx, FIRST, "The way is blocked.", reason="PATH_BLOCKED")
    ctx.agents.fix(ROVER)
    ctx.state.state = "recovering"
    await resend.on_tick(ctx)
    assert "put_attempt" not in names(ctx)
    if arrived_late:
        ctx.agents.attempts[ROVER, FIRST] = (build.status(FIRST, "working", robot_id=ROVER), None)
    ctx.state.state = "executing"
    await resend.on_tick(ctx)
    assert names(ctx)[-2:] == ["get_attempt" if arrived_late else "put_attempt", "cancel"]


# ---- answers

async def asking():
    """The agent asks something, and its answer is lost."""
    ctx = mission()
    attempt_id = run_to(ctx, "t14")
    asked = build.example("executive", "status--asks")["hand_up"]
    ctx.write("agent_event", "Asks.", message=build.status(attempt_id, "input_required", robot_id=ROVER, at=ctx.clock.now(), hand_up=asked),
              attempt_id=attempt_id, task_id="t14", robot_id=ROVER)
    ctx.agents.break_(ROVER)
    answer = build.example("executive", "answer--lead-allows-one-try") | {"attempt_id": attempt_id}
    await dispatch.send_answer(ctx, attempt_id, answer)  # the click of the lead does not fail
    assert ctx.rows[-1]["event"] == "answered"
    return ctx, attempt_id, answer


async def test_a_lost_answer_is_sent_again_under_its_id():
    ctx, _, answer = await asking()
    ctx.agents.fix(ROVER)
    await resend.on_tick(ctx)
    await resend.on_tick(ctx)
    assert calls(ctx.agents, "answer") == [("answer", ROVER, answer)] * 2  # the lost one and the one that arrived
    assert events(ctx).count("answered") == 1


@pytest.mark.parametrize("state", ["working", "failed"])
async def test_an_answer_that_nobody_waits_for_is_dropped(state):
    ctx, attempt_id, _ = await asking()
    more = {"reason": "GRASP_FAILED", "words": "The grip failed."} if state == "failed" else {}
    ctx.write("agent_event", "Goes on.", message=build.status(attempt_id, state, robot_id=ROVER, at=ctx.clock.now(), **more),
              attempt_id=attempt_id, task_id="t14", robot_id=ROVER)
    ctx.agents.fix(ROVER)
    ctx.agents.calls.clear()
    await resend.on_tick(ctx)
    assert names(ctx) == []


async def test_a_lost_answer_to_a_robot_that_waits_for_a_right_is_sent_again():
    """The right itself arrived; only the word that it is there was lost."""
    ctx = mission()
    attempt_id = run_to(ctx, "t14", "submitted")
    asked = {"kind": "awaiting_grant", "resource": "motion", "words": "I wait for the right to move."}
    ctx.write("agent_event", "Asks.", message=build.status(attempt_id, "input_required", robot_id=ROVER, at=ctx.clock.now(), hand_up=asked),
              attempt_id=attempt_id, task_id="t14", robot_id=ROVER)
    ctx.agents.break_(ROVER)
    await leases.give(ctx, attempt_id)
    ctx.agents.fix(ROVER)
    motion = ctx.state.held("motion")
    ctx.fleet.robots[ROVER].heartbeat = build.heartbeat(ROVER, at=ctx.clock.now(), grants_held=[motion.grant_id])
    await leases.on_beat(ctx, ROVER)
    answers = [call[2] for call in calls(ctx.agents, "answer")]
    assert [(page["kind"], page["grant_id"]) for page in answers][-1:] == [("grant_ref", motion.grant_id)]


async def test_nothing_is_sent_without_an_open_mission():
    ctx = await lost_goal()
    ctx.agents.fix(ROVER)
    for state in (None, "ended"):
        ctx.state.state = state
        await resend.on_tick(ctx)
    assert names(ctx) == []


async def test_a_task_stays_one_attempt_while_its_goal_is_on_the_way():
    ctx = await lost_goal()
    offered = flow.next_step(ctx.state, ctx.fleet, ctx.mem, ctx.margins, ctx.clock.now(), ctx.clock.mono())
    assert not isinstance(offered, flow.SendTask)
