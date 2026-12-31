"""The end of a mission: stop the work, save the files, and say for each of the 14 points what is known.

A drone in the air comes down first: with the landing of the plan when it can still be sent, else by its own rule after a long
hover. Sensor data and the files decide the points, not the commands that were sent. No step here opens a gripper, and no other
robot drives. What a person must do stands in the points.
"""

import json
import sqlite3
from collections.abc import Iterable, Iterator
from pathlib import Path, PurePosixPath

from hive_common import pages

from . import flow, log, predicates, shapes, suspend
from .ctx import Ctx
from .errors import DiskRefused, Refused, WorldDown
from .events import CloseDone
from .recovery import thing_of, whole_sentences
from .resume import BOX_WIDTH_M
from .rules import CLOSE_TIMEOUT_S, DISK_WAIT_S
from .types import Fleet, Memory, MissionView, RobotNow

ROW_WORDS = 300  # hive.log_event/v1, words
POINT_WORDS = 200  # hive.log_event/v1, points[].words
# Notes in mem.waits: the answer of close_mission is there; the disk refused the row `ended`; a drone has to come down.
_CLOSED, _NO_DISK, _LANDS = "ending:closed", "ending:no_disk", "ending:lands"
ENDED_BY = "ended_by"  # note in mem.end_points: the name of the lead who pressed End
_PLACES = ("held_by", "on", "in_zone")
_FILE_POINTS = ("world_saved", "recording_closed", "files_copied")
_LOG_LACKS = "The last rows of the mission log may be missing on the disk. Check the disk."
_GOALS = {"in_zone": "{0} is in {1}", "on": "{0} is on {1}", "color": "{0} is {1}", "class": "{0} is a {1}"}
_BEGINS = {
    "done": "The goal is proved.",
    "map_lost": "Shared perception lost its map, so no stored place can be trusted.",
}


async def begin(ctx: Ctx, reason: str, act: dict | None = None) -> None:
    """Row `ending`. "done" needs a proof for every check of the goal; without it the mission goes on."""
    state = ctx.state
    if state.state in (None, "ending", "ended"):
        raise Refused("wrong_state", "No mission is open that can be ended.")
    if reason == "done" and still_open(state):
        from . import intake  # it imports this module

        await intake.not_proved(ctx)
        return
    name = (act or {}).get("operator_name")
    flier = next(iter(_flying(ctx)), None)
    landing = _landing(state, reason, flier) if flier else None
    first = f"The {_kind(flier)} lands {'first' if landing else 'by itself'}, then t" if flier else "T"
    ctx.write("ending", _begin_words(state, reason, act, reason == "done" and bool(open_goals(state)), first),
              **({"operator_name": name} if name else {} if reason == "done" else {"end_reason": reason}),
              **({"robot_id": flier} if flier else {}), **({"task_id": landing} if landing else {}))
    mem = ctx.mem
    mem.end_points, mem.closing, mem.close_answer = ({ENDED_BY: {"name": name}} if name else {}), False, None
    mem.planner_gen += 1
    mem.planner_busy, mem.planning_for = False, None
    for job in ("planner", *(f"handup:{attempt_id}" for attempt_id in ctx.state.attempts)):
        ctx.drop_job(job)


def _flying(ctx: Ctx) -> list[str]:
    return [robot_id for robot_id in _robots(ctx.state, ctx.fleet) if flow.may_fly(ctx.state, ctx.fleet, robot_id)]


def _landing(state: MissionView, reason: str, robot_id: str) -> str | None:
    """The task that brings the drone down now. None: no goal may go out, so the drone lands by its own rule."""
    from . import leases

    if state.agents_suspended or reason == "map_lost" or leases.person_on_floor(state):
        return None
    return flow.landing_of(state, robot_id)


def _begin_words(state: MissionView, reason: str, act: dict | None, approved: bool, first: str) -> str:
    """`first`: how the last sentence begins, which says what happens before the checklist."""
    if reason == "ended_by_lead":
        who, why = act["operator_name"] if act else "The lead", (act or {}).get("words")
        last = f"{first}he checklist runs."
        return _around(f"{who} ends the mission:", why, last) if why else f"{who} ends the mission. {last}"
    if approved:
        return _around("The plan is done. The lead approved it as it is:", " ".join(state.plan["cannot_prove"]), f"{first}he end checklist begins.")
    if reason == "object_not_found":
        return f"The search ended without a {thing_of(state)}. {first}he end checklist begins."
    return f"{_BEGINS.get(reason) or pages.entry('executive:end_reason', reason)['means']} {first}he end checklist begins."


def _around(before: str, said: str, after: str) -> str:
    """One row with the words of somebody else in the middle. Only these are shortened, by whole sentences."""
    said = whole_sentences(said, ROW_WORDS - len(before) - len(after) - 3)  # two spaces and a full stop
    return f"{before} {said}{'' if said.endswith(('.', '!', '?')) else '.'} {after}"


# ---- is the goal proved?

def open_goals(state: MissionView) -> list[dict]:
    """The checks of the goal that the newest proof of the Executive does not show."""
    return [check for check, _ in _open(state)]


def _open(state: MissionView) -> list[tuple[dict, str | None]]:
    """The same with what the newest proof says about each."""
    newest = {_claim(state, entry["check"]): (at, entry) for at, entry in _entries(rec.proof for rec in state.tasks.values())}
    found = []
    for check in state.goal_pins or (state.plan or {}).get("goal_checks", []):
        at, entry = newest.get(_claim(state, check), (0.0, None))
        moved = check["pred"] in _PLACES and predicates.moved_later(state, _filled(state, check)[0], at)
        if entry is None or entry["verdict"] != "proved":
            found.append((check, f"The check says: {entry['words']}" if entry and entry.get("words") else None))
        elif moved:
            found.append((check, "It was proved before, but the box was moved after that."))
    return found


def still_open(state: MissionView) -> list[str]:
    """What keeps the goal open, without the checks that the lead gave up: first which checks, then why."""
    missing = [(check, why) for check, why in _open(state) if _planned(state, check)]
    return [*(f"It is not proved that {_in_words(check)}." for check, _ in missing), *dict.fromkeys(why for _, why in missing if why)]


def _planned(state: MissionView, check: dict) -> bool:
    """False for a check that the Executive proves after no task. The plan names those in `cannot_prove`, and the lead has approved them."""
    claim = _claim(state, check)
    return not state.plan["cannot_prove"] or any(
        predicates.by_the_executive(c) and _claim(state, c) == claim for rec in state.tasks.values() for c in rec.task["success"])


def _entries(proofs: Iterable[dict | None]) -> list[tuple[float, dict]]:
    """Every checked claim with the time of its evidence, oldest first. At the same time "on" comes last: it says the most."""
    found = [(max((e["captured_at"] for e in entry.get("evidence", ())), default=entry["anchor_at"]), entry)
             for proof in proofs if proof for entry in proof["checks"]]
    return sorted(found, key=lambda one: (one[0], one[1]["check"]["pred"] == "on"))


def _filled(state: MissionView, check: dict) -> tuple[str, ...]:
    return tuple(state.target if arg == "target" and state.target else arg for arg in check["args"])


def _claim(state: MissionView, check: dict) -> tuple:
    args = _filled(state, check)
    return check["pred"], args[:1] if check["pred"] == "bound" else args, bool(check.get("negate"))  # its proof also names the box


def _in_words(check: dict) -> str:
    """A check of the goal as the end of a sentence, for example "the box is in home base"."""
    args = ["the box" if arg == "target" else arg.replace("_", " ") for arg in check["args"]]
    said = _GOALS.get(check["pred"], f"{check['pred']} holds for {', '.join(args)}").format(*args)
    return f"it is not true that {said}" if check.get("negate") else said


# ---- the checklist

async def go_on(ctx: Ctx) -> None:
    """Does what is still open and waits for nothing: the flow calls it again. At the end it writes the row `ended`."""
    mem, mono = ctx.mem, ctx.clock.mono()
    flow.note_try(mem, flow.CloseMission(), mono)
    if not mem.closing and _still_lands(ctx, mono):
        mem.waits.pop(flow.CHECKLIST, None)  # a drone can take off in the moment in which its goal is taken back
        await _take_back(ctx)
        return
    began = mem.waits.setdefault(flow.CHECKLIST, mono)
    await _take_back(ctx)
    out = ctx.state.live_attempt() or any(grant.state != "back" for grant in ctx.state.grants.values())
    if out and mono - began < ctx.margins.number("M-agent-silent"):
        return
    if not mem.closing:
        mem.closing, mem.close_answer = True, None
        mem.end_points["poses_written"] = _poses(ctx)  # before the call, because no place is published after it
        ctx.start_job("close", close_job(ctx))
        return
    if _CLOSED not in mem.waits:
        return
    contents = _contents(ctx)
    promised = mem.close_answer is not None and mem.close_answer["answer"]["code"] == "ok"
    if contents is None and promised and mono - mem.waits[_CLOSED] < CLOSE_TIMEOUT_S:
        return
    await _tell_agents(ctx)
    mem.end_points |= _robot_points(ctx) | _file_points(mem.close_answer, contents)
    try:
        mem.end_points["log_saved"] = _log_saved(ctx)
        _ended(ctx)
    except DiskRefused:
        if mono - mem.waits.setdefault(_NO_DISK, mono) < DISK_WAIT_S:
            raise  # the flow tries again at the next tick
        mem.end_points["log_saved"] = _point("log_saved", "needs_person", _LOG_LACKS)  # this page may stay in memory
        _ended(ctx)
    mem.end_points, mem.closing = {}, False
    for note in [note for note in mem.waits if note.startswith(flow.CHECKLIST)]:
        del mem.waits[note]


def _still_lands(ctx: Ctx, mono: float) -> bool:
    """Whether the checklist waits for a drone. The wait has an end, because a drone may never report that it is down.

    The longest hover plus the time of a landing is written nowhere as one number. It counts anew with every state of the landing,
    because a drone whose landing fails hovers first and then lands by its own rule.
    """
    state = ctx.state
    rec = state.tasks.get(state.landing or "")
    attempt = state.attempts.get(rec.attempt_id or "") if rec else None
    if _flying(ctx):
        note = f"{_LANDS}:{attempt.attempt_id}:{attempt.state}" if attempt else _LANDS
        limit_s = ctx.margins.number("M-hover-cap") + shapes.SHAPES["land"].slow_after_s
    elif attempt and suspend.still_lands(ctx, attempt.attempt_id):  # it is down, and its agent still has to say so
        note, limit_s = f"{_LANDS}:down", ctx.margins.number("M-agent-silent")
    else:
        return False
    return mono - ctx.mem.waits.setdefault(note, mono) < limit_s


def _ended(ctx: Ctx) -> None:
    name = ctx.mem.end_points.get(ENDED_BY, {}).get("name")
    ctx.write("ended", _ended_words(ctx.state, name), end_reason=ctx.state.ending_reason, points=points(ctx.state, ctx.fleet, ctx.mem),
              **({"operator_name": name} if name else {}))


async def _take_back(ctx: Ctx) -> None:
    """Ends every live attempt, then takes back the right to move, then the deck. Each is written and sent once here;
    package `leases` and the next hello send again what an agent did not take. The landing that is waited for goes on."""
    from . import dispatch, leases

    for attempt in list(ctx.state.attempts.values()):
        if attempt.state in ("submitted", "working", "input_required", "unknown") and not attempt.cancel_asked and not suspend.still_lands(ctx, attempt.attempt_id):
            await dispatch.cancel_attempt(ctx, attempt.attempt_id, "The mission ends.")
    for grant in sorted(ctx.state.grants.values(), key=lambda grant: grant.resource != "motion"):
        if grant.state == "held" and not suspend.still_lands(ctx, grant.holder):
            await leases.revoke(ctx, grant.grant_id, f"The mission ends, so {grant.grant_id} is taken back from {grant.robot_id}.")


async def close_job(ctx: Ctx) -> CloseDone:
    """Asks shared perception to save and close everything. The port itself waits at most CLOSE_TIMEOUT_S."""
    try:
        return CloseDone(await ctx.world.call("close_mission", {"mission_id": ctx.state.mission_id}))
    except WorldDown:
        return CloseDone(None)


async def on_closed(ctx: Ctx, answer: dict | None) -> None:
    """The answer of close_mission, or None when none came. The checklist goes on at once."""
    if ctx.state.state != "ending" or not ctx.mem.closing:
        return
    ctx.mem.close_answer = answer
    ctx.mem.waits[_CLOSED] = ctx.clock.mono()
    await go_on(ctx)


async def _tell_agents(ctx: Ctx) -> None:
    from . import dispatch

    ctx.mem.end_points["agents_told"] = {}  # from here on flow.wanted_session names no mission
    over = flow.wanted_session(ctx.state, ctx.mem)
    for robot in list(ctx.fleet.robots.values()):
        if robot.stream_open and robot.session_sent != over:
            await dispatch.send_session(ctx, robot.robot_id)
    missed = [r for r in _robots(ctx.state, ctx.fleet) if r not in ctx.fleet.robots or ctx.fleet.robots[r].session_sent != over]
    ctx.mem.end_points["agents_told"] = _point(
        "agents_told", "unknown" if missed else "done", *(f"The agent of {r} was not told that the mission is over." for r in missed))


# ---- the points

def points(state: MissionView, fleet: Fleet, mem: Memory) -> list[dict]:
    """All points in the order of the list. What had to be measured stands in mem.end_points; the rest follows from the log."""
    known = {name: page for name, page in mem.end_points.items() if page.get("result")}
    known["rights_back"] = _judged("rights_back", [
        ("unknown", f"{g.grant_id} did not come back from {g.robot_id}.") for g in state.grants.values() if g.state != "back"])
    known["attempts_closed"] = _judged("attempts_closed", [
        ("done", f"{a.attempt_id} is marked unknown.") if a.state == "unknown" else
        ("unknown", f"{a.robot_id} did not say how {a.attempt_id} ended.")
        for a in state.attempts.values() if a.state in ("submitted", "working", "input_required", "unknown")])
    known["tasks_closed"] = _judged("tasks_closed", [
        ("unknown", f"{task_id} is still open.") for task_id, rec in state.tasks.items() if rec.state in ("waiting", "running") and task_id != state.landing])
    known["box_state"] = _box(state, known)
    todo = [*_hand_back(state, fleet, known)]
    known["arena_handed_back"] = _point("arena_handed_back", "needs_person", *todo) if todo else _point(
        "arena_handed_back", "done", "No robot got a task, so there is nothing to clear.")
    return [known.get(name) or _point(name, "unknown", "It was not checked.") for name in pages.values("executive:end_point")]


def _point(name: str, result: str, *sentences: str) -> dict:
    """The sentences that do not fit into the page are left out whole."""
    said = ""
    for sentence in sentences:
        if len(said) + len(sentence) < POINT_WORDS:
            said = f"{said} {sentence}".strip()
    return {"point": name, "result": result} | ({"words": said} if said else {})


def _judged(name: str, found: list[tuple[str, str]]) -> dict:
    """The worst result of all robots or things: a person is needed, else unknown, else done."""
    results = {result for result, _ in found}
    worst = next((r for r in ("needs_person", "unknown") if r in results), "done")
    return _point(name, worst, *(words for result, words in found if words and result == worst))


def _robots(state: MissionView, fleet: Fleet) -> list[str]:
    """The robots of the plan, and any other robot that is connected."""
    planned = [p["robot_id"] for p in state.plan["versions"]["packages"]] if state.plan else []
    return [*planned, *(r for r, robot in fleet.robots.items() if r not in planned and (robot.gateway or robot.stream_open))]


def _kind(robot_id: str) -> str:
    return robot_id.split("-")[0]


def _poses(ctx: Ctx) -> dict:
    found = []
    for robot_id in _robots(ctx.state, ctx.fleet):
        pose = ctx.fleet.robots.get(robot_id, RobotNow(robot_id)).pose
        age = ctx.clock.now() - pose["captured_at"] if pose else None
        if age is None:
            found.append(("unknown", f"The place of {robot_id} was never reported."))
        elif age > ctx.margins.number("M-age-telemetry", robot_id):
            found.append(("unknown", f"The newest place of {robot_id} is {age:.0f} s old."))
    return _judged("poses_written", found)


def _robot_points(ctx: Ctx) -> dict[str, dict]:
    robots = [ctx.fleet.robots.get(r) or RobotNow(r) for r in _robots(ctx.state, ctx.fleet)]
    judges = {"robots_still": _still, "drone_down": lambda robot: _down(ctx, robot), "load_safe": lambda robot: _load(ctx, robot)}
    return {name: _judged(name, [judge(robot) for robot in robots]) for name, judge in judges.items()}


def _still(robot: RobotNow) -> tuple[str, str]:
    gateway = robot.gateway
    if gateway and gateway["latched"] and gateway["stop_state"] == "confirmed":
        return "done", ""
    if gateway is None or gateway["link"]["state"] != "ok":
        return "unknown", f"{robot.robot_id} does not report its speed."
    return ("done", "") if robot.still_mono is not None else ("needs_person", f"{robot.robot_id} still moves. Stop it.")


def _down(ctx: Ctx, robot: RobotNow) -> tuple[str, str]:
    drone = (robot.gateway or {}).get("drone")
    silent = robot.gateway is None or robot.gateway["link"]["state"] != "ok"
    if silent and flow.may_fly(ctx.state, ctx.fleet, robot.robot_id):
        return "needs_person", f"{robot.robot_id} does not report whether it flies. The safety pilot looks and lands it."
    if drone is None:
        flies = robot.package["body"] == "multirotor" if robot.package else _kind(robot.robot_id) == "drone"
        return ("unknown", f"{robot.robot_id} does not report whether it flies.") if flies else ("done", "")
    if robot.gateway["mode"] == "pilot":
        return "done", ""
    if silent or drone["landed_state"] == "unknown":
        return "unknown", f"{robot.robot_id} does not report whether it flies."
    if drone["landed_state"] != "on_ground":
        return "needs_person", f"{robot.robot_id} still flies. The safety pilot lands it."
    return ("needs_person", f"{robot.robot_id} is down, but its motors are armed. The safety pilot disarms it.") if drone["armed"] else ("done", "")


def _load(ctx: Ctx, robot: RobotNow) -> tuple[str, str]:
    """Only jaws that are seen to be empty are safe. Closed jaws that stalled hold something, whatever its size."""
    gripper = (robot.gateway or {}).get("gripper")
    if gripper is None:
        has_arm = any(s["skill"] == "pick" for s in robot.package["skills"]) if robot.package else _kind(robot.robot_id) == "rover"
        return ("unknown", f"The gripper of {robot.robot_id} is not reported.") if has_arm else ("done", "")
    low, high = ctx.margins.span("M-held-gap", robot.robot_id)
    if gripper["stalled"] or BOX_WIDTH_M + low <= gripper["gap_m"] <= BOX_WIDTH_M + high:
        return "needs_person", f"The {_kind(robot.robot_id)} still holds the box."
    # A gateway sends its state once a second. So the reading must be fresh in that state, and the state itself not silent.
    oldest, silent = (ctx.margins.number(margin, robot.robot_id) for margin in ("M-age-gripper", "M-agent-silent"))
    if robot.gateway["sent_at"] - gripper["seen_at"] > oldest or ctx.clock.now() - gripper["seen_at"] > silent:
        return "unknown", f"The newest reading of the gripper of {robot.robot_id} is old."
    return "done", ""


def _box(state: MissionView, known: dict[str, dict]) -> dict:
    thing = thing_of(state)
    if known.get("load_safe", {}).get("result") == "needs_person":
        return _point("box_state", "needs_person", known["load_safe"]["words"])
    if state.plan and not open_goals(state):
        return _point("box_state", "done")
    if not state.began:
        return _point("box_state", "done", "No robot got a task, so this mission moved nothing.")
    if state.target is None:
        said = f"A {thing} was seen, but nobody knows which box of the map it is." if _was_seen(state) else f"No {thing} was found."
        return _point("box_state", "unknown", said, "A person checks where it is.")
    if not _touched(state):
        return _point("box_state", "done", "The box was never touched. It stands in its place.")
    if not predicates.moved_later(state, state.target, _found_at(state)):
        return _point("box_state", "needs_person", "A robot tried to move the box. A person checks where it is.")
    if place := next(_seen_at(state), None):
        return _point("box_state", "needs_person", f"The box was last seen {_place_words(place)}. A person checks where it is.")
    return _point("box_state", "needs_person", "The box was moved, and nobody saw where it is now. A person looks for it.")


def _touched(state: MissionView) -> bool:
    """A robot was sent to move the box. A box that was pushed away can have a new name on the map since then."""
    names = {name for attempt in state.attempts.values() for name in attempt.goal.get("targets", {}).get("objects", ())}
    return any(predicates.moved_later(state, name, 0.0) for name in names)


def _found_at(state: MissionView) -> float:
    """When the drone last tied the red box to one box of the map, 0.0 when it never did. The box can be found again after a grip."""
    entries = _entries(rec.proof for rec in state.tasks.values())
    return max((at for at, entry in entries if entry["check"]["pred"] == "bound" and entry["verdict"] == "proved"), default=0.0)


def _was_seen(state: MissionView) -> bool:
    """A robot proved a place for it. Only the Executive's proof ties that place to one box of the map."""
    proofs = [a.agent_proof for a in state.attempts.values() if a.agent_proof]
    return any(proof["verdict"] == "proved" and entry["check"]["pred"] == "located" for proof in proofs for entry in proof["checks"])


def _seen_at(state: MissionView) -> Iterator[tuple[str, str]]:
    """Where the box was proved to be, newest first, without the places that a newer look or a loss showed to be wrong."""
    proofs = [*(rec.proof for rec in state.tasks.values()), *(a.agent_proof for a in state.attempts.values())]
    lost, gone = predicates.lost_at(state, state.target), set()
    for at, entry in reversed(_entries(proofs)):
        if at <= lost:
            return
        pred, args, negate = _claim(state, entry["check"])
        if pred not in _PLACES or args[0] != state.target or entry["verdict"] == "unproven":
            continue
        if (entry["verdict"] == "proved") == negate:
            gone.add((pred, args[1]))
        elif (pred, args[1]) not in gone:
            yield pred, args[1]


def _place_words(place: tuple[str, str]) -> str:
    pred, where = place
    if pred == "in_zone":
        return f"in {where.replace('_', ' ')}"
    robot_id, _, part = where.partition("/")
    return f"{'in' if pred == 'held_by' else 'on'} the {part.replace('_', ' ')} of the {_kind(robot_id)}"


def _hand_back(state: MissionView, fleet: Fleet, known: dict[str, dict]) -> Iterator[str]:
    """What the person on the floor does now, in the order in which it is done. Nothing when no robot did anything."""
    flies = any(flow.in_air(fleet, robot_id) for robot_id in _robots(state, fleet))
    down = known.get("drone_down", {}).get("result")
    if down == "needs_person" or state.began and flies:  # also while the pilot flies it
        yield "Wait until the safety pilot has landed the drone."
    elif down == "unknown" and state.began:
        yield "Wait until the safety pilot says that the drone is on the ground."
    pred, where = next(_seen_at(state), ("", ""))
    if known.get("load_safe", {}).get("result") == "needs_person":
        yield ("Press the robot's red button, put something soft under the box and open the breaker. "
               "Then take the box out and clear the floor.")
    elif pred == "on":
        yield f"Take the box off the {_kind(where)} and clear the floor."
    elif known["box_state"]["result"] == "needs_person":
        yield "Press the red button of each robot that touches the box. Then take the box out and clear the floor."
    elif state.began:
        yield "Clear the floor."
    if state.ending_reason == "object_not_found":
        yield f"For a new run, put the {thing_of(state)} out."
    for robot_id in _robots(state, fleet):
        record = fleet.robots[robot_id].record if robot_id in fleet.robots else None
        if record and (record.get("paused") or record["state"] != "live"):
            yield f"Add the {_kind(robot_id)} again before the next mission."


# ---- the files

def _folder(ctx: Ctx) -> Path:
    return ctx.settings.missions_dir / ctx.state.mission_id


def _contents(ctx: Ctx) -> dict | None:
    """The list of the saved files, from the folder that also holds the mission log. None while it is missing or half written."""
    name = PurePosixPath((ctx.mem.close_answer or {}).get("contents_file") or "").name
    try:
        page = pages.check(json.loads((_folder(ctx) / name).read_text("utf-8")), "hive.mission_folder/v1") if name else None
    except (OSError, ValueError):
        return None
    return page if page and page["mission_id"] == ctx.state.mission_id else None


def _file_points(answer: dict | None, contents: dict | None) -> dict[str, dict]:
    """The page of the list is only valid when the world log and the recording are in it and every file is finished."""
    if contents and answer["answer"]["code"] == "ok":
        return {name: _point(name, "done") for name in _FILE_POINTS}
    if answer is None:
        result, why = "unknown", "Shared perception did not answer, so nobody knows whether this is saved."
    elif answer["answer"]["code"] != "ok":  # its sentence names the file
        result, why = "needs_person", answer["answer"]["sentence"] or "Shared perception could not save every file."
    else:
        result, why = "unknown", "No complete list of the saved files came."
    return {name: _point(name, result, why) for name in _FILE_POINTS}


def _log_saved(ctx: Ctx) -> dict:
    """Asks the file itself for its newest row. The engine writes a page with "done" only together with the rows it still keeps."""
    try:
        mission_log = log.MissionLog.open(_folder(ctx))
        try:
            newest = mission_log.last_seq()
        finally:
            mission_log.close()
    except (OSError, sqlite3.Error) as error:
        raise DiskRefused(f"The mission log cannot be read: {error}") from error
    if newest + ctx.unsaved() < ctx.state.last_event:
        return _point("log_saved", "needs_person", _LOG_LACKS)
    return _point("log_saved", "done")


def _ended_words(state: MissionView, name: str | None) -> str:
    thing, reason, proved = thing_of(state), state.ending_reason, bool(state.plan) and not open_goals(state)
    zone = next((c["args"][1] for c in state.goal_pins or [] if c["pred"] == "in_zone" and not c.get("negate")), None)
    reached = f"The {thing} is in {zone.replace('_', ' ')}." if zone else "The goal is reached."
    if reason == "done":
        return reached if proved else "The plan is done, but not every check of the goal is proved."
    if reason == "ended_by_lead":
        said = reached if proved else "The box was not delivered." if _touched(state) else "The box was not moved."
        return f"Ended by {name or 'the lead'}. {said}"
    if reason == "object_not_found":
        return f"Ended: no {thing} was found."
    return f"Ended. {pages.entry('executive:end_reason', reason)['means']}"
