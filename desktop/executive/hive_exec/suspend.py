"""Suspends the mission: a row first, then every robot that can be reached is told to hold, and its goal is taken back.

A robot that cannot be reached gets all of this at its next hello. Nothing here waits longer than M-cancel-answer.
"""

import asyncio
import logging

from hive_common import pages

from . import flow, leases
from .ctx import Ctx
from .types import AttemptRec, RobotNow

log = logging.getLogger(__name__)

NOT_OPEN = (None, "suspended", "ending", "ended")
WORDS_MAX = 300  # hive.log_event/v1, words

TELL_AGENTS = "tell_agents"  # note in mem.waits: the rows of a STOP ALL are written, the agents are not told yet

_SAID = {
    "stop_all": "STOP ALL{by}.",
    "robot_stop": "{robot} was stopped in the app{by}.",
    "physical_stop": "The red button of {robot} is pressed.",
    "safety_stop": "{robot} stopped by itself.",
    "manual": "{person} drives {robot} by hand.",
    "app_gone": "No app is open, so nobody can watch the robots.",
    "link_lost": "The Wi-Fi link to {robot} is lost.",
    "gateway_down": "The gateway of {robot} is gone.",
    "agent_down": "The agent of {robot} is gone.",
    "agent_silent": "The agent of {robot} is silent.",
    "model_outage": "The model of {robot} does not answer.",
    "executive_restart": "The Executive restarted.",
    "person_step": "A person cannot do a step.",
    "lead_hold": "{person} holds the mission.",
    "failure": "{robot} failed.",
}
_SAID_WITHOUT_ROBOT = {"model_outage": "The planner model does not answer.", "failure": "The Executive found a fault in its own work."}


def words_for(cause: str, robot_id: str | None, operator_name: str | None) -> str:
    """One or two sentences for the row and for the app. The list of causes is executive:suspend_cause."""
    return f"{_what_happened(cause, robot_id, operator_name)} The mission is suspended."


def _what_happened(cause: str, robot_id: str | None, operator_name: str | None) -> str:
    said, person = _SAID[cause], operator_name or "A person"
    if robot_id is None:
        said = _SAID_WITHOUT_ROBOT.get(cause, said)
    elif robot_id.startswith("drone-") and cause == "physical_stop":
        said = "The kill switch of {robot} is on."
    elif robot_id.startswith("drone-") and cause == "manual":
        said, person = "{person} flies {robot} by hand.", operator_name or "The safety pilot"
    return said.format(robot=robot_id or "one robot", person=person, by=f" by {operator_name}" if operator_name else "")


async def suspend(ctx: Ctx, cause: str, *, robot_id: str | None = None, attempt_id: str | None = None, act: dict | None = None,
                  words: str | None = None) -> None:
    """Does nothing when no mission is open, or it is suspended, ending or ended."""
    if await write_rows(ctx, cause, robot_id=robot_id, attempt_id=attempt_id, act=act, words=words):
        await tell_agents(ctx)


async def write_rows(ctx: Ctx, cause: str, *, robot_id: str | None = None, attempt_id: str | None = None, act: dict | None = None,
                     words: str | None = None) -> bool:
    """The part of a suspension that needs no agent: jobs dropped, rows written, robots stopped. False: nothing to suspend."""
    state = ctx.state
    if state.state in NOT_OPEN:
        return False
    _drop_jobs(ctx)
    name = (act or {}).get("operator_name")
    fields = {"cause": cause, "robot_id": robot_id, "attempt_id": attempt_id, "operator_name": name}
    if cause == "stop_all":
        del fields["robot_id"]  # it stops every robot, so it belongs to none
    if cause == "manual" and robot_id and state.live_attempt(robot_id):
        ctx.mem.waits[manual_wait(robot_id)] = ctx.clock.mono()  # its agent ends the attempt itself
    ctx.write("suspended", (words or words_for(cause, robot_id, name))[:WORDS_MAX],
              **{key: value for key, value in fields.items() if value})
    for other in ctx.fleet.robots.values():
        if other.robot_id != robot_id and ctx.fleet.latched(other.robot_id):
            stop_seen(ctx, other)
    if cause == "app_gone":
        await stop_robots(ctx, sorted(ctx.fleet.robots), "app_gone")  # flowchart safety.app-gone, step 5: every gateway
    elif robot_id and came_down(ctx, robot_id):
        await stop_others(ctx, robot_id)
    return True


async def tell_agents(ctx: Ctx) -> None:
    ctx.mem.waits.pop(TELL_AGENTS, None)
    from . import dispatch

    wanted = flow.wanted_session(ctx.state, ctx.mem)
    late = [robot.robot_id for robot in _reachable(ctx) if robot.session_sent != wanted]
    await asyncio.gather(*(_in_time(ctx, dispatch.send_session(ctx, robot_id)) for robot_id in late))
    await clean_up(ctx)


def manual_wait(robot_id: str) -> str:
    """Name of the note in mem.waits: a person drives this robot, and its agent is about to end the attempt itself."""
    return f"manual:{robot_id}"


def latch_note(robot_id: str) -> str:
    """Name of the note in mem.waits: a row has already said that this robot is latched."""
    return f"latched:{robot_id}"


def stop_seen(ctx: Ctx, robot: RobotNow) -> None:
    """One row for each latch of a robot that did not suspend the mission itself."""
    if latch_note(robot.robot_id) in ctx.mem.waits:
        return
    ctx.mem.waits[latch_note(robot.robot_id)] = ctx.clock.mono()
    too = " too" if ctx.state.state == "suspended" else ""  # a drone whose battery is changed stands alone
    ctx.write("stop_seen", f"{robot.robot_id} is stopped{too}.", cause=latch_cause(robot.gateway), robot_id=robot.robot_id)


def latch_cause(gateway: dict | None) -> str | None:
    """The suspend cause for the latch of a gateway: list executive:suspend_cause, latch_causes. None: not latched."""
    if not gateway or not gateway["latched"]:
        return None
    causes = pages.values("executive:suspend_cause")
    return next((c for c in causes if gateway.get("cause") in pages.entry("executive:suspend_cause", c)["latch_causes"]), "safety_stop")


def came_down(ctx: Ctx, robot_id: str) -> bool:
    """Only the drone's own gateway says so. The same cause at a ground robot is the stop that this module sent."""
    robot = ctx.fleet.robots.get(robot_id)
    return bool(robot and robot.gateway and "drone" in robot.gateway and robot.gateway.get("cause") == "drone_down")


async def stop_others(ctx: Ctx, robot_id: str) -> None:
    """A drone lies somewhere on the floor, so the others must not drive into it."""
    await stop_robots(ctx, [other for other in ctx.fleet.robots if other != robot_id], "drone_down")


async def stop_robots(ctx: Ctx, robot_ids: list[str], cause: str) -> None:
    async def stop(robot_id: str) -> None:
        request = {"schema": "hive.stop_request/v1", "stop_id": ctx.ids.short("stop"), "cause": cause}
        await _in_time(ctx, ctx.gateways.stop_robot(robot_id, request))

    await asyncio.gather(*(stop(robot_id) for robot_id in robot_ids))


def _drop_jobs(ctx: Ctx) -> None:
    ctx.mem.planner_gen += 1
    ctx.mem.planner_busy, ctx.mem.planning_for = False, None
    ctx.drop_job("planner")
    ctx.mem.waits.pop("arena", None)  # after Resume the floor gets its full time again (dispatch.check_arena)
    for attempt in ctx.state.attempts.values():
        if attempt.hand_up:
            ctx.drop_job(f"handup:{attempt.attempt_id}")


def _reachable(ctx: Ctx) -> list[RobotNow]:
    return [robot for robot in ctx.fleet.robots.values() if robot.stream_open and robot.runtime_epoch is not None]


async def _in_time(ctx: Ctx, call) -> None:
    await leases.reach(ctx, call, "Suspend")


# ---- taking back goals and rights

async def clean_up(ctx: Ctx, robot_id: str | None = None) -> None:
    """Cancels, revokes and the session for one robot, or for every robot that can be reached.

    It may be called again at any time: what an agent has taken once is not sent twice. The right to the deck stays,
    because a box may still hang over it. The landing that a mission waits for at its end goes on too.
    """
    if ctx.state.state in (None, "ended"):
        return
    if robot_id:
        ctx.mem.waits.pop(manual_wait(robot_id), None)
        robots = [ctx.fleet.robots[robot_id]]
        if robots[0].session_sent is None:
            from . import dispatch

            await _in_time(ctx, dispatch.send_session(ctx, robot_id))
    else:
        robots = [robot for robot in _reachable(ctx) if manual_wait(robot.robot_id) not in ctx.mem.waits]
    if ctx.state.suspend_cause == "executive_restart":
        await asyncio.gather(*(_compare_live(ctx, robot.robot_id) for robot in robots))
    work = [(robot, _open_grants(ctx, robot.robot_id), _live(ctx, robot.robot_id)) for robot in robots]
    for robot, grants, attempts in work:
        for attempt in attempts:
            _write_cancel(ctx, attempt)
        for grant_id in grants:
            leases.mark_revoked(ctx, grant_id, f"{grant_id} is taken back from {robot.robot_id}: the mission is suspended.")
    await asyncio.gather(*(_clean_robot(ctx, grants, [a.attempt_id for a in attempts]) for _, grants, attempts in work))


def still_lands(ctx: Ctx, attempt_id: str) -> bool:
    """The attempt brings the drone down at the end of the mission, so nobody takes it back."""
    attempt = ctx.state.attempts.get(attempt_id)
    return attempt is not None and attempt.task_id == flow.final_landing(ctx.state, ctx.mem) == flow.landing_of(ctx.state, attempt.robot_id)


def _open_grants(ctx: Ctx, robot_id: str) -> list[str]:
    return [grant.grant_id for grant in ctx.state.grants.values()
            if grant.robot_id == robot_id and not still_lands(ctx, grant.holder) and grant.resource == "motion" and grant.state != "back"
            and not leases.revoke_arrived(ctx, grant.grant_id)]


def _live(ctx: Ctx, robot_id: str) -> list[AttemptRec]:
    return [a for a in ctx.state.attempts.values() if a.robot_id == robot_id and not was_told(ctx, a.attempt_id) and not still_lands(ctx, a.attempt_id)
            and a.state in ("submitted", "working", "input_required", "unknown")]


def _told(attempt_id: str) -> str:
    """Note: the agent has answered the cancel of this attempt, or it does not know the attempt."""
    return f"told:{attempt_id}"


def was_told(ctx: Ctx, attempt_id: str) -> bool:
    return _told(attempt_id) in ctx.mem.replies


def note_told(ctx: Ctx, attempt_id: str) -> None:
    ctx.mem.replies[_told(attempt_id)] = True


def forget_told(ctx: Ctx, attempt_id: str) -> None:
    ctx.mem.replies.pop(_told(attempt_id), None)


def cancel_note(attempt_id: str) -> str:
    """Name of the note in mem.replies: the one cancel of this attempt."""
    return f"cancel:{attempt_id}"


def cancel_page(ctx: Ctx, attempt_id: str, words: str) -> dict:
    """The cancel of an attempt. It has one id for good, so an agent that gets it twice takes it once."""
    note = cancel_note(attempt_id)
    if note not in ctx.mem.replies:
        ctx.mem.replies[note] = pages.check({"schema": "hive.cancel/v1", "cancel_id": ctx.ids.short("can"), "attempt_id": attempt_id,
                                             "words": words})
    return ctx.mem.replies[note]


async def send_cancel(ctx: Ctx, attempt_id: str) -> None:
    """When the agent does not answer, the tick sends the cancel again."""
    robot_id = ctx.state.attempts[attempt_id].robot_id
    arrived, answer = await leases.reach(ctx, ctx.agents.cancel(robot_id, ctx.mem.replies[cancel_note(attempt_id)]), f"Cancel {attempt_id}")
    if not arrived:
        return  # its rights count as held until the agent is back; Resume makes the attempt unknown
    note_told(ctx, attempt_id)
    if answer["result"] == "already_terminal":
        await read_attempt(ctx, robot_id, attempt_id)


def _write_cancel(ctx: Ctx, attempt: AttemptRec) -> None:
    """The row is written once, also when the message has to be sent again."""
    words = "The mission ends."
    if ctx.state.agents_suspended and ctx.state.suspend_cause:
        why = _what_happened(ctx.state.suspend_cause, ctx.state.suspend_robot_id, None)
        words = f"The mission is suspended: {why if why.startswith('STOP ALL') else why[0].lower() + why[1:]}"
    page = cancel_page(ctx, attempt.attempt_id, words)
    if not attempt.cancel_asked:
        ctx.write("cancel_intent", words, message=page, attempt_id=attempt.attempt_id, task_id=attempt.task_id, robot_id=attempt.robot_id)


async def _clean_robot(ctx: Ctx, grants: list[str], attempt_ids: list[str]) -> None:
    """Revoke before cancel: the robot must not move any more while its agent still works out how to stop.

    After a restart of the Executive the cancel goes first (lines 289 to 291 of the case executive-restart): the
    agent held the attempt alone meanwhile, and its answer says how the attempt stands.
    """
    cancel_first = ctx.state.suspend_cause == "executive_restart"
    for attempt_id in attempt_ids if cancel_first else []:
        await send_cancel(ctx, attempt_id)
    for grant_id in grants:
        await leases.send_revoke(ctx, grant_id)
    for attempt_id in [] if cancel_first else attempt_ids:
        await send_cancel(ctx, attempt_id)


async def read_attempt(ctx: Ctx, robot_id: str, attempt_id: str) -> None:
    """Asks the agent once how the attempt ended and takes the answer like any other status and proof."""
    from . import track

    arrived, answer = await leases.reach(ctx, ctx.agents.get_attempt(robot_id, attempt_id), f"Read {attempt_id}")
    status, proof = answer if arrived else (None, None)
    if proof:
        await track.on_proof(ctx, robot_id, proof)  # first: a completed attempt without its proof counts as failed
    if status:
        await track.on_status(ctx, robot_id, status)
    if proof:
        await track.on_proof(ctx, robot_id, proof)  # an attempt whose state was unknown takes its proof only now


async def _compare_live(ctx: Ctx, robot_id: str) -> None:
    """After a restart of the Executive an attempt may have ended while nobody listened."""
    arrived, live = await leases.reach(ctx, ctx.agents.live_attempts(robot_id, ctx.state.mission_id), f"Live attempts of {robot_id}")
    if not arrived:
        return
    listed = {status["attempt_id"] for status in live}
    for attempt in [a for a in ctx.state.attempts.values() if a.robot_id == robot_id and a.state == "unknown"]:
        if attempt.attempt_id not in listed:
            note_told(ctx, attempt.attempt_id)  # it is over, so there is nothing to cancel
            await read_attempt(ctx, robot_id, attempt.attempt_id)

