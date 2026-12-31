"""Rights: who may move, and who may work over the deck of the mule.

One right to move and one right to the deck at a time. The row is written before the agent hears of it. A right is back
only when a heartbeat of the same run of the agent no longer lists it. An agent that is gone gives nothing back.
"""

import asyncio
import logging
from collections.abc import Awaitable
from typing import Any

from . import flow, rules
from .ctx import Ctx
from .errors import AgentUnreachable, NotFound, Refused
from .predicates import still
from .shapes import shape_of
from .types import LIVE_ATTEMPT_STATES, AttemptRec, GrantRec, MissionView, RobotNow

log = logging.getLogger(__name__)

FLOOR_STEPS = frozenset(("place_robot", "swap_battery", "fix_layout", "clear_arena"))  # list executive:person_step


async def reach(ctx: Ctx, call: Awaitable[Any], what: str) -> tuple[bool, Any]:
    """One call to an agent, at most M-cancel-answer long. False: it did not answer. That is logged, never raised."""
    try:
        return True, await asyncio.wait_for(call, ctx.margins.number("M-cancel-answer"))
    except (AgentUnreachable, TimeoutError) as error:
        log.warning("%s: %s", what, error or "no answer in time")
        return False, None


def person_on_floor(state: MissionView) -> bool:
    """A step that brings a person between the robots is shown and not proved yet."""
    return any(rec.state == "running" and rec.task.get("person", {}).get("step") in FLOOR_STEPS for rec in state.tasks.values())


# ---- giving

async def give(ctx: Ctx, attempt_id: str) -> None:
    """Gives the rights that the attempt still lacks, motion first. A right that must wait is tried again later."""
    attempt = ctx.state.attempts[attempt_id]
    task = ctx.state.tasks[attempt.task_id].task
    shape = shape_of(task)
    for resource in shape.needs if shape else ():
        held = ctx.state.held(resource)
        if held and held.state == "held" and held.holder == attempt_id:
            continue
        if _must_wait(ctx, attempt, resource, held) or not await _give(ctx, attempt, resource, held):
            flow.note_try(ctx.mem, flow.GiveGrants(attempt_id), ctx.clock.mono())
            return


def _must_wait(ctx: Ctx, attempt: AttemptRec, resource: str, held: GrantRec | None) -> str | None:
    """Why the right cannot be given now. None when it can."""
    if ctx.state.agents_suspended:
        return "The mission is suspended."
    if held and not (resource == "mule_deck" and _goes_on(ctx.state, held, attempt)):
        return f"{held.grant_id} is not back yet."
    if resource == "motion":
        if ctx.mem.composer_grant:
            return "The Composer holds the right to move."
        if person_on_floor(ctx.state):
            return "A person is on the floor."
        if ctx.fleet.latched(attempt.robot_id):
            return f"{attempt.robot_id} is stopped."
        return None if flow.watched(ctx.state, ctx.fleet, ctx.mem, attempt.task_id) else "No app is open."
    mule_id = deck_robot(attempt.goal)
    mule = ctx.fleet.robots.get(mule_id or "")
    motion = ctx.state.held("motion")
    if mule is None or motion and motion.robot_id == mule_id or not still(mule, ctx.margins, ctx.clock.mono()):
        return "The mule may still move."
    return None


def _goes_on(state: MissionView, held: GrantRec, attempt: AttemptRec) -> bool:
    """After a suspension the deck goes to the robot's next attempt under its old id, so it is never free in between."""
    before = state.attempts.get(held.holder)
    over = before is None or before.state in ("completed", "failed", "canceled", "rejected") or before.lost
    return held.state == "held" and held.robot_id == attempt.robot_id and over


async def _give(ctx: Ctx, attempt: AttemptRec, resource: str, held: GrantRec | None) -> bool:
    what = "the right to move" if resource == "motion" else "the right to the deck"
    return await _put_new(ctx, resource, held.grant_id if held else f"{resource}-{_next_number(ctx, resource)}", attempt.robot_id,
                          attempt.attempt_id, what, attempt_id=attempt.attempt_id, task_id=attempt.task_id)


async def give_aside(ctx: Ctx, robot_id: str, holder: str) -> None:
    """The right to move for a robot without a task, which only steps out of the way of another one (aside.py)."""
    await _put_new(ctx, "motion", f"motion-{_next_number(ctx, 'motion')}", robot_id, holder, "the right to move, to step aside")


async def _put_new(ctx: Ctx, resource: str, grant_id: str, robot_id: str, holder: str, what: str, **about: str) -> bool:
    page = {"schema": "hive.grant/v1", "grant_id": grant_id, "resource": resource, "robot_id": robot_id, "holder": holder}
    if resource == "motion":
        page["expires_mono_s"] = ctx.clock.mono() + ctx.margins.number("M-lease-motion")
    ctx.write("grant", f"{robot_id} gets {what}: {grant_id}.", grant_id=grant_id, robot_id=robot_id, message=page, **about)
    ctx.mem.waits.pop(_listed(grant_id), None)  # a deck given again: only a heartbeat from now on shows it held
    robot = ctx.fleet.robots.get(robot_id)
    if robot and robot.runtime_epoch:
        ctx.mem.replies[_run(grant_id)] = robot.runtime_epoch
    arrived, _ = await reach(ctx, ctx.agents.put_grant(robot_id, page), f"{grant_id} to {robot_id}")
    if not arrived:
        return False  # the renewer sends a right to move again; a right that never arrived comes back by the heartbeat
    await _answer_ask(ctx, ctx.state.grants[grant_id])
    return True


async def _answer_ask(ctx: Ctx, grant: GrantRec) -> None:
    """Tells an agent that asked for this right that it has it."""
    attempt = ctx.state.attempts.get(grant.holder)
    asked = attempt.hand_up if attempt and attempt.state == "input_required" and not attempt.cancel_asked else None
    if ctx.state.agents_suspended:
        return
    if asked and asked["kind"] == "awaiting_grant" and asked.get("resource", grant.resource) == grant.resource:
        from . import dispatch

        await dispatch.send_answer(ctx, attempt.attempt_id, {
            "schema": "hive.answer/v1", "answer_id": ctx.ids.short("ans"), "attempt_id": attempt.attempt_id, "kind": "grant_ref",
            "answered_by": "code", "grant_id": grant.grant_id})


def _next_number(ctx: Ctx, resource: str) -> int:
    """The numbers of the mission and of the Composer count on together, also over a restart, so that no id is ever used twice."""
    number = max(ctx.state.grant_count.get(resource, 0), ctx.mem.replies.get(f"grants:{resource}", 0), ctx.ids.grants_before()) + 1
    ctx.mem.replies[f"grants:{resource}"] = number
    return number


def deck_robot(page: dict) -> str | None:
    """The robot whose deck the checks of a task or a goal name."""
    for check in page.get("success", []) + page.get("pre", []):
        for arg in check["args"]:
            if arg.endswith("/deck"):
                return arg.split("/")[0]
    return None


# ---- taking back

def note_taken(ctx: Ctx, attempt_id: str) -> None:
    """The right to move of a working attempt was taken for a while: the flow gives it one new right, and only one."""
    ctx.mem.waits[f"taken:{attempt_id}"] = sum(grant.holder == attempt_id for grant in ctx.state.grants.values())


async def revoke(ctx: Ctx, grant_id: str, words: str) -> None:
    """Row first, then the agent. The right stays taken until a heartbeat shows that it is back."""
    if mark_revoked(ctx, grant_id, words):
        await send_revoke(ctx, grant_id)


def mark_revoked(ctx: Ctx, grant_id: str, words: str) -> bool:
    """The row alone, so that a suspension can write all its rows before the first call."""
    grant = ctx.state.grants.get(grant_id)
    if grant is None or grant.state != "held":
        return False
    ctx.write("revoke", words, grant_id=grant_id, robot_id=grant.robot_id)
    return True


async def send_revoke(ctx: Ctx, grant_id: str) -> None:
    """Asks the agent to give the right back. When it does not answer, its next heartbeat or hello leads to a new try."""
    robot_id = ctx.state.grants[grant_id].robot_id
    arrived, _ = await reach(ctx, ctx.agents.revoke(robot_id, grant_id), f"Revoke {grant_id} at {robot_id}")
    if arrived:
        ctx.mem.replies[_told(grant_id)] = True


def revoke_arrived(ctx: Ctx, grant_id: str) -> bool:
    return _told(grant_id) in ctx.mem.replies


def _run(grant_id: str) -> str:
    """Note: the run of the agent that got the right."""
    return f"grant_run:{grant_id}"


def _told(grant_id: str) -> str:
    """Note: the agent took the revoke."""
    return f"revoke_sent:{grant_id}"


def _listed(grant_id: str) -> str:
    """Note: a heartbeat has listed the right."""
    return f"listed:{grant_id}"


def _sent(grant_id: str) -> str:
    """Note: when the right was last sent again."""
    return f"grant_sent:{grant_id}"


def note_run(ctx: Ctx, robot_id: str, hello: dict) -> None:
    """After a restart of the Executive its notes are gone. An agent that has run since before the grant is the run that got it."""
    for grant in ctx.state.grants.values():
        if grant.robot_id == robot_id and grant.state != "back" and hello["started_at"] <= grant.given_at:
            ctx.mem.replies.setdefault(_run(grant.grant_id), hello["runtime_epoch"])


def seen_back(grant: GrantRec, heartbeat: dict, seen_held: bool, same_run: bool, sent_at: float) -> bool:
    """True when this heartbeat proves that the robot no longer has the right.

    `seen_held`: a heartbeat listed the right before, or the agent answered its revoke. A revoke that got lost proves nothing.
    `sent_at` is the time of the last call that could bring the right. The heartbeat's own time counts: it may be read late.
    """
    if not same_run or heartbeat["at"] <= grant.given_at or grant.grant_id in heartbeat["grants_held"]:
        return False
    return seen_held or heartbeat["at"] - sent_at > rules.GRANT_SETTLE_S


async def on_beat(ctx: Ctx, robot_id: str) -> None:
    """Compares the newest heartbeat of a robot with the rights it has."""
    robot = ctx.fleet.robots[robot_id]
    if robot.heartbeat is None or ctx.state.state in (None, "ended"):
        return
    for grant in [g for g in ctx.state.grants.values() if g.robot_id == robot_id]:
        grant_id = grant.grant_id
        if grant.state == "back":
            if grant_id in robot.heartbeat["grants_held"] and not revoke_arrived(ctx, grant_id):
                await send_revoke(ctx, grant_id)  # a call that was given up brought it after it was back
            continue
        if grant_id in robot.heartbeat["grants_held"]:
            ctx.mem.waits[_listed(grant_id)] = ctx.clock.mono()
            if grant.state == "held":
                await _answer_ask(ctx, grant)  # only the reply to the right was lost, so nobody has answered yet
            elif not revoke_arrived(ctx, grant_id):
                await send_revoke(ctx, grant_id)
            continue
        same_run = (ctx.mem.replies.get(_run(grant_id)) == robot.heartbeat["runtime_epoch"]
                    or grant_id in robot.hello_grants)
        sent_at = ctx.mem.replies.get(_sent(grant_id), grant.given_at)
        if seen_back(grant, robot.heartbeat, _listed(grant_id) in ctx.mem.waits or revoke_arrived(ctx, grant_id), same_run, sent_at):
            ctx.write("released", f"{grant_id} is back from {robot_id}", grant_id=grant_id, robot_id=robot_id)
            _forget(ctx, grant_id)


def _forget(ctx: Ctx, grant_id: str) -> None:
    ctx.mem.waits.pop(_listed(grant_id), None)
    ctx.mem.replies.pop(_run(grant_id), None)
    ctx.mem.replies.pop(_told(grant_id), None)
    ctx.mem.replies.pop(_sent(grant_id), None)


# ---- the lead frees a right by hand

async def on_release(ctx: Ctx, resource: str, act: dict) -> None:
    """The lead has looked: the holder cannot move any more. Code checks what it can see before it believes that."""
    grant = ctx.state.held(resource)
    if grant is None or ctx.state.state == "ended":
        raise Refused("wrong_state", "This right is free already.")
    holder = ctx.fleet.robots.get(grant.robot_id)
    drone = holder.gateway.get("drone") if holder and holder.gateway else None
    if drone and drone["landed_state"] != "on_ground":
        raise Refused("drone_in_air", f"{grant.robot_id} is not on the ground, so its right cannot be freed.")
    if resource == "motion":
        if not (ctx.fleet.latched(grant.robot_id) and _cannot_move(ctx, holder)):
            raise Refused("not_safe_to_free", f"{grant.robot_id} must be stopped and stand still before its right to move is freed.")
    else:
        attempt = ctx.state.attempts.get(grant.holder)
        for robot_id in (grant.robot_id, deck_robot(attempt.goal) if attempt else None):
            robot = ctx.fleet.robots.get(robot_id or "")
            if robot is None or not (ctx.fleet.latched(robot_id) or _rests(ctx, robot)):
                raise Refused("not_safe_to_free", f"{robot_id or 'The mule'} must be stopped or stand still before the deck is freed.")
    name, robot_id, grant_id = act["operator_name"], grant.robot_id, grant.grant_id
    await revoke(ctx, grant_id, f"{name} frees {grant_id} by hand.")
    ctx.write("released", f"{name} freed {grant_id} of {robot_id} by hand.", grant_id=grant_id, robot_id=robot_id,
              operator_name=name)
    _forget(ctx, grant_id)


def _rests(ctx: Ctx, robot: RobotNow) -> bool:
    """Its own speed was low enough for M-still-time. The agent is not asked, because it may be dead."""
    since = robot.still_mono
    return since is not None and ctx.clock.mono() - since >= ctx.margins.number("M-still-time", robot.robot_id)


def _cannot_move(ctx: Ctx, robot: RobotNow) -> bool:
    """It is seen standing still, its red button is pressed, or nothing is heard from it, as from a robot without power."""
    return _rests(ctx, robot) or robot.gateway["e_stop"] == "on" or robot.gateway["link"]["state"] == "lost"


# ---- the Composer's right during its motion tests

async def on_composer_ask(ctx: Ctx, request: dict) -> dict:
    """hive.grant/v1 for the motion tests of one robot. Never while a mission is open."""
    state = ctx.state
    if state.state not in (None, "ended"):
        if person_on_floor(state):
            raise Refused("person_on_floor", "A person is on the floor, so no robot may move.")
        raise Refused("mission_running", f"Mission {state.mission_id} is open. The motion tests wait until it has ended.")
    if state.held("motion") and ctx.clock.now() - (state.ended_at or 0.0) < ctx.margins.number("M-lease-motion"):
        raise Refused("mission_running", "The last right to move of the mission has not run out yet.")
    drop_run_out(ctx)
    if ctx.mem.composer_grant:
        raise Refused("calibration_running", f"{ctx.mem.composer_grant['robot_id']} is being tested already.")
    robot_id = request["robot_id"]
    page = {"schema": "hive.grant/v1", "grant_id": f"motion-{_next_number(ctx, 'motion')}", "resource": "motion",
            "robot_id": robot_id, "holder": f"composer:calibration:{robot_id}"}
    return await _put_composer(ctx, page)


async def on_composer_renew(ctx: Ctx, grant_id: str) -> dict:
    return await _put_composer(ctx, _composer_grant(ctx, grant_id))


async def on_composer_back(ctx: Ctx, grant_id: str) -> None:
    page = _composer_grant(ctx, grant_id)
    arrived, _ = await reach(ctx, ctx.agents.revoke(page["robot_id"], grant_id), f"Revoke {grant_id} at {page['robot_id']}")
    if arrived:
        ctx.mem.composer_grant = None  # else it counts until its end, because the robot may still use it


def _composer_grant(ctx: Ctx, grant_id: str) -> dict:
    drop_run_out(ctx)
    page = ctx.mem.composer_grant
    if page is None or page["grant_id"] != grant_id:
        raise NotFound(f"The Composer does not hold {grant_id}.")
    return page


async def _put_composer(ctx: Ctx, page: dict) -> dict:
    page = page | {"expires_mono_s": ctx.clock.mono() + ctx.margins.number("M-lease-motion")}
    arrived, _ = await reach(ctx, ctx.agents.put_grant(page["robot_id"], page), f"{page['grant_id']} to {page['robot_id']}")
    if not arrived:
        raise Refused("robot_not_ready", f"The agent of {page['robot_id']} does not answer.")
    ctx.mem.composer_grant = page
    return page


def drop_run_out(ctx: Ctx) -> None:
    """The Composer's right ends by itself when nobody renews it."""
    page = ctx.mem.composer_grant
    if page and ctx.clock.mono() >= page["expires_mono_s"]:
        log.info("%s of the Composer ran out.", page["grant_id"])
        ctx.mem.composer_grant = None


# ---- renewing

class Renewer:
    """Sends the right to move again before it runs out. A task of its own, so that a slow step cannot stop a robot.

    The engine calls `tick` every `every_s` seconds. It writes no row. Of the state it changes only the end of the right.
    """

    def __init__(self, ctx: Ctx) -> None:
        self.ctx = ctx
        self.every_s = ctx.margins.number("M-lease-motion") / 3

    async def tick(self) -> None:
        ctx = self.ctx
        grant = ctx.state.held("motion")
        if grant is None or not self._may_go_on(grant):
            return
        page = {"schema": "hive.grant/v1", "grant_id": grant.grant_id, "resource": "motion", "robot_id": grant.robot_id,
                "holder": grant.holder, "expires_mono_s": ctx.clock.mono() + ctx.margins.number("M-lease-motion")}
        ctx.mem.replies[_sent(grant.grant_id)] = ctx.clock.now()
        arrived, _ = await reach(ctx, ctx.agents.put_grant(grant.robot_id, page), f"Renew {grant.grant_id}")
        now = ctx.state.grants.get(grant.grant_id)
        if arrived and now:
            now.expires_mono_s = page["expires_mono_s"]  # what the robot has now; the log keeps the first end
            if now.state != "held":
                await send_revoke(ctx, grant.grant_id)  # it was taken back while this call was on its way, and may have come later

    def _may_go_on(self, grant: GrantRec) -> bool:
        from . import aside  # it imports this module

        ctx = self.ctx
        if aside.is_for_aside(grant):
            return grant.state == "held" and aside.may_step(ctx.state, ctx.fleet, ctx.margins, ctx.clock.mono(), grant.robot_id)
        attempt = ctx.state.attempts.get(grant.holder)  # a holder that is over gives the right back and needs no later end
        return (grant.state == "held" and attempt is not None and attempt.state in LIVE_ATTEMPT_STATES
                and flow.watched(ctx.state, ctx.fleet, ctx.mem, attempt.task_id) and not ctx.fleet.latched(grant.robot_id)
                and not ctx.state.agents_suspended and (ctx.state.state not in (None, "ending", "ended")
                                                        or attempt.task_id == flow.final_landing(ctx.state, ctx.mem)))
