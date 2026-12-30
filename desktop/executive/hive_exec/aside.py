"""A robot that stands idle in the way of the one that moves gets the right to move for as long as it needs to step aside.

Flowchart, agent.yield and executive.lease step 7: robots never pass a right to each other. The one that moves pauses, the
Executive takes its right, gives the other one a right with the holder "yield:<robot>", and gives the first one a new right after.
"""

from . import dispatch, flow, fold, leases, rules
from .ctx import Ctx
from .margins import Margins
from .predicates import box_at
from .types import AttemptRec, Fleet, GrantRec, Memory, MissionView

HOLDER = "yield:"  # hive.grant/v1, holder
BUDGET = fold.BUDGET_OF["reorder"]  # stepping aside changes only who moves first


def is_for_aside(grant: GrantRec) -> bool:
    return grant.holder.startswith(HOLDER)


def may_step(state: MissionView, fleet: Fleet, margins: Margins, mono: float, robot_id: str) -> bool:
    """True while the robot asks to step aside, stands idle under its agent, and nothing speaks against moving it."""
    robot = fleet.robots.get(robot_id)
    if robot is None or not robot.stream_open or robot.heartbeat is None or robot.heartbeat["yield_state"] != "asked_to_move":
        return False
    if state.state != "executing" or state.agents_suspended or fleet.app_streams < 1 or leases.person_on_floor(state):
        return False
    if fleet.ready(robot_id, mono, margins) is not None or "drone" in robot.gateway or robot_id in _at_the_deck(state):
        return False
    if robot_id == box_at(state)[0]:
        return False  # whether to drive with a box in the jaws is a question for the plan
    return not any(attempt.robot_id == robot_id and flow.is_live(fleet, attempt) for attempt in state.attempts.values())


def _at_the_deck(state: MissionView) -> set[str | None]:
    """A box may hang over the deck: neither the robot with the deck nor the one that works over it may move."""
    deck = state.held("mule_deck")
    attempt = state.attempts.get(deck.holder) if deck else None
    return {deck.robot_id, leases.deck_robot(attempt.goal) if attempt else None} if deck else set()


def next_robot(state: MissionView, fleet: Fleet, mem: Memory, margins: Margins, mono: float) -> str | None:
    """The robot whose stepping aside has to go on now: the right is taken for it, or it gets the right that was taken."""
    motion = state.held("motion")
    for robot_id in fleet.robots:
        attempt = _paused(state, fleet, motion) if motion else state.attempts.get(mem.replies.get(_note(robot_id), ""))
        if attempt and flow.is_live(fleet, attempt) and not attempt.cancel_asked and may_step(state, fleet, margins, mono, robot_id):
            return robot_id
    return None


def _paused(state: MissionView, fleet: Fleet, motion: GrantRec) -> AttemptRec | None:
    """The attempt that has the right to move and waits because a robot is in its way."""
    beat = fleet.robots[motion.robot_id].heartbeat if motion.robot_id in fleet.robots else None
    if motion.state != "held" or beat is None or beat["yield_state"] != "paused" or motion.grant_id not in beat["grants_held"]:
        return None
    return state.attempts.get(motion.holder)


def _note(robot_id: str) -> str:
    """Note in mem.replies: the attempt whose right was taken so that this robot can step aside."""
    return f"aside:{robot_id}"


def _behind(robot_id: str) -> str:
    """Note in mem.replies: the attempt that waits while this robot has the right to step aside."""
    return f"behind:{robot_id}"


async def step(ctx: Ctx, robot_id: str) -> None:
    motion = ctx.state.held("motion")
    if motion is None:
        ctx.mem.replies[_behind(robot_id)] = ctx.mem.replies.pop(_note(robot_id))
        await leases.give_aside(ctx, robot_id, f"{HOLDER}{robot_id}")
        return
    attempt = ctx.state.attempts[motion.holder]
    if ctx.state.budgets.get(BUDGET, 0) <= 0:
        words = f"{robot_id} is in the way of {motion.robot_id}, and the budget for stepping aside is used up."
        await dispatch.cancel_attempt(ctx, attempt.attempt_id, words, reason="PATH_BLOCKED")
        return
    ctx.write("recovery", f"{robot_id} is in the way of {motion.robot_id}. {motion.robot_id} waits while {robot_id} steps aside.",
              reason="busy", decided_by="envelope", robot_id=robot_id, **{"class": "busy"})
    leases.note_taken(ctx, attempt.attempt_id)
    ctx.mem.replies[_note(robot_id)] = attempt.attempt_id
    await leases.revoke(ctx, motion.grant_id, f"{motion.grant_id} is taken back from {motion.robot_id}, so that {robot_id} can step aside.")


async def on_beat(ctx: Ctx, robot_id: str) -> None:
    """The end: the robot is out of the way, it may not move any more, or it takes too long."""
    if ctx.fleet.robots[robot_id].heartbeat["yield_state"] != "asked_to_move":
        ctx.mem.replies.pop(_note(robot_id), None)
    motion = ctx.state.held("motion")
    if motion is None or motion.robot_id != robot_id or not is_for_aside(motion) or motion.state != "held":
        return
    if not may_step(ctx.state, ctx.fleet, ctx.margins, ctx.clock.mono(), robot_id):
        await leases.revoke(ctx, motion.grant_id, f"{robot_id} has stepped aside or has to stop, so {motion.grant_id} is taken back.")
    elif ctx.clock.now() - motion.given_at > rules.ASIDE_S:
        words = f"{robot_id} did not get out of the way in {rules.ASIDE_S:.0f} s."
        await leases.revoke(ctx, motion.grant_id, f"{words} {motion.grant_id} is taken back.")
        waiting = ctx.state.attempts.get(ctx.mem.replies.get(_behind(robot_id), ""))
        if waiting and flow.is_live(ctx.fleet, waiting) and not waiting.cancel_asked:
            await dispatch.cancel_attempt(ctx, waiting.attempt_id, words, reason="PATH_BLOCKED")  # it ends like a stuck one
