"""Sends again what got lost on the way to an agent: under the same id, with the same content, once at every tick.

A silent agent gets nothing: its missing heartbeat suspends the mission before long. The rights are not here:
leases.Renewer sends the right to move again, and every heartbeat that still lists a revoked right brings a new revoke.
"""

import logging

from . import dispatch, flow, leases, suspend, track
from .ctx import Ctx
from .errors import WorldDown
from .types import LIVE_ATTEMPT_STATES, AttemptRec

log = logging.getLogger(__name__)


async def on_tick(ctx: Ctx) -> None:
    if ctx.state.state in (None, "ended"):
        return
    for attempt in [a for a in ctx.state.attempts.values() if a.state in LIVE_ATTEMPT_STATES]:
        if not _hears(ctx, attempt.robot_id):
            continue
        if _goal_is_due(ctx, attempt):  # before its cancel: an agent can only end what it knows
            await _goal(ctx, attempt)
        if attempt.cancel_asked and attempt.state in LIVE_ATTEMPT_STATES and not suspend.was_told(ctx, attempt.attempt_id):
            await _cancel(ctx, attempt)
        await _answer(ctx, attempt)
    try:
        await dispatch.read_changed(ctx, [])
    except WorldDown as error:
        log.warning("What changed in shared perception is read later: %s", error)


def _hears(ctx: Ctx, robot_id: str) -> bool:
    robot = ctx.fleet.robots.get(robot_id)
    return (robot is not None and robot.stream_open and robot.runtime_epoch is not None
            and ctx.clock.mono() - robot.heartbeat_mono < ctx.margins.number("M-agent-silent", robot_id))


def _goal_is_due(ctx: Ctx, attempt: AttemptRec) -> bool:
    """A goal without a receipt. While the robots hold or the mission ends, only a landing counts, as in the flow."""
    state = ctx.state
    if attempt.state != "submitted" or attempt.receipt:
        return False
    if ctx.fleet.robots[attempt.robot_id].session_sent != flow.wanted_session(state, ctx.mem):
        return False  # an agent refuses a goal whose session it does not have yet
    lands = any(check["pred"] == "landed" for check in attempt.goal.get("success", []))
    return (state.state == "executing" or state.state == "recovering" and lands
            or attempt.task_id == flow.final_landing(state, ctx.mem))


async def _goal(ctx: Ctx, attempt: AttemptRec) -> None:
    robot_id, attempt_id = attempt.robot_id, attempt.attempt_id
    suspend.forget_told(ctx, attempt_id)  # a cancel that found no goal counts no more: the goal is on its way again
    arrived, answer = await leases.reach(ctx, ctx.agents.get_attempt(robot_id, attempt_id), f"Ask for {attempt_id}")
    if not arrived:
        return
    status, proof = answer
    if status is None:
        arrived, status = await leases.reach(ctx, ctx.agents.put_attempt(robot_id, attempt.goal), f"Send {attempt_id} again")
        if not arrived:
            return
    elif proof:
        await track.on_proof(ctx, robot_id, proof)  # first: a completed attempt without its proof counts as failed
    dispatch.take_receipt(ctx, attempt_id, status)
    if status["state"] in ("failed", "rejected") and ctx.state.state not in suspend.NOT_OPEN:
        await track.after_failure(ctx, attempt, status.get("reason"))


async def _cancel(ctx: Ctx, attempt: AttemptRec) -> None:
    await suspend.send_cancel(ctx, attempt.attempt_id)
    if suspend.was_told(ctx, attempt.attempt_id):
        return
    arrived, answer = await leases.reach(ctx, ctx.agents.get_attempt(attempt.robot_id, attempt.attempt_id), f"Ask for {attempt.attempt_id}")
    if arrived and answer[0] is None:
        suspend.note_told(ctx, attempt.attempt_id)  # the goal never came, so there is nothing to take back


async def _answer(ctx: Ctx, attempt: AttemptRec) -> None:
    if not dispatch.answer_is_due(ctx, attempt):
        return
    if not await dispatch.deliver_answer(ctx, attempt.attempt_id):
        await suspend.read_attempt(ctx, attempt.robot_id, attempt.attempt_id)  # it may have gone on without the answer
