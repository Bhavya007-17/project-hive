"""Sessions, goals, the Executive's own checks, cancels and answers: every message that goes to an agent because of a task.

The row is written first and the message sent second. A function that finds its data missing notes the try and returns;
the flow calls it again at the next tick or after the next change in shared perception.
"""

import math
from collections.abc import Callable
from typing import Any

from hive_common import pages, plans

from . import arena, cards, compile, flow, leases, poses, predicates, proof, recovery, resume, rules, shapes, suspend, worldq
from .ctx import Ctx
from .errors import AgentUnreachable, MapLost
from .ids import attempt_id as make_attempt_id
from .margins import Margins
from .ports import WorldPort
from .types import LIVE_ATTEMPT_STATES, AttemptRec, Card, MissionView

TRIED_MAX = 9  # contracts/executive/goal.schema.json: at most nine entries in `tried`
WORDS_MAX = 200  # the shortest limit of a sentence in contracts/executive
SINCE_MAX = 500  # changes read in one call after a gap in /hive/world/changes; chosen
OPEN = ("clarifying", "planning", "awaiting_approval", "executing", "recovering", "suspended", "fresh_look")


async def send_session(ctx: Ctx, robot_id: str) -> None:
    wanted = flow.wanted_session(ctx.state, ctx.mem)
    mission_id, epoch, suspended = wanted
    session = {"schema": "hive.session/v1", "robot_id": robot_id, "executive_epoch": ctx.mem.executive_epoch,
               "mission_epoch": epoch, "suspended": suspended}
    if mission_id:
        session["mission_id"] = mission_id
        live = _newest_live(ctx.state, robot_id)
        if live and not suspended:
            session["expected_attempt_id"] = live.attempt_id
    try:
        await ctx.agents.put_session(robot_id, pages.check(session))
    except AgentUnreachable:
        flow.note_try(ctx.mem, flow.SendSession(robot_id), ctx.clock.mono())
        return
    ctx.fleet.robots[robot_id].session_sent = wanted


def _newest_live(state: MissionView, robot_id: str) -> AttemptRec | None:
    """An older one can still be `unknown` in the log when its agent started again; the agent works on the newest."""
    return next((a for a in reversed(state.attempts.values()) if a.robot_id == robot_id and a.state in LIVE_ATTEMPT_STATES), None)


async def send_task(ctx: Ctx, task_id: str) -> None:
    task = ctx.state.tasks[task_id].task
    robot_id = task["robot_id"]
    if changed := changed_inputs(ctx):
        if ctx.state.state == "ending" or (ctx.state.ask or {}).get("reason") == "package_mismatch":  # nobody to ask, or asked already
            flow.note_try(ctx.mem, flow.SendTask(task_id), ctx.clock.mono())
            return
        words = f"{no_longer_holds(changed)} The robots hold. Write a message, or press End."
        ctx.write("recovery", words[:WORDS_MAX], reason="package_mismatch", decided_by="code", task_id=task_id, robot_id=robot_id,
                  **{"class": _class_of("package_mismatch")})
        return
    shape, robot = shapes.shape_of(task), ctx.fleet.robots[robot_id]
    attempt_id = make_attempt_id(ctx.state.mission_id, ctx.state.plan["plan_version"], task_id, ctx.state.next_attempt_number(task_id))
    place = await _claimed_place(ctx, task, shape, attempt_id)
    if place is False:
        await _wait_or_fail(ctx, task)
        return
    if shape.name == "place":
        expected = {"attempt_id": attempt_id, "subject": ctx.state.target or shapes.arg(task, "on", 0), "property": "",
                    "relation": "on", "value": shapes.arg(task, "on", 1),
                    "valid_until_mono_s": ctx.clock.mono() + rules.EXPECTED_VALID_S}
        reply = await worldq.write_plans(ctx.world, expected=[expected])
        if reply["answer"]["code"] != "ok":
            await _wait_or_fail(ctx, task)
            return
    drone = (robot.gateway or {}).get("drone")
    card = cards.card(robot.record, robot.package, robot.heartbeat)
    goal = build_goal(ctx.state, task, attempt_id, place, card, ctx.margins, bool(drone) and drone["landed_state"] == "on_ground")
    likelier = ((ctx.mem.last_match or {}).get("nearest") or {}).get("object")
    if shape.name == "look_point" and ctx.state.target is None and likelier:
        goal["targets"] = {"objects": [likelier]}
    pages.check(goal)
    ctx.mem.waits.pop(_wait_name(task_id), None)
    ids = {"attempt_id": attempt_id, "task_id": task_id, "robot_id": robot_id}
    ctx.write("dispatch_intent", f"{task_id} goes to {robot_id}: {task['words']}"[:WORDS_MAX], message=goal, **ids)
    try:
        status = await ctx.agents.put_attempt(robot_id, goal)
    except AgentUnreachable:
        try:  # the answer was lost: ask once what the agent holds; the goal never goes out under another id
            status, _ = await ctx.agents.get_attempt(robot_id, attempt_id)
        except AgentUnreachable:
            status = None
        if status is None:
            return  # resend.py asks again at the next tick
    take_receipt(ctx, attempt_id, status)


def take_receipt(ctx: Ctx, attempt_id: str, status: dict) -> None:
    ids = _ids(ctx, attempt_id)
    ctx.write("dispatch_receipt", f"{ids['robot_id']} answered for {ids['task_id']}: {status['state']}.", message=status, **ids)
    if status.get("reason") == "stale_session":
        ctx.fleet.robots[ids["robot_id"]].session_sent = None  # the session goes out again before the second attempt


async def _claimed_place(ctx: Ctx, task: dict, shape, attempt_id: str) -> dict | None | bool:
    """The place of the goal with its claim written. None: the shape needs no place. False: there is none now."""
    for _ in range(poses.REACH_PLACES):  # a taken spot gives the next place; shared perception offers at most this many
        place = await poses.pick(ctx, task, shape) if shape.pose else None
        if shape.pose and place is None:
            return False
        if await poses.claim(ctx, attempt_id, place, shape):
            return place
        if not shape.pose:
            return False
    return False


def _wait_name(task_id: str) -> str:
    return f"send:{task_id}"


async def _wait_or_fail(ctx: Ctx, task: dict) -> None:
    """No place yet: wait. After PRE_WAIT_S the planner hears it, because another order may free the place. A landing that the
    lead waits for changes no plan, so the lead is asked. At the end of a mission it is only tried again (ending.py)."""
    from . import intake

    task_id, mono = task["task_id"], ctx.clock.mono()
    since = ctx.mem.waits.setdefault(_wait_name(task_id), mono)
    if mono - since < rules.PRE_WAIT_S or ctx.mem.planner_busy or ctx.state.state == "ending":
        flow.note_try(ctx.mem, flow.SendTask(task_id), mono)
        return
    del ctx.mem.waits[_wait_name(task_id)]
    if ctx.state.state == "executing":
        await intake.no_place(ctx, task_id)
        return
    ctx.write("recovery", recovery.question(recovery.no_place(task)), reason="PATH_BLOCKED", decided_by="code", task_id=task_id,
              robot_id=task["robot_id"], **{"class": _class_of("PATH_BLOCKED")})


def _class_of(reason: str) -> str:
    return pages.entry("executive:reason_code", reason)["class"]


def live_versions(ctx: Ctx) -> dict:
    """The `versions` of the approved plan with every input that can be read now in the place of the approved one."""
    planned, robots = ctx.state.plan["versions"], ctx.fleet.robots
    live = dict(planned)
    live["packages"] = [{"robot_id": p["robot_id"], "package_hash": ((robots[p["robot_id"]].package if p["robot_id"] in robots else None)
                                                                     or p)["package_hash"]} for p in planned["packages"]]
    live["margins_version"] = ctx.margins.version
    live["checks_version"], live["arena_rules"], live["envelope_rules"] = rules.CHECKS_VERSION, rules.ARENA_RULES, rules.ENVELOPE_RULES
    if ctx.mem.zones:
        live["zones_hash"] = compile.zones_hash(ctx.mem.zones)
    live["agent_models"] = [_live_model(ctx, entry) for entry in planned["agent_models"]]
    return live


def _live_model(ctx: Ctx, entry: str) -> str:
    """ "<robot> <job> <model id>" with the model id of the newest check in the heartbeat. A new version keeps the id."""
    robot_id, job, _ = entry.split(" ", 2)
    robot = ctx.fleet.robots.get(robot_id)
    checks = [c for c in ((robot.heartbeat if robot else None) or {}).get("model_checks", []) if c["job"] == job]
    return f"{robot_id} {job} {max(checks, key=lambda c: c['at'])['model_id']}" if checks else entry


def changed_inputs(ctx: Ctx) -> list[str]:
    """Rule S: the names of the inputs that differ from the approved plan. Empty: the approval holds."""
    plan = ctx.state.plan
    live = live_versions(ctx)
    if plans.digest({**plan, "versions": live}) == plans.digest(plan):
        return []
    said = {"packages": "a robot package", "margins_version": "the margins", "zones_hash": "the zones",
            "agent_models": "an agent's model", "checks_version": "the list of checks", "arena_rules": "the floor rules",
            "envelope_rules": "the envelope rules"}
    return [said[name] for name in said if live.get(name) != plan["versions"].get(name)]


def no_longer_holds(changed: list[str]) -> str:
    return f"The approval no longer holds: {', '.join(changed)} changed since it was given."


def _fill(check: dict, target: str | None) -> dict:
    """The check with the word `target` replaced by the box. `bound(target)` keeps the word: it is what names the box."""
    if target is None or check["pred"] == "bound":
        return check
    args = [target if a == "target" else target + a[len("target"):] if a.startswith("target.") else a for a in check["args"]]
    return {**check, "args": args}


def build_goal(state: MissionView, task: dict, attempt_id: str, place: dict | None, card: "Card", margins: Margins,
               drone_on_ground: bool) -> dict:
    """The hive.goal/v1 of one attempt. Pure."""
    shape = shapes.shape_of(task)
    skills = list(shape.skills_allowed)
    if drone_on_ground and shape.name in shapes.FLYING and "take_off" not in skills:
        skills.insert(0, "take_off")
    goal = {"schema": "hive.goal/v1", "attempt_id": attempt_id, "robot_id": task["robot_id"], "kind": task["kind"],
            "words": task["words"], "mission_epoch": state.mission_epoch, "targets": shapes.targets_of(shape, task, state),
            "skills_allowed": skills, "needs": list(task["needs"]), "slow_after_s": shape.slow_after_s,
            "versions": {"package_hash": card.package_hash, "margins_version": margins.version, "digest": state.plan["digest"]}}
    if "handoff_id" in task:
        goal["handoff_id"] = task["handoff_id"]
    if place is not None:
        goal["pose_goal"] = poses.pose_goal(place, place["store_version"])
    if shape.name in ("look_home", "fly"):
        goal["keep_out"] = [shapes.HOME_ZONE]
    for part in ("pre", "hold", "success"):
        checks = [_fill(check, state.target) for check in task.get(part, [])]
        if checks and not (part == "success" and task["kind"] == "observe"):
            goal[part] = checks
    if tried := _tried(state, task):
        goal["tried"] = tried
    return goal


def _tried(state: MissionView, task: dict) -> list[dict]:
    """What earlier attempts of the task tried and why it did not work, oldest first."""
    made = []
    for attempt in state.attempts.values():
        if attempt.task_id != task["task_id"] or attempt.state != "failed" or not attempt.reason:
            continue
        last = ((attempt.hand_up or {}).get("tried") or [{}])[-1]
        made.append({"approach": last.get("approach") or task["words"][:160], "reason": attempt.reason})
    return made[-TRIED_MAX:]


def _ids(ctx: Ctx, attempt_id: str) -> dict:
    attempt = ctx.state.attempts[attempt_id]
    return {"attempt_id": attempt_id, "task_id": attempt.task_id, "robot_id": attempt.robot_id}


async def check_before(ctx: Ctx, attempt_id: str) -> None:
    attempt = ctx.state.attempts[attempt_id]
    task = ctx.state.tasks[attempt.task_id].task
    checks = [check for check in attempt.goal.get("pre", []) if check["prover"] == "executive"]
    made = await proof.run(ctx.check(), attempt_id, attempt.robot_id, checks, {})
    if made["verdict"] == "unproven" and ctx.clock.now() - attempt.sent_at < rules.PRE_WAIT_S:
        flow.note_try(ctx.mem, flow.CheckBefore(attempt_id), ctx.clock.mono())
        if any(check["pred"] == "empty" for check in checks):
            # The arm may have done nothing since the mule came, and then nobody has looked at the deck. The next try hears it.
            await worldq.run_filter(ctx.world, "deck_view", attempt.robot_id, resume.WRIST, ctx.margins.number("M-delay-stream", attempt.robot_id))
        return
    words = proof.words_of(task, made)
    ctx.write("proof", words, message=made, **_ids(ctx, attempt_id))
    if made["verdict"] != "proved":
        await cancel_attempt(ctx, attempt_id, f"The goal is taken back: {words}"[:WORDS_MAX], reason="PRECONDITION_MISSING")


async def check_after(ctx: Ctx, task_id: str) -> None:
    rec = ctx.state.tasks[task_id]
    attempt = ctx.state.attempts[rec.attempt_id]
    target = ctx.state.target or next(iter(attempt.goal["targets"].get("objects", [])), None)  # before the match the goal names the likely box
    checks = [_fill(check, target) for check in rec.task["success"] + rec.task.get("hold", []) if check["prover"] == "executive"]
    made = await proof.run(ctx.check(), attempt.attempt_id, attempt.robot_id, checks, {})
    waited = ctx.clock.now() - attempt.state_at
    if made["verdict"] == "unproven" and waited < ctx.margins.number("M-delay-stream", attempt.robot_id):
        flow.note_try(ctx.mem, flow.CheckAfter(task_id), ctx.clock.mono())  # the pictures may still be on their way
        return
    if any(check["pred"] == "bound" for check in checks) and (report := arena.in_picture(ctx.check(), attempt.attempt_id)):
        ctx.write("arena_checked", _arena_words(report, "in the drone's picture too"), message=report,
                  observation_ids=report["observation_ids"])
    ctx.write("proof", proof.words_of(rec.task, made), message=made, **_ids(ctx, attempt.attempt_id))


def _arena_words(report: dict, where: str) -> str:
    if report["verdict"] == "proved":
        return f"The floor fits the rules {where}."
    wrong = [entry.get("words") or entry["rule"] for entry in report["rules"] if entry["verdict"] != "proved"]
    return f"The floor does not fit the rules {where}: {' '.join(wrong)}"[:WORDS_MAX]


async def check_arena(ctx: Ctx) -> None:
    report, mono = await arena.check_on_map(ctx.check()), ctx.clock.mono()
    since = ctx.mem.waits.setdefault("arena", mono)
    if report["verdict"] == "unproven" and mono - since < rules.PRE_WAIT_S:
        flow.note_try(ctx.mem, flow.CheckArena(), mono)  # a fresh view of the floor may still come
        return
    del ctx.mem.waits["arena"]
    words = _arena_words(report, "on the map")
    ctx.write("arena_checked", words, message=report, observation_ids=report["observation_ids"])
    if report["verdict"] == "proved":
        return
    waits = next((rec.task for rec in ctx.state.tasks.values() if rec.state == "waiting"
                  and any(check["pred"] == "arena_ok" for check in rec.task.get("pre", []))), None)
    about = {"task_id": waits["task_id"], "robot_id": waits["robot_id"]} if waits else {}
    ctx.write("recovery", words, reason="PRECONDITION_MISSING", decided_by="code", observation_ids=report["observation_ids"],
              **{"class": _class_of("PRECONDITION_MISSING")}, **about)


async def watch_holds(ctx: Ctx) -> None:
    """Every tick: a robot that must hold still during an attempt and moves for M-still-time breaks the handoff."""
    mono = ctx.clock.mono()
    for attempt in list(ctx.state.attempts.values()):
        if ctx.state.state != "executing" or attempt.state not in ("submitted", "working", "input_required") or attempt.cancel_asked:
            continue
        for check in attempt.goal.get("hold", []):
            robot = ctx.fleet.robots.get(check["args"][0])
            name = f"moves:{attempt.attempt_id}:{check['args'][0]}"
            if check["pred"] != "still" or robot is None or robot.gateway is None:
                continue
            if robot.still_mono is not None or predicates.still(robot, ctx.margins, mono):
                ctx.mem.waits.pop(name, None)
            elif mono - ctx.mem.waits.setdefault(name, mono) >= ctx.margins.number("M-still-time", robot.robot_id):
                del ctx.mem.waits[name]
                await cancel_attempt(ctx, attempt.attempt_id, f"{robot.robot_id} moved while it had to hold still.",
                                     reason="HANDOFF_BROKEN")
                break


async def cancel_attempt(ctx: Ctx, attempt_id: str, words: str, reason: str | None = None) -> None:
    """The attempt stays live in the log until its agent says how it ended. A cancel that got lost is sent again at the next tick."""
    why = {"reason": reason} if reason else {}
    ctx.write("cancel_intent", words, message=suspend.cancel_page(ctx, attempt_id, words), **_ids(ctx, attempt_id), **why)
    await suspend.send_cancel(ctx, attempt_id)


async def send_answer(ctx: Ctx, attempt_id: str, answer: dict) -> None:
    """The question counts as answered once the row stands. An answer that got lost is sent again at the next tick."""
    who = {"operator_name": answer["operator_name"]} if "operator_name" in answer else {}
    words = answer.get("words") or f"The question of {attempt_id} is answered: {answer['kind']}."
    ctx.write("answered", words[:WORDS_MAX], message=pages.check(answer), decided_by=answer["answered_by"], **_ids(ctx, attempt_id), **who)
    ctx.drop_job(f"handup:{attempt_id}")
    ctx.mem.waits.pop(f"handup:{attempt_id}", None)  # the next question of the attempt starts at the beginning
    moves = [grant.state for grant in ctx.state.grants.values() if grant.holder == attempt_id and grant.resource == "motion"]
    if moves and "held" not in moves:  # taken for a look
        leases.note_taken(ctx, attempt_id)
    ctx.mem.replies[_answer(attempt_id)] = answer
    await deliver_answer(ctx, attempt_id)


def _answer(attempt_id: str) -> str:
    """Note: the answer that the agent of this attempt has not taken yet."""
    return f"answer:{attempt_id}"


async def deliver_answer(ctx: Ctx, attempt_id: str) -> bool:
    robot_id, answer = ctx.state.attempts[attempt_id].robot_id, ctx.mem.replies[_answer(attempt_id)]
    arrived, _ = await leases.reach(ctx, ctx.agents.answer(robot_id, answer), f"Answer {answer['answer_id']} to {robot_id}")
    if arrived:
        del ctx.mem.replies[_answer(attempt_id)]
    return arrived


def answer_is_due(ctx: Ctx, attempt: AttemptRec) -> bool:
    """Whether the agent still waits for an answer that got lost. A newer question or a cancel makes the answer worthless."""
    if _answer(attempt.attempt_id) not in ctx.mem.replies:
        return False
    if attempt.state == "input_required" and attempt.hand_up is None and not attempt.cancel_asked and not ctx.state.agents_suspended:
        return True
    del ctx.mem.replies[_answer(attempt.attempt_id)]
    return False


# ---- what shared perception says


class SessionGuard:
    """The world port with one more check: every answer must come from the map that the mission was opened on."""

    def __init__(self, world: WorldPort, ctx_of: Callable[[], Ctx]) -> None:
        self._world, self._ctx_of = world, ctx_of

    def __getattr__(self, name: str) -> Any:
        return getattr(self._world, name)

    async def call(self, service: str, request: dict) -> dict:
        reply = await self._world.call(service, request)
        ctx, head = self._ctx_of(), reply.get("answer")
        session = head.get("map_session") if isinstance(head, dict) else None
        if service == "open_mission":
            if session and head["code"] == "ok":
                ctx.mem.map_session = session
        elif session and ctx.mem.map_session and session != ctx.mem.map_session and ctx.state.state in OPEN:
            raise MapLost(f"Shared perception answers from the map {session}; the mission runs on {ctx.mem.map_session}.")
        return reply


async def on_change(ctx: Ctx, change: dict) -> None:
    """One entry of /hive/world/changes. A gap in the numbers is read again; a new map shows in the head of an answer."""
    mem = ctx.mem
    if mem.changes_seq and change["seq"] > mem.changes_seq + 1:
        mem.replies.setdefault(_GAP, mem.changes_seq)
    mem.changes_seq = change["seq"]
    mem.tried.clear()  # a check that waited for data may find it now
    await read_changed(ctx, [change])


_GAP = "changes_read_to"  # note: the last change before a gap that is not read to its end yet
_ZONES = "zones_to_read"  # note: the names of the changed zones that are not read again yet


async def read_changed(ctx: Ctx, changes: list[dict]) -> None:
    """Takes these changes, and whatever an earlier try could not read. The tick calls it for that rest alone."""
    mem, new_map = ctx.mem, _note_zones(ctx, changes)
    while _GAP in mem.replies:
        page = await ctx.world.call("since", {"seq": mem.replies[_GAP], "max_count": SINCE_MAX})
        new_map |= _note_zones(ctx, page["changes"])
        if page["more"] and page["changes"]:
            mem.replies[_GAP] = page["changes"][-1]["seq"]
        else:
            del mem.replies[_GAP]
    if new_map and ctx.state.state in OPEN:
        await worldq.zone(ctx.world, "")  # the guard reads the map of the answer and ends a mission on another map
    if names := mem.replies.get(_ZONES):
        fresh = {zone["name"]: zone for zone in await worldq.zones(ctx, names)}
        mem.zones = [zone for zone in (fresh.get(z["name"]) if z["name"] in names else z for z in mem.zones) if zone]
        del mem.replies[_ZONES]


def _note_zones(ctx: Ctx, changes: list[dict]) -> bool:
    """Notes the known zones among these changes. True when the mission of the world changed, which may mean another map."""
    named = {c["name"] for c in changes if c["thing"] == "entity"} | set(ctx.mem.replies.get(_ZONES, ()))
    if found := [zone["name"] for zone in ctx.mem.zones if zone["name"] in named]:
        ctx.mem.replies[_ZONES] = found
    return any(c["thing"] == "mission" for c in changes)


def on_pose(ctx: Ctx, pose: dict) -> None:
    """Keeps the newest place, and the moment an observing robot first stood at the place of its goal."""
    if robot := ctx.fleet.robots.get(pose["robot_id"]):
        robot.pose = pose
    attempt = _newest_live(ctx.state, pose["robot_id"])
    goal = attempt.goal.get("pose_goal") if attempt and attempt.kind == "observe" else None
    if goal is None or f"at:{attempt.attempt_id}" in ctx.mem.waits:
        return
    at, to = pose["pose"], goal["pose"]
    off = math.dist((at["x_m"], at["y_m"], at.get("z_m", 0.0)), (to["x_m"], to["y_m"], to.get("z_m", 0.0)))
    # hive.pose/v1 leaves out a heading that nobody knows. A place without one is no arrival (NaN) when the goal names a heading.
    turn = abs(math.remainder(at.get("yaw_rad", math.nan) - to["yaw_rad"], math.tau)) if "yaw_rad" in to else 0.0
    if off <= goal["tolerance_m"] and turn <= goal.get("tolerance_yaw_rad", math.pi):
        ctx.mem.waits[f"at:{attempt.attempt_id}"] = pose["captured_at"]
