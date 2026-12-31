"""Takes what the robots, their gateways, the Composer and the app report, and notices when the mission must stop.

Each message is taken once. A robot that a person is about to place or give a new battery may be silent, latched or gone.
"""

import logging
from dataclasses import replace

from . import aside, choose, flow, leases, proof, recovery, resume, rules, shapes, suspend, worldq
from .ctx import Ctx
from .errors import WorldDown
from .types import LIVE_ATTEMPT_STATES, AttemptRec, MissionView, RobotNow

log = logging.getLogger(__name__)

WORDS_MAX = 300  # hive.log_event/v1, words
BY_HAND = ("manual", "pilot")  # list gateway:control_mode

_CAUSE_OF_REASON = {"MODEL_OUTAGE": "model_outage", "LINK_LOST": "link_lost", "MANUAL_OVERRIDE": "manual",
                    "SAFETY_STOP": "safety_stop", "NO_SAFE_STATE": "safety_stop"}
_SAID = {
    "submitted": "{robot} has the goal of {task}.", "working": "{robot} works on {task}.",
    "input_required": "{robot} asks something about {task}.", "completed": "{robot} says that {task} is done.",
    "failed": "{robot} could not do {task}. {means}", "rejected": "{robot} does not take {task}. {means}",
    "canceled": "{robot} stopped {task}.",
}


# ---- what the agents send

async def on_hello(ctx: Ctx, robot_id: str, hello: dict) -> None:
    """The agent connected. Another runtime_epoch means that its program started anew and knows nothing of its goal."""
    robot, state = _robot(ctx, robot_id), ctx.state
    is_new = robot.runtime_epoch not in (None, hello["runtime_epoch"])
    robot.runtime_epoch, robot.hello_grants = hello["runtime_epoch"], frozenset(hello["grants_held"])
    robot.stream_open, robot.stream_lost_mono, robot.session_sent = True, None, None
    leases.note_run(ctx, robot_id, hello)
    if is_new or robot.heartbeat is None:
        robot.heartbeat, robot.heartbeat_mono = None, ctx.clock.mono()
    if state.state == "ending" or state.agents_suspended:  # also for a new run: nothing can be suspended twice
        await suspend.clean_up(ctx, robot_id)
        for attempt in [a for a in state.attempts.values() if a.robot_id == robot_id and a.state == "unknown"]:
            if suspend.still_lands(ctx, attempt.attempt_id):  # it goes on over a restart of the Executive, or it ended meanwhile
                await suspend.read_attempt(ctx, robot_id, attempt.attempt_id)
    elif is_new and _watched(ctx, robot_id) and (state.live_attempt(robot_id) or _holds_right(state, robot_id)):
        await suspend.suspend(ctx, "agent_down", robot_id=robot_id, words=f"The agent of {robot_id} started anew. The mission is suspended.")
    planned = {p["robot_id"]: p["package_hash"] for p in state.plan["versions"]["packages"]} if state.plan else {}
    if state.state == "executing" and planned.get(robot_id, hello["package_hash"]) != hello["package_hash"]:
        _recovery(ctx, "package_mismatch", recovery.question(f"{robot_id} runs another version of its package than the approved plan."),
                  robot_id=robot_id)


async def on_status(ctx: Ctx, robot_id: str, status: dict) -> None:
    attempt = ctx.state.attempts.get(status["attempt_id"])
    if attempt is None or attempt.robot_id != robot_id:
        log.warning("%s sent a status of %s, which it does not have.", robot_id, status["attempt_id"])
        return
    if attempt.state not in LIVE_ATTEMPT_STATES or _known_already(attempt, status):
        return
    reason, state = status.get("reason"), status["state"]
    means = recovery.classify(reason)["means"] if reason else ""
    words = status.get("words") or _SAID[state].format(robot=robot_id, task=attempt.task_id, means=means).strip()
    ctx.write("agent_event", words[:WORDS_MAX], message=status, attempt_id=attempt.attempt_id, task_id=attempt.task_id, robot_id=robot_id,
              **({"reason": reason} if reason else {}))
    if state in LIVE_ATTEMPT_STATES:
        return
    if reason == "stale_session":
        _robot(ctx, robot_id).session_sent = None  # the session goes out again before the second attempt
    if suspend.manual_wait(robot_id) in ctx.mem.waits:
        await suspend.clean_up(ctx, robot_id)
    elif state in ("failed", "rejected") and ctx.state.state not in suspend.NOT_OPEN:
        await after_failure(ctx, attempt, reason)


def _known_already(attempt: AttemptRec, status: dict) -> bool:
    """After a new connection the agent sends some statuses again. The end of an attempt always counts."""
    if not attempt.receipt or status["state"] not in LIVE_ATTEMPT_STATES:
        return False
    return status["at"] < attempt.state_at or (status["at"], status["state"]) == (attempt.state_at, attempt.state)


async def after_failure(ctx: Ctx, attempt: AttemptRec, reason: str | None) -> None:
    """A robot or a program that is not well suspends the mission at once. Every other failure is the flow's work."""
    robot_id, attempt_id = attempt.robot_id, attempt.attempt_id
    if reason in _CAUSE_OF_REASON:
        cause = _CAUSE_OF_REASON[reason]
        if cause == "safety_stop":
            cause = suspend.latch_cause(_robot(ctx, robot_id).gateway) or cause
        await suspend.suspend(ctx, cause, robot_id=robot_id, attempt_id=attempt_id)
        return
    from . import intake

    entry = recovery.classify(reason) if reason else None
    if entry is None or entry["class"] not in ("robot_health", "hive_fault") or ctx.state.tasks[attempt.task_id].state == "waiting":
        return  # waiting: the first stale_session only sends the task again
    words = f"{robot_id} could not do {attempt.task_id}: {entry['means']}"
    _recovery(ctx, reason, words, robot_id=robot_id, task_id=attempt.task_id, attempt_id=attempt_id,
              **intake.looks(ctx.state, ctx.state.tasks[attempt.task_id]))
    await suspend.suspend(ctx, "failure", robot_id=robot_id, attempt_id=attempt_id)


async def on_proof(ctx: Ctx, robot_id: str, proof_: dict) -> None:
    attempt = ctx.state.attempts.get(proof_["attempt_id"])
    if attempt is None or attempt.robot_id != robot_id or attempt.state == "unknown" or attempt.agent_proof == proof_:
        return
    task = ctx.state.tasks[attempt.task_id].task
    ctx.write("proof", proof.words_of(task, proof_)[:WORDS_MAX], message=proof_, attempt_id=attempt.attempt_id, task_id=attempt.task_id,
              robot_id=robot_id)


async def on_beat(ctx: Ctx, robot_id: str, heartbeat: dict) -> None:
    robot = _robot(ctx, robot_id)
    robot.heartbeat, robot.heartbeat_mono = heartbeat, ctx.clock.mono()
    await leases.on_beat(ctx, robot_id)
    await aside.on_beat(ctx, robot_id)
    for check in heartbeat.get("model_checks", []):
        _note_model(ctx, robot_id, check)
    if heartbeat["yield_state"] == "stuck" and ctx.state.state in ("executing", "recovering"):
        attempt = ctx.state.live_attempt(robot_id) or ctx.state.live_attempt()
        if attempt and not attempt.cancel_asked:
            from . import dispatch

            await dispatch.cancel_attempt(ctx, attempt.attempt_id, f"{robot_id} is stuck: two moves did not clear the way.",
                                          reason="PATH_BLOCKED")
    if ctx.state.suspend_cause == "executive_restart" and not flow.motion_open(ctx.state):
        await _where_is_the_box(ctx)


def _note_model(ctx: Ctx, robot_id: str, check: dict) -> None:
    """One row when the agent's model changed under it. The first check seen only sets what "changed" is measured from."""
    key, seen = (robot_id, check["job"]), check.get("version_seen") or check["model_id"]
    before = ctx.mem.model_versions.get(key)
    ctx.mem.model_versions[key] = seen
    if before in (None, seen) or ctx.state.state in (None, "ended"):
        return
    slot = ctx.slots.slot(check["job"], robot_id)
    if slot is None:
        log.info("%s now uses %s for %s, which has no slot.", robot_id, seen, check["job"])
        return
    result = "passed its check" if check["passed"] else "did not pass its check"
    ctx.write("model_checked", f"The model of {robot_id} changed from {before} to {seen} and {result}."[:WORDS_MAX],
              message=slot | {"last_check": check}, robot_id=robot_id)


async def _where_is_the_box(ctx: Ctx) -> None:
    """After a restart of the Executive: asks once whether the box is still on the deck, so that the answer waits for the lead."""
    deck, note = resume.box_on_deck(ctx.state), "box_after_restart"
    if deck is None or note in ctx.mem.waits:
        return
    ctx.mem.waits[note] = ctx.clock.mono()
    try:
        found = await worldq.relations(ctx.world, ctx.state.target, ctx.margins.number("M-age-relation"), "on", deck)
    except WorldDown as error:
        log.warning("Where the box is stays open until Resume: %s", error)
        return
    log.info("%s is %s on %s.", ctx.state.target, "still" if found else "not seen", deck)


async def on_stream(ctx: Ctx, robot_id: str, is_open: bool) -> None:
    robot = _robot(ctx, robot_id)
    robot.stream_open = is_open
    if is_open:
        robot.stream_lost_mono = None
        if robot.heartbeat is None:
            robot.heartbeat_mono = ctx.clock.mono()  # its silence counts from now
    elif robot.stream_lost_mono is None:
        robot.stream_lost_mono = ctx.clock.mono()


# ---- what the gateways send

def cause_of(gateway: dict, before: dict | None) -> str | None:
    """The suspend cause of what is new in this feed: a lost link, a latch, or a person who drives. None: nothing is new."""
    if gateway["link"]["state"] == "lost" and (before is None or before["link"]["state"] != "lost"):
        return "link_lost"
    if gateway["latched"] and not (before and before["latched"]):
        return suspend.latch_cause(gateway)
    if gateway["mode"] in BY_HAND and (before is None or before["mode"] not in BY_HAND):
        return "manual"
    return None


async def on_gateway(ctx: Ctx, robot_id: str, state: dict) -> None:
    robot, mono, waits = _robot(ctx, robot_id), ctx.clock.mono(), ctx.mem.waits
    before = robot.gateway
    robot.gateway, robot.gateway_mono = state, mono
    waits.pop(_feed(robot_id), None)
    robot.still_mono = (robot.still_mono if robot.still_mono is not None else mono) if _is_slow(ctx, robot) else None
    if not state["latched"]:
        waits.pop(suspend.latch_note(robot_id), None)
    if ctx.state.state in (None, "ended"):
        return
    if before and before["latched"] and not state["latched"]:
        _by_person(ctx, "rearm_seen", robot_id, state.get("rearmed_by"), "{name} re-armed {robot}.", "{robot} was re-armed.")
    if before and before["mode"] in BY_HAND and state["mode"] == "agent":
        _by_person(ctx, "handed_back", robot_id, state.get("mode_by"), "{name} handed {robot} back.", "{robot} was handed back.")
    cause = cause_of(state, before)
    if cause and (cause == "stop_all" or _watched(ctx, robot_id)) and _may_suspend(ctx.state):
        await _suspend_by(ctx, robot, cause)
    elif state["latched"] and not (before and before["latched"]):
        if (ctx.state.suspend_robot_id, ctx.state.suspend_cause) == (robot_id, cause):
            waits.setdefault(suspend.latch_note(robot_id), mono)  # the row of the suspension has said it
        suspend.stop_seen(ctx, robot)
        if suspend.came_down(ctx, robot_id):
            await suspend.stop_others(ctx, robot_id)
    if suspend.TELL_AGENTS in waits and _all_latched(ctx):
        await suspend.tell_agents(ctx)


async def _suspend_by(ctx: Ctx, robot: RobotNow, cause: str) -> None:
    if robot.gateway["latched"]:
        ctx.mem.waits[suspend.latch_note(robot.robot_id)] = ctx.clock.mono()
    if cause != "stop_all":
        await suspend.suspend(ctx, cause, robot_id=robot.robot_id)
    elif await suspend.write_rows(ctx, cause, robot_id=robot.robot_id):
        # The latches of one STOP ALL come within one moment. The robots stand already, so the agents hear of it after the last.
        ctx.mem.waits[suspend.TELL_AGENTS] = ctx.clock.mono()


def _all_latched(ctx: Ctx) -> bool:
    return all(ctx.fleet.latched(robot.robot_id) for robot in ctx.fleet.robots.values()
               if robot.gateway and _feed(robot.robot_id) not in ctx.mem.waits)


def _is_slow(ctx: Ctx, robot: RobotNow) -> bool:
    measured = robot.gateway.get("measured", {})
    if "v_mps" not in measured or "w_radps" not in measured:
        return False
    return (abs(measured["v_mps"]) <= ctx.margins.number("M-still", robot.robot_id)
            and abs(measured["w_radps"]) <= ctx.margins.number("M-still-yaw", robot.robot_id))


def _by_person(ctx: Ctx, event: str, robot_id: str, name: str | None, words: str, words_without: str) -> None:
    """Both rows must name a person; a gateway may leave the name out."""
    said = words.format(name=name, robot=robot_id) if name else words_without.format(robot=robot_id)
    ctx.write(event, said[:WORDS_MAX], robot_id=robot_id, operator_name=(name or "unknown")[:60])


async def on_gateway_stream(ctx: Ctx, robot_id: str, is_open: bool) -> None:
    if is_open:
        ctx.mem.waits.pop(_feed(robot_id), None)
    else:
        ctx.mem.waits.setdefault(_feed(robot_id), ctx.clock.mono())


def _feed(robot_id: str) -> str:
    """Name of the note in mem.waits: since when the feed of this gateway is closed."""
    return f"feed:{robot_id}"


# ---- the Composer and the app

async def on_record(ctx: Ctx, record: dict) -> None:
    """Keeps the new record of a robot and tests the rest of the plan with it.

    While an attempt or a person step runs, the test waits for its end. Nothing new starts before the test (flow.py).
    """
    robot = _robot(ctx, record["robot_id"])
    is_new = robot.package is None or robot.record is None or robot.record["version"] != record["version"]
    robot.record = record
    if is_new:
        robot.package = None  # the package of the version before says nothing about this one; the tick asks until it is here
        try:
            robot.package = await ctx.composer.package(robot.robot_id, record["version"])
        except OSError as error:
            log.warning("No package of %s yet: %s", robot.robot_id, error)
    await _check_skills(ctx, robot.robot_id)


async def _fetch_late(ctx: Ctx) -> None:
    """The packages that did not come with their record. A Composer whose stream is closed is not asked."""
    for robot_id, robot in list(ctx.fleet.robots.items()):
        if robot.record is None or robot.package is not None or not ctx.fleet.composer_ok:
            continue
        try:
            robot.package = await ctx.composer.package(robot_id, robot.record["version"])
        except OSError:
            continue  # on_record has logged it
        await _check_skills(ctx, robot_id)


def _changed(robot_id: str) -> str:
    """Name of the note in mem.waits: the record of this robot changed while an attempt or a person step was running."""
    return f"record:{robot_id}"


def _still_running(ctx: Ctx) -> bool:
    """Whether an attempt has not come to its end yet, or a person step still waits for its proof."""
    return (any(flow.is_live(ctx.fleet, attempt) for attempt in ctx.state.attempts.values())
            or any(rec.state == "running" and rec.task["kind"] == "person" for rec in ctx.state.tasks.values()))


async def _check_skills(ctx: Ctx, robot_id: str) -> None:
    """A waiting task that its robot may no longer do stops the plan now, not only when the task is due."""
    from . import intake

    note = _changed(robot_id)
    ctx.mem.waits.pop(note, None)
    if ctx.state.state != "executing" or ctx.fleet.robots[robot_id].package is None:
        return
    if _still_running(ctx):
        ctx.mem.waits[note] = ctx.clock.mono()
        return
    able = {card.robot_id: card for card in intake.live_cards(ctx.fleet)}
    for task_id, rec in ctx.state.tasks.items():
        shape = shapes.shape_of(rec.task)
        if rec.state != "waiting" or shape is None or rec.task["robot_id"] != robot_id:
            continue
        if robot_id in able and choose.cannot(shape, able[robot_id]) is None:
            continue
        other = any(choose.cannot(shape, card) is None for name, card in able.items() if name != robot_id)
        why = " ".join(off["says"] for off in ctx.fleet.robots[robot_id].record.get("paused", []) if off["skill"] in choose.skills(shape))
        outcome = recovery.decide(ctx.state, replace(rec, reason="SKILL_PAUSED"), None, other, why)
        if other:
            try:
                await intake.ask_planner(ctx, recovery=(outcome.klass, outcome.reason, outcome.words))
            except WorldDown as error:
                log.warning("The new plan for %s waits: %s", task_id, error)
                ctx.mem.waits[note] = ctx.clock.mono()
                return
            ctx.mem.planning_for = task_id
        else:
            _recovery(ctx, outcome.reason, outcome.words, robot_id=robot_id, task_id=task_id)
        return


async def on_app_streams(ctx: Ctx, count: int) -> None:
    if count == 0 and ctx.fleet.app_streams > 0:
        ctx.fleet.app_gone_mono = ctx.clock.mono()
    elif count > 0:
        ctx.fleet.app_gone_mono = None
    ctx.fleet.app_streams = count


# ---- time limits

async def on_tick(ctx: Ctx) -> None:
    """Every time limit. The first that is passed suspends; the others then find the mission suspended."""
    mono, number, waits = ctx.clock.mono(), ctx.margins.number, ctx.mem.waits
    leases.drop_run_out(ctx)
    if suspend.TELL_AGENTS in waits:
        await suspend.tell_agents(ctx)
    for robot_id, robot in list(ctx.fleet.robots.items()):
        if mono - waits.get(_feed(robot_id), mono) >= number("M-reconnect"):
            robot.gateway = robot.still_mono = None
            if _watched(ctx, robot_id) and _may_suspend(ctx.state):
                await suspend.suspend(ctx, "gateway_down", robot_id=robot_id)
        cause = _agent_gone(ctx, robot)
        if cause and _watched(ctx, robot_id) and _may_suspend(ctx.state):
            await suspend.suspend(ctx, cause, robot_id=robot_id)
        if mono - waits.get(suspend.manual_wait(robot_id), mono) >= number("M-cancel-answer"):
            await suspend.clean_up(ctx, robot_id)
    gone = ctx.fleet.app_gone_mono if ctx.fleet.app_streams == 0 else None
    if gone is not None and mono - gone >= number("M-app-gone") and ctx.state.state in ("executing", "recovering"):
        await suspend.suspend(ctx, "app_gone")
    await _fetch_late(ctx)
    for robot_id in [name for name in ctx.fleet.robots if _changed(name) in waits]:
        await _check_skills(ctx, robot_id)
    _log_slow(ctx)
    await _renew_claims(ctx)


def _agent_gone(ctx: Ctx, robot: RobotNow) -> str | None:
    mono, silent_s = ctx.clock.mono(), ctx.margins.number("M-agent-silent", robot.robot_id)
    if robot.stream_open:
        return "agent_silent" if mono - robot.heartbeat_mono >= silent_s else None
    if robot.stream_lost_mono is None:
        return None
    # On a weak link the gateway decides within this time whether the link is lost; the agent is not to blame for that.
    weak = robot.gateway and robot.gateway["link"]["state"] == "amber"
    return "agent_down" if mono - robot.stream_lost_mono >= (silent_s if weak else ctx.margins.number("M-reconnect")) else None


def _log_slow(ctx: Ctx) -> None:
    """No stop: the agent has limits of its own."""
    for attempt in ctx.state.attempts.values():
        note = f"slow:{attempt.attempt_id}"
        if attempt.state == "working" and note not in ctx.mem.waits and ctx.clock.now() - attempt.state_at > attempt.goal["slow_after_s"]:
            ctx.mem.waits[note] = ctx.clock.mono()
            log.info("%s takes longer than %s s.", attempt.attempt_id, attempt.goal["slow_after_s"])


async def _renew_claims(ctx: Ctx) -> None:
    """A path or a spot in shared perception runs out by itself, so it is written again at half its life."""
    for task_id, plan in list(ctx.mem.claims.items()):
        rec = ctx.state.tasks.get(task_id)
        attempt = ctx.state.attempts.get(rec.attempt_id or "") if rec else None
        life_s = rules.LOOK_VALID_S if plan["kind"] == "look_spot" else rules.PATH_VALID_S
        if attempt is None or attempt.state not in LIVE_ATTEMPT_STATES or plan["valid_until_mono_s"] - ctx.clock.mono() > life_s / 2:
            continue
        longer = plan | {"valid_until_mono_s": ctx.clock.mono() + life_s}
        try:
            reply = await worldq.write_plans(ctx.world, [longer])
        except WorldDown as error:
            log.warning("The claim of %s is not renewed: %s", task_id, error)
            return
        if reply["answer"]["code"] == "ok":
            ctx.mem.claims[task_id] = longer


# ---- helpers

def _watched(ctx: Ctx, robot_id: str) -> bool:
    """True when this robot may still have a right, or the plan needs it and no person is about to bring it back."""
    if _holds_right(ctx.state, robot_id):
        return True
    plan = ctx.state.plan
    in_plan = plan is not None and any(p["robot_id"] == robot_id for p in plan["versions"]["packages"])
    return in_plan and not resume.covered(ctx.state, robot_id)


def _may_suspend(state: MissionView) -> bool:
    return state.plan is not None and state.state not in suspend.NOT_OPEN


def _holds_right(state: MissionView, robot_id: str) -> bool:
    return any(grant.robot_id == robot_id and grant.state != "back" for grant in state.grants.values())


def _robot(ctx: Ctx, robot_id: str) -> RobotNow:
    return ctx.fleet.robots.setdefault(robot_id, RobotNow(robot_id))


def _recovery(ctx: Ctx, reason: str, words: str, **about: str | list[str]) -> None:
    ctx.write("recovery", words[:WORDS_MAX], reason=reason, decided_by="code", **{"class": recovery.classify(reason)["class"]}, **about)
