"""One function for each check of the list "check". A check gets facts and never a command, and only a fact that a sensor
saw proves anything.

Every function returns one entry of hive.proof/v1 `checks`. The common rules are the small functions in the middle of this
file and `judge`, which applies them in one order. A proof can therefore never forget one of them.
"""

from __future__ import annotations

import math
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass, field

from hive_common import pages

from . import arena, rules, shapes, worldq
from .ctx import CheckCtx
from .ids import parse_attempt_id
from .margins import Margins
from .types import LIVE_ATTEMPT_STATES, AttemptRec, Fleet, Memory, MissionView, RobotNow, TaskRec

NO_CAPTURE_TIME = ("arrival_at_desktop", "unknown")  # contracts/package/stream_card.schema.json, stamp_means
WORDS_MAX = 200  # contracts/executive/proof.schema.json
UNKNOWN = "unknown"  # the sensor of an observation that the Executive did not hear
DELIVERY = frozenset(("in_zone", "on", "color"))


@dataclass
class Job:
    """What a check may need besides its own words: whose attempt it is about, and the checks it stands with."""

    attempt_id: str = ""
    robot_id: str = ""
    checks: tuple[dict, ...] = ()
    answers: dict = field(default_factory=dict)  # facts about an object, shared by the `checks` that stand together


@dataclass(frozen=True)
class Fact:
    """What a sensor said about one check, before the common rules."""

    holds: bool  # it says what the check asks; False: it says the opposite
    captured_at: float
    evidence: tuple[dict, ...]
    words: str = ""  # what it says when it does not hold
    state: str = "observed"
    subject: str = ""  # the object it is about; a later pick, place or carry of it makes the fact void
    prop: str | None = None  # the property its stream must be able to see; None: no picture, scan or cloud behind it
    value: float | None = None
    limit: float | None = None
    unit: str | None = None


Frame = tuple[str, str, float]  # robot, stream and capture time of one picture
Predicate = Callable[..., Awaitable[dict]]  # (CheckCtx, check, anchor, Job) -> one entry of hive.proof/v1 `checks`


# ---- building an entry

def newest(observation_ids: Iterable[str]) -> str | None:
    """The newest of several ids. They count up in the world store, and not every answer sorts them the same way."""
    return max(observation_ids, key=lambda o: int(o[1:]), default=None)


def evidence(mem: Memory, observation_id: str, robot_id: str, captured_at: float) -> dict:
    """One observation as evidence. Its sensor, time and picture come from the observation itself, when it was heard."""
    heard = mem.observations.get(observation_id)
    if heard is None:
        return {"observation_id": observation_id, "robot_id": robot_id, "sensor": UNKNOWN, "captured_at": captured_at}
    made = {"observation_id": observation_id, "robot_id": heard["observer"], "sensor": heard["stream"],
            "captured_at": heard["captured_at"]}
    if heard.get("evidence", {}).get("picture_id"):
        made["has_picture"] = True
    return made


def entry(check: dict, verdict: str, anchor: float, proofs: Iterable[dict] = (), words: str = "", value: float | None = None,
          limit: float | None = None, unit: str | None = None) -> dict:
    """One line of a proof. `negate` swaps proved and failed here and nowhere else."""
    if check.get("negate") and verdict != "unproven":
        verdict = "failed" if verdict == "proved" else "proved"
        words = f"It should not be so, but it is: {check['pred']}({', '.join(check['args'])})."
    made: dict = {"check": check, "verdict": verdict, "anchor_at": anchor, "evidence": list(proofs)}
    if value is not None and not math.isfinite(value):
        value = None  # what is no number is no measurement, and the log could not hold it
    for name, number in (("value", value), ("limit", limit)):
        if number is not None:
            made[name] = round(number, 3)
    if unit and value is not None:
        made["unit"] = unit
    if verdict != "proved":
        made["words"] = (words or "There is no fresh evidence for it.")[:WORDS_MAX]
    return made


# ---- the common rules: each answers None, or one sentence that says why the fact cannot prove the check

def wrong_state(state: str) -> str | None:
    if state == "observed":
        return None
    return {"contested": "Two fresh looks disagree about it.", "stale": "The last look at it is too old.",
            "predicted": "It is only worked out, no sensor saw it."}.get(state, f"No sensor saw it; the fact is {state}.")


def before_anchor(captured_at: float, anchor: float, margins: Margins) -> str | None:
    # In milliseconds: at this size a float of seconds is off by its last digits.
    if round(captured_at - anchor - margins.number("M-delay-stream"), 3) >= 0:
        return None
    return "The newest look was taken before the event that it must follow."


def before_resume(captured_at: float, resumed_at: float) -> str | None:
    return None if captured_at > resumed_at else "The newest look is from before the Resume."


def too_old(captured_at: float, now: float, max_age_s: float) -> str | None:
    if captured_at > now + rules.CLOCK_SLACK_S:
        return "The time of the newest look lies in the future, so a clock is wrong."
    age = now - captured_at
    return None if age <= max_age_s else f"The newest look is {age:.0f} s old; {max_age_s:.0f} s are allowed."


def _stream(fleet: Fleet, robot_id: str, stream: str) -> dict | None:
    robot = fleet.robots.get(robot_id)
    return next((s for s in ((robot and robot.package) or {}).get("streams", ()) if s["id"] == stream), None)


def cannot_see(fleet: Fleet, robot_id: str, stream: str, prop: str) -> str | None:
    """A stream proves only what the robot's card says it sees. Without a known stream, any stream of the robot must see it."""
    robot = fleet.robots.get(robot_id)
    if robot is None or robot.package is None:
        return f"The card of {robot_id} is not known, so nobody knows what its sensors can prove."
    if stream == UNKNOWN:
        cards = robot.package["streams"]
    else:
        cards = [card] if (card := _stream(fleet, robot_id, stream)) else []
    return None if any(prop in card["can_prove"] for card in cards) else f"The sensor {stream} of {robot_id} cannot prove {prop}."


def no_capture_time(fleet: Fleet, robot_id: str, stream: str) -> str | None:
    card = _stream(fleet, robot_id, stream)
    if card is None or card["stamp_means"] not in NO_CAPTURE_TIME:
        return None
    return f"The stream {stream} of {robot_id} carries only the time it arrived, so nobody knows when it was taken."


def _moves_object(attempt: AttemptRec, name: str) -> bool:
    """Whether the goal picks, places or carries the object. A robot that carries it has the check that it lies on that robot."""
    goal = attempt.goal
    if name not in goal.get("targets", {}).get("objects", ()):
        return False
    if {"pick", "place"} & set(goal.get("skills_allowed", ())):
        return True
    own = f"{attempt.robot_id}/"
    return any(check["pred"] in ("on", "held_by") and check["args"][0] == name and check["args"][1].startswith(own)
               for part in ("pre", "hold") for check in goal.get(part, ()))


EMPTY = "is empty in the newest look of"  # also read back from the log: only the words tell an empty deck from a look that proves nothing


def lost_at(state: MissionView, name: str, but: str | None = None) -> float:
    """When a robot last lost the object, 0.0 when none did. What was seen of its place before that says nothing any more.
    `but`: an attempt whose loss does not count, to ask how things stood right before it."""
    ended = (a for a in state.attempts.values() if a.state not in LIVE_ATTEMPT_STATES and a.attempt_id != but)
    return max([a.state_at for a in ended if _lost(a, name)] + [at for rec in state.tasks.values() if (at := gone_from_deck(rec))], default=0.0)


def gone_from_deck(rec: TaskRec) -> float | None:
    """The look at home base showed that the box is not on the deck: the time after which the proof counted looks, else None."""
    shape = shapes.shape_of(rec.task)
    if shape is None or shape.name != "look_home" or rec.proof is None:
        return None
    return next((entry["anchor_at"] for entry in rec.proof["checks"] if entry["check"]["pred"] == "on"
                 and (entry["verdict"] == "failed" or entry["verdict"] == "unproven" and EMPTY in entry["words"])), None)


def _lost(attempt: AttemptRec, name: str) -> bool:
    """Whether the object is gone from where the robot had it or came to grip it. A look or a drive that missed it says nothing."""
    reasons = {attempt.reason, attempt.cancel_reason}
    return "OBJECT_LOST" in reasons or "OBJECT_NOT_FOUND" in reasons and _moves_object(attempt, name)


def box_at(state: MissionView, but: str | None = None) -> tuple[str | None, str | None]:
    """The robot whose jaws hold the box of the mission, or the deck that it stands on, as the proved tasks say. Both None: on
    the floor, or nobody knows, because a robot has lost it since. `but`: as in `lost_at`."""
    lost = lost_at(state, state.target, but) if state.target else 0.0
    moved = []
    for rec in state.tasks.values():
        shape = shapes.shape_of(rec.task) if rec.state == "done" else None
        attempt = state.attempts.get(rec.attempt_id or "")
        about = attempt.goal.get("targets", {}).get("objects") if attempt else None
        if shape and shape.name in ("pick", "place", "look_deck") and (not about or state.target in about):  # not the box before this one
            moved.append((attempt.state_at if attempt else 0.0, shape.name, rec.task))
    if not moved:
        return None, None
    at, name, task = max(reversed(moved), key=lambda move: move[0])  # of two at the same time the later one in the plan
    if lost and at <= lost:
        return None, None
    return (task["robot_id"], None) if name == "pick" else (None, shapes.arg(task, "on", 1))


def moved_later(state: MissionView, name: str, captured_at: float) -> str | None:
    """A robot that got its right to move after the look, for a pick, a place or a carry of the object, may have moved it."""
    for grant in state.grants.values():
        attempt = state.attempts.get(grant.holder)
        if grant.resource == "motion" and grant.given_at > captured_at and attempt and _moves_object(attempt, name):
            return f"{attempt.robot_id} was sent to move {name} after that look."
    return None


def own_look(state: MissionView, check: dict, attempt_id: str, observer: str) -> str | None:
    """Prover "observer": the look must come from another robot than the one that did the work."""
    if check["prover"] != "observer":
        return None
    actor = attempt_of(state, check, attempt_id)
    if actor is None or observer != actor.robot_id:
        return None
    return f"{observer} did the work itself; another robot must look."


def attempt_of(state: MissionView, check: dict, attempt_id: str) -> AttemptRec | None:
    """The attempt that a check follows: the newest one of its `after_task`, else the attempt itself."""
    if after := check["fresh"].get("after_task"):
        return next((a for a in reversed(state.attempts.values()) if a.task_id == after), None)
    return state.attempts.get(attempt_id)


def _needs_anchor(state: MissionView, check: dict, attempt_id: str) -> bool:
    """A before-check asks what is so now: the newest value counts, even when it is from just before the goal."""
    attempt = state.attempts.get(attempt_id)
    return not (check["fresh"]["after"] == "goal_sent" and attempt and check in attempt.goal.get("pre", ()))


def judge(c: CheckCtx, check: dict, anchor: float, job: Job, fact: Fact | None, missing: str) -> dict:
    """Applies the common rules to a fact. A fact that breaks one leaves the check unproven, never failed."""
    if fact is None:
        return entry(check, "unproven", anchor, words=missing)
    numbers = {"value": fact.value, "limit": fact.limit, "unit": fact.unit}
    anchored = _needs_anchor(c.state, check, job.attempt_id)
    max_age = c.margins.number(check["fresh"]["max_age"])
    why = wrong_state(fact.state) or (before_anchor(fact.captured_at, anchor, c.margins) if anchored else None) \
        or before_resume(fact.captured_at, c.state.resumed_at) or too_old(fact.captured_at, c.now, max_age)
    if fact.prop and not why:
        why = own_look(c.state, check, job.attempt_id, fact.evidence[0]["robot_id"])
        for proof in fact.evidence:
            why = why or cannot_see(c.fleet, proof["robot_id"], proof["sensor"], fact.prop) \
                or (no_capture_time(c.fleet, proof["robot_id"], proof["sensor"]) if anchored else None)
    if fact.subject and not why:
        why = moved_later(c.state, fact.subject, fact.captured_at)
    if why:
        return entry(check, "unproven", anchor, fact.evidence, why, **numbers)
    return entry(check, "proved" if fact.holds else "failed", anchor, fact.evidence, fact.words, **numbers)


# ---- small readers

def _max_age(c: CheckCtx, check: dict) -> float:
    return c.margins.number(check["fresh"]["max_age"])


def _turn(a: float, b: float) -> float:
    """The smaller angle between two headings."""
    return round(abs(math.remainder(a - b, math.tau)), 5)


async def _pose(c: CheckCtx, robot_id: str, max_age_s: float) -> dict | None:
    """The robot's place with the observation it rests on. A pose from the topic has no such id; then the store is asked."""
    robot = c.fleet.robots.get(robot_id)
    pose = robot.pose if robot else None
    if pose and pose.get("observation_id") and c.now - pose["captured_at"] <= max_age_s:
        return pose
    pose = await worldq.robot_pose(c.world, robot_id, max_age_s)
    return pose if pose and pose["observation_id"] else None


def slot_pose(zone: dict, near_yaw: float) -> tuple[float, float, float]:
    """The middle of a zone and its long direction. A zone has no heading, so the end nearer to `near_yaw` is taken."""
    corners = zone["corners"]
    x, y = (sum(p[axis] for p in corners) / len(corners) for axis in ("x", "y"))
    sides = [(b["x"] - a["x"], b["y"] - a["y"]) for a, b in zip(corners, corners[1:] + corners[:1], strict=True)]
    dx, dy = max(sides, key=lambda side: math.hypot(*side))
    yaw = math.atan2(dy, dx)
    return x, y, yaw if _turn(yaw, near_yaw) <= math.pi / 2 else math.remainder(yaw + math.pi, math.tau)


def _map(c: CheckCtx, pose: dict) -> str | None:
    """The map of a pose. PoseInHive.msg: a pose that names no map lies on the map of the open mission."""
    return pose["map_session"] or c.mem.map_session


async def zone_named(c: CheckCtx, name: str) -> dict | None:
    return next((z for z in c.mem.zones if z["name"] == name), None) or await worldq.zone(c.world, name)


# ---- robots

async def pose_known(c: CheckCtx, check: dict, anchor: float, job: Job = Job()) -> dict:
    robot_id, near, turn = check["args"]
    pose = await _pose(c, robot_id, _max_age(c, check))
    if pose is None:
        return judge(c, check, anchor, job, None, f"Shared perception does not know where {robot_id} is.")
    own = evidence(c.mem, pose["observation_id"], robot_id, pose["captured_at"])
    limit, limit_yaw = c.margins.number(near, robot_id), c.margins.number(turn, robot_id)
    if c.mem.map_session and _map(c, pose["pose"]) != c.mem.map_session:
        return judge(c, check, anchor, job, None, f"The place of {robot_id} lies on another map than the one of this mission.")
    if near == "M-mule-place":
        return _second_witness(c, check, anchor, job, pose, own, limit, limit_yaw)
    errors = [pose["pose"].get(name) for name in ("sigma_x_m", "sigma_y_m", "sigma_yaw_rad")]
    if None in errors or not all(0.0 <= error < math.inf for error in errors):  # an error is a size: no number and less than 0 are none
        return judge(c, check, anchor, job, None, f"Shared perception does not say how well it knows where {robot_id} is.")
    sigma, sigma_yaw = max(errors[:2]), errors[2]
    words = f"The place of {robot_id} is {pose['state']}: known to {sigma:.2f} m and {sigma_yaw:.3f} rad."
    fact = Fact(pose["state"] == "good" and sigma <= limit and sigma_yaw <= limit_yaw, own["captured_at"], (own,), words,
                prop="pose", value=sigma, limit=limit, unit="m")
    return judge(c, check, anchor, job, fact, "")


def _second_witness(c: CheckCtx, check: dict, anchor: float, job: Job, pose: dict, own: dict, limit: float,
                    limit_yaw: float) -> dict:
    """A person has put the robot down: its own place counts only when another robot sees it at the same place."""
    robot_id = check["args"][0]
    seen = [o for o in c.mem.observations.values() if o["kind"] == "pose" and o.get("subject") == robot_id
            and o["observer"] != robot_id and "yaw_rad" in o.get("pose", {})]
    if not seen:
        return entry(check, "unproven", anchor, (own,), f"No other robot has seen where {robot_id} stands.")
    other = max(seen, key=lambda o: o["captured_at"])
    a, b = pose["pose"], other["pose"]
    if pose["state"] != "good" or "yaw_rad" not in a or _map(c, a) != _map(c, b):
        return entry(check, "unproven", anchor, (own,), f"The place of {robot_id} is not usable yet.")
    apart, turned = arena.distance(a, b), _turn(a["yaw_rad"], b["yaw_rad"])
    proofs = (own, evidence(c.mem, other["observation_id"], other["observer"], other["captured_at"]))
    words = f"{robot_id} and {other['observer']} name places {apart:.2f} m and {turned:.2f} rad apart."
    # The older of the two looks counts. One that is stamped ahead of the clock must not hide behind it.
    stamps = (own["captured_at"], other["captured_at"])
    ahead = [stamp for stamp in stamps if not stamp <= c.now + rules.CLOCK_SLACK_S]
    fact = Fact(apart <= limit and turned <= limit_yaw, ahead[0] if ahead else min(stamps), proofs, words,
                prop="pose", value=apart, limit=limit, unit="m")
    return judge(c, check, anchor, job, fact, "")


async def at(c: CheckCtx, check: dict, anchor: float, job: Job = Job()) -> dict:
    robot_id, where = check["args"][:2]
    pose = await _pose(c, robot_id, _max_age(c, check))
    robot = c.fleet.robots.get(robot_id)
    flies = bool(robot and robot.package and robot.package["body"] == "multirotor")
    needed = ("yaw_rad", "z_m") if flies else ("yaw_rad",)  # hive.pose/v1 may leave both out; only a drone has a height to hold
    if pose is None or pose["state"] != "good" or any(k not in pose["pose"] for k in needed):
        return judge(c, check, anchor, job, None, f"Shared perception does not know well enough where {robot_id} is.")
    now = pose["pose"]
    if where == "{pose}":
        attempt = c.state.attempts.get(job.attempt_id)
        goal = (attempt.goal.get("pose_goal") if attempt else None) or {}
        if not goal or goal["pose"]["map_session"] != _map(c, now) or any(k not in goal["pose"] for k in needed):
            return judge(c, check, anchor, job, None, "The goal names no place on the map of now.")
        x, y, yaw, z = (goal["pose"].get(k) for k in ("x_m", "y_m", "yaw_rad", "z_m"))
    else:
        zone = await zone_named(c, where)
        if zone is None:
            return judge(c, check, anchor, job, None, f"Shared perception does not know the zone {where}.")
        (x, y, yaw), z = slot_pose(zone, now["yaw_rad"]), now.get("z_m")
    name = "M-at-tol-drone" if flies else "M-at-tol"
    off = [(arena.distance(now, {"x_m": x, "y_m": y}), c.margins.number(name, robot_id), "m"),
           (_turn(now["yaw_rad"], yaw), c.margins.number(f"{name}-yaw", robot_id), "rad")]
    if flies:
        off.append((abs(now["z_m"] - z), c.margins.number("M-at-tol-drone-z", robot_id), "m"))
    value, limit, unit = next((o for o in off if o[0] > o[1]), off[0])
    own = evidence(c.mem, pose["observation_id"], robot_id, pose["captured_at"])
    fact = Fact(value <= limit, own["captured_at"], (own,), f"{robot_id} is {value:.2f} {unit} off its place.", prop="pose",
                value=value, limit=limit, unit=unit)
    return judge(c, check, anchor, job, fact, "")


def _speed(robot: RobotNow) -> tuple[float, float] | None:
    measured = (robot.gateway or {}).get("measured", {})
    if "v_mps" not in measured or "w_radps" not in measured:
        return None
    speeds = abs(measured["v_mps"]), abs(measured["w_radps"])
    return speeds if all(map(math.isfinite, speeds)) else None  # what is no number is no speed


def still(robot: RobotNow, margins: Margins, mono: float) -> bool:
    """Every feed of the last M-still-time was slow enough, and the agent says that the robot holds still."""
    if (now := _speed(robot)) is None:
        return False
    speed, turn = now
    if speed > margins.number("M-still", robot.robot_id) or turn > margins.number("M-still-yaw", robot.robot_id):
        return False
    rested = robot.still_mono is not None and mono - robot.still_mono >= margins.number("M-still-time", robot.robot_id)
    return rested and bool(robot.heartbeat and robot.heartbeat.get("holding_still"))


async def stands_still(c: CheckCtx, check: dict, anchor: float, job: Job = Job()) -> dict:
    robot_id = check["args"][0]
    robot = c.fleet.robots.get(robot_id)
    if robot is None or (measured := _speed(robot)) is None:
        return judge(c, check, anchor, job, None, f"The gateway of {robot_id} has sent no speed.")
    speed, turn = measured
    limit, limit_yaw = c.margins.number("M-still", robot_id), c.margins.number("M-still-yaw", robot_id)
    read = {"state_read": "measured.v_mps", "robot_id": robot_id, "sensor": "odometry", "captured_at": robot.gateway["sent_at"]}
    value, bound, unit = (turn, limit_yaw, "rad/s") if turn > limit_yaw and speed <= limit else (speed, limit, "m/s")
    if unit == "rad/s":
        read["state_read"] = "measured.w_radps"
    if value <= bound and not still(robot, c.margins, c.mono):
        return entry(check, "unproven", anchor, (read,), f"{robot_id} has not stood still for long enough yet.", value, bound, unit)
    fact = Fact(value <= bound, read["captured_at"], (read,), f"{robot_id} moves.", value=value, limit=bound, unit=unit)
    return judge(c, check, anchor, job, fact, "")


async def facing(c: CheckCtx, check: dict, anchor: float, job: Job = Job()) -> dict:
    robot_id, sensor, target, least = check["args"]
    pose = await _pose(c, robot_id, _max_age(c, check))
    if pose is None or pose["state"] != "good":
        return judge(c, check, anchor, job, None, f"Shared perception does not know well enough where {robot_id} is.")
    reply = await worldq.can_see(c.world, robot_id, sensor, [{"name": target, "elsewhere": False}])
    if reply["answer"]["code"] != "ok" or not reply["expected"]:
        return judge(c, check, anchor, job, None, reply["answer"]["sentence"] or f"Nobody can say whether {robot_id} sees {target}.")
    if reply["unit"] != pages.entry("executive:margin", least).get("unit"):
        # Thirty pixels are not thirty LiDAR points.
        return judge(c, check, anchor, job, None, f"{least} does not count in {reply['unit'] or 'the unit of the answer'}.")
    seen, limit = reply["expected"][0], c.margins.number(least, robot_id)
    blocked = next(iter(reply["blocked_by"]), "")
    proof = {"world_answer": f"can_see@{reply['answer']['store_version']}", "robot_id": robot_id, "sensor": sensor,
             "captured_at": pose["captured_at"]}
    words = f"{robot_id} would see {target} with {seen} {reply['unit']}" + (f"; {blocked} stands in the way." if blocked else ".")
    fact = Fact(seen >= limit, pose["captured_at"], (proof,), words, value=seen, limit=limit, unit=reply["unit"])
    return judge(c, check, anchor, job, fact, "")


# ---- objects

async def refound(c: CheckCtx, check: dict, anchor: float, job: Job = Job()) -> dict:
    name, robot_id = check["args"]
    _, objects = await worldq.find_boxes(c.world, _max_age(c, check))
    looks = {o["name"]: look for o in objects if (look := _look_by(c, o, robot_id))}
    look = looks.get(name)
    gone = _newest_heard(c, lambda o: o["kind"] == "absence" and o.get("subject") == name and o["observer"] == robot_id)
    if gone and (look is None or gone["captured_at"] > look["captured_at"]):
        proof = evidence(c.mem, gone["observation_id"], robot_id, gone["captured_at"])
        fact = Fact(False, gone["captured_at"], (proof,), f"{robot_id} looked, and {name} is not there.", prop="presence")
        return judge(c, check, anchor, job, fact, "")
    if look is None:
        return judge(c, check, anchor, job, None, f"{robot_id} has not seen {name}.")
    found = next(o for o in objects if o["name"] == name)
    since = anchor if _needs_anchor(c.state, check, job.attempt_id) else 0.0
    near = [o["name"] for o in objects if o["name"] in looks and looks[o["name"]]["captured_at"] >= since
            and _chi_square(found["pose"], o["pose"]) <= c.margins.number("M-gate-refind")]
    if len(near) > 1:
        return entry(check, "unproven", anchor, (look,), f"{robot_id} sees more than one box there: {', '.join(near)}.")
    card = _stream(c.fleet, robot_id, look["sensor"])
    if card and card["kind"].startswith("lidar") and found["lidar_points"] < (least := c.margins.number("M-pts-min")):
        words = f"Only {found['lidar_points']} LiDAR points lie on {name}."
        return entry(check, "unproven", anchor, (look,), words, found["lidar_points"], least, "points")
    return judge(c, check, anchor, job, Fact(True, look["captured_at"], (look,), subject=name, prop="pose"), "")


def _look_by(c: CheckCtx, thing: dict, robot_id: str) -> dict | None:
    """The newest look of one robot at an object, among the facts about its place, kind and presence."""
    looks = []
    for belief in thing["beliefs"]:
        if belief["property"] not in ("pose", "class", "presence", "size") or belief["state"] != "observed":
            continue
        ids = [o for o in belief["observation_ids"]
               if (c.mem.observations[o]["observer"] == robot_id if o in c.mem.observations else belief["seen_by"] == [robot_id])]
        if ids:
            looks.append(evidence(c.mem, newest(ids), robot_id, belief["captured_at"]))
    return max(looks, key=lambda look: look["captured_at"], default=None)


def _chi_square(a: dict, b: dict) -> float:
    """How far two places are apart, measured in their own errors; the gate is a chi-square value with two degrees.

    An error that nobody names is endless: such a box cannot be told from its neighbor.
    """
    total = 0.0
    for axis in ("x", "y"):
        apart = a[f"{axis}_m"] - b[f"{axis}_m"]
        spread = sum(place.get(f"sigma_{axis}_m", math.inf) ** 2 for place in (a, b))
        total += 0.0 if apart == 0 else math.inf if spread == 0 else apart ** 2 / spread
    return total


def _newest_heard(c: CheckCtx, fits: Callable[[dict], bool]) -> dict | None:
    return max((o for o in c.mem.observations.values() if fits(o)), key=lambda o: (o["captured_at"], int(o["observation_id"][1:])),
               default=None)


def _together(check: dict, job: Job) -> bool:
    """Whether more than one check of this proof asks about the place, the surface or the color of the same object."""
    return sum(k["pred"] in DELIVERY and k["args"][0] == check["args"][0] and k["prover"] != "self" for k in job.checks) > 1


async def _beliefs(c: CheckCtx, check: dict, job: Job, name: str, relation: str = "", other: str = "") -> list[dict]:
    """The facts about an object. Checks about one object that stand together share one question, so they read one state."""
    if not _together(check, job):
        return await worldq.relations(c.world, name, _max_age(c, check), relation, other)
    if name not in job.answers:
        job.answers[name] = await worldq.relations(c.world, name, _max_age(c, check))
    return job.answers[name]


async def _picture(c: CheckCtx, check: dict, job: Job, beliefs: list[dict]) -> Frame | None:
    """The newest color picture that shows place, surface and color of the delivered object at once.

    A belief names every look that it rests on, so a later look of another sensor that says the same does not hide the
    picture. A later look that says something else does: then None, and the newest look counts as everywhere.
    """
    name = check["args"][0]
    asked = {k["pred"]: k["args"][1] for k in job.checks
             if k["pred"] in DELIVERY and k["args"][0] == name and k["prover"] != "self" and not k.get("negate")}
    if set(asked) != DELIVERY:
        return None
    wanted = {("on", asked["on"]), ("in", asked["in_zone"]), ("color", asked["color"])}
    frames = {said: {_frame(o) for b in beliefs if _said(b) == said for i in b["observation_ids"] if (o := c.mem.observations.get(i))}
              for said in wanted}
    shared = [frame for frame in set.intersection(*frames.values())
              if (card := _stream(c.fleet, *frame[:2])) and card["kind"] == "color_camera"]
    if not shared:
        return None
    best = max(shared, key=lambda frame: frame[2])
    later = [o for o in c.mem.observations.values() if o["captured_at"] > best[2]]
    if any(o["kind"] == "absence" and o.get("subject") in (name, asked["on"]) for o in later):
        return None
    for kind, value in [_said(b) for b in beliefs if b["captured_at"] > best[2]] + [_said(o) for o in later if o.get("subject") == name]:
        if kind == "color" and value != asked["color"] or kind in ("on", "held_by") and value != asked["on"] \
                or kind == "in" and await _apart(c, asked["in_zone"], value):
            return None
    return best


def _frame(seen: dict) -> Frame:
    return seen["observer"], seen["stream"], seen["captured_at"]


def _said(fact: dict) -> tuple[str, str]:
    """What a belief or an observation says: (color, red) or (on, mule-01/deck)."""
    return fact.get("property") or fact.get("relation", ""), fact.get("value") or fact.get("other", "")


def _belief_fact(c: CheckCtx, belief: dict, holds: bool, words: str, prop: str, picture: Frame | None = None, **numbers: object) -> Fact | None:
    """`picture`: the look to take when the belief rests on it, instead of the newest one."""
    ids = belief["observation_ids"]
    if (observation_id := newest([o for o in ids if o in c.mem.observations and _frame(c.mem.observations[o]) == picture] or ids)) is None:
        return None
    if observation_id not in c.mem.observations and not belief["seen_by"]:
        return None  # nobody is named who saw it, and evidence needs a robot
    proof = evidence(c.mem, observation_id, (belief["seen_by"] or [""])[0], belief["captured_at"])
    # The belief is as old as the look it rests on, whatever the store says. A time ahead of the clock must not hide behind the other.
    stamps = (belief["captured_at"], proof["captured_at"])
    ahead = [stamp for stamp in stamps if not stamp <= c.now + rules.CLOCK_SLACK_S]
    return Fact(holds, ahead[0] if ahead else min(stamps), (proof,), words, belief["state"], belief["subject"], prop, **numbers)


async def related(c: CheckCtx, check: dict, anchor: float, job: Job = Job()) -> dict:
    """on and in_zone. Gap and overlap were measured by the filter of shared perception; its verdict is passed on."""
    name, other = check["args"]
    relation = "on" if check["pred"] == "on" else "in"
    known = await _beliefs(c, check, job, name, relation, other)
    beliefs = [b for b in known if b["relation"] == relation]
    beliefs.sort(key=lambda b: b["captured_at"], reverse=True)
    if found := next((b for b in beliefs if b["value"] == other), None):
        fact = _belief_fact(c, found, True, "", "pose", await _picture(c, check, job, known))
        return judge(c, check, anchor, job, fact, f"No look stands behind {name} {relation} {other}.")
    for belief in beliefs:
        if relation == "on" or await _apart(c, other, belief["value"]):
            words = f"{name} is {relation} {belief['value']}, not {relation} {other}."
            return judge(c, check, anchor, job, _belief_fact(c, belief, False, words, "pose"), words)
    empty_look = _newest_heard(c, lambda o: o["kind"] == "absence" and o.get("subject") == other and o["captured_at"] >= anchor)
    if empty_look is None:
        return entry(check, "unproven", anchor, words=f"No robot has seen {name} {relation} {other} since then.")
    same = [o for o in c.mem.observations.values() if o["kind"] == "absence" and o.get("subject") == other
            and o["captured_at"] == empty_look["captured_at"]]
    proofs = [evidence(c.mem, o["observation_id"], o["observer"], o["captured_at"])
              for o in sorted(same, key=lambda o: int(o["observation_id"][1:]))]
    sensors = " and ".join(dict.fromkeys(p["sensor"].replace("_", " ") for p in proofs))
    return entry(check, "unproven", anchor, proofs, f"{other} {EMPTY} {proofs[0]['robot_id']} ({sensors}).")


async def _apart(c: CheckCtx, a: str, b: str) -> bool:
    """Whether two zones cannot hold one thing at the same time: both are known and their outlines do not touch."""
    zones = [await zone_named(c, name) for name in (a, b)]
    if not all(zone and zone["corners"] for zone in zones):
        return False
    spans = [[(min(p[k] for p in z["corners"]), max(p[k] for p in z["corners"])) for k in ("x", "y")] for z in zones]
    return any(low_a > high_b or low_b > high_a for (low_a, high_a), (low_b, high_b) in zip(*spans, strict=True))


async def color(c: CheckCtx, check: dict, anchor: float, job: Job = Job()) -> dict:
    name, word = check["args"]
    name = c.state.target or name if name == "target" else name
    if name == "target":
        return judge(c, check, anchor, job, None, "Red is not tied to one box yet.")
    if _together(check, job):
        beliefs = await _beliefs(c, check, job, name)
    else:
        found = await worldq.find_named(c.world, name, _max_age(c, check))
        beliefs = found["beliefs"] if found else []
    belief = max((b for b in beliefs if b["property"] == "color"), key=lambda b: b["captured_at"], default=None)
    if belief is None:
        return judge(c, check, anchor, job, None, f"No robot has seen the color of {name} since then.")
    fact = _belief_fact(c, belief, belief["value"] == word, f"{name} is {belief['value']}, not {word}.", "color",
                        await _picture(c, check, job, beliefs), value=belief["confidence"], limit=rules.RELATION_CONFIDENCE, unit="score")
    if fact is None:
        return judge(c, check, anchor, job, None, f"No look stands behind the color of {name}.")
    if not rules.RELATION_CONFIDENCE <= belief["confidence"] <= 1.0:  # also what is no number
        return entry(check, "unproven", anchor, fact.evidence, f"The color of {name} is not sure enough.", fact.value, fact.limit, fact.unit)
    box = c.mem.observations.get(fact.evidence[0]["observation_id"], {}).get("evidence", {}).get("pixel_box")
    if box and box[2] < (least := c.margins.number("M-px-min")):
        words = f"{name} is only {box[2]} pixels wide in the picture."
        return entry(check, "unproven", anchor, fact.evidence, words, box[2], least, "pixels")
    return judge(c, check, anchor, job, fact, "")


# ---- places

async def empty(c: CheckCtx, check: dict, anchor: float, job: Job = Job()) -> dict:
    region = check["args"][0]
    if region.endswith(".last_spot"):
        return await _last_spot(c, check, anchor, job, region.removesuffix(".last_spot"))
    absent = _newest_heard(c, lambda o: o["kind"] == "absence" and o.get("subject") == region)
    full = _newest_heard(c, lambda o: o["kind"] == "relation" and o.get("other") == region)
    look = max((o for o in (absent, full) if o), key=lambda o: o["captured_at"], default=None)
    if look is None:
        return judge(c, check, anchor, job, None, f"Nobody has looked at {region} yet.")
    proof = evidence(c.mem, look["observation_id"], look["observer"], look["captured_at"])
    words = f"{look.get('subject', 'Something')} is {look.get('relation', 'on')} {region}."
    return judge(c, check, anchor, job, Fact(look is absent, look["captured_at"], (proof,), words, prop="presence"), "")


async def _last_spot(c: CheckCtx, check: dict, anchor: float, job: Job, name: str) -> dict:
    seen = _newest_heard(c, lambda o: o["kind"] in ("detection", "pose") and o.get("subject") == name and o["captured_at"] < anchor
                         and "length_m" in o.get("size", {}))
    if seen is None:
        return judge(c, check, anchor, job, None, f"The Executive did not hear where {name} stood before.")
    half = max(seen["size"]["length_m"], seen["size"].get("width_m", 0.0)) / 2
    x, y = seen["pose"]["x_m"], seen["pose"]["y_m"]
    corners = [{"x": x + dx * half, "y": y + dy * half, "z": 0.0} for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    return await _covered(c, check, anchor, job, corners=corners)


async def clear(c: CheckCtx, check: dict, anchor: float, job: Job = Job()) -> dict:
    zone, *allowed = check["args"]
    grow = c.margins.number("M-pad") if zone.endswith("landing_pad") else 0.0
    return await _covered(c, check, anchor, job, zone=zone, grow_m=grow, except_names=allowed)


async def _covered(c: CheckCtx, check: dict, anchor: float, job: Job, **area: object) -> dict:
    """Free only when the whole area was looked at since the anchor and nothing stood in it."""
    since = max(c.now - _max_age(c, check), c.state.resumed_at)
    if _needs_anchor(c.state, check, job.attempt_id):
        since = max(since, anchor + c.margins.number("M-delay-stream"))
    reply = await worldq.coverage(c.world, seen_after=since, **area)
    if reply["answer"]["code"] != "ok":
        return judge(c, check, anchor, job, None, reply["answer"]["sentence"] or "Shared perception gave no answer about the place.")
    limit, share = c.margins.number("M-coverage"), reply["seen_share"]
    proof = _world_answer("coverage", reply["answer"], job, reply["oldest_look_at"] or reply["answer"]["answered_at"])
    if proof["captured_at"] > c.now + rules.CLOCK_SLACK_S:
        return entry(check, "unproven", anchor, (proof,), "The time of the looks at the place lies in the future, so a clock is wrong.")
    if reply["oldest_look_at"] and not reply["oldest_look_at"] >= since:  # also a time that is no number
        return entry(check, "unproven", anchor, (proof,), "The answer about the place rests on a look from before the time asked for.")
    if not reply["inside"] and (not limit <= share <= 1.0 or not reply["is_clear"]):  # also a share that is no number
        return entry(check, "unproven", anchor, (proof,), f"Only {share:.0%} of the place was looked at.", share, limit, "share")
    words = f"In the place: {', '.join(reply['inside'])}."
    return entry(check, "failed" if reply["inside"] else "proved", anchor, (proof,), words, share, limit, "share")


async def mapped(c: CheckCtx, check: dict, anchor: float, job: Job = Job()) -> dict:
    """A map grows over the whole lap, so its looks may be older than the end of the drive; the answer may not."""
    zone, least = check["args"]
    reply = await worldq.coverage(c.world, zone=zone)
    if reply["answer"]["code"] != "ok":
        return judge(c, check, anchor, job, None, reply["answer"]["sentence"] or f"Shared perception has no map of {zone}.")
    limit, share = c.margins.number(least), reply["seen_share"]
    if not 0.0 <= share <= 1.0:
        return judge(c, check, anchor, job, None, f"Shared perception gave no share of {zone} that is a number from 0 to 1.")
    proof = _world_answer("coverage", reply["answer"], job, reply["answer"]["answered_at"])
    fact = Fact(share >= limit, proof["captured_at"], (proof,), f"The map covers {share:.0%} of {zone}.", value=share, limit=limit,
                unit="share")
    return judge(c, check, anchor, job, fact, "")


def _world_answer(service: str, head: dict, job: Job, captured_at: float) -> dict:
    """Evidence that rests on many looks. The answer names no sensor, so the sensor stays unknown."""
    return {"world_answer": f"{service}@{head['store_version']}", "robot_id": job.robot_id, "sensor": UNKNOWN,
            "captured_at": captured_at}


# ---- the tie between red and one box, the floor, the end

async def bound(c: CheckCtx, check: dict, anchor: float, job: Job = Job()) -> dict:
    """Whether red is tied to one box. After an accept or a confirm the same match is not asked again.

    Two red boxes make it "failed", and nothing else does: no further look can say which one is meant. A check that names a box
    instead of "target" says it.
    """
    attempt = c.state.attempts.get(job.attempt_id)
    observe = attempt is not None and attempt.kind == "observe"
    settled = c.mem.replies.get(f"match_of:{job.attempt_id}")
    if settled:
        return _tied(c, check, anchor, settled["match"], settled["store_version"])
    if observe and attempt.goal.get("targets", {}).get("objects"):  # only the look at the box that the rover points at names one
        return await _confirm(c, check, anchor, job)
    reply = await worldq.match(c.world, "read")
    match = reply["match"]
    if reply["answer"]["code"] != "ok" or not match:
        return judge(c, check, anchor, job, None, reply["answer"]["sentence"] or "Shared perception has tied red to no box yet.")
    if why := _old_match(c, check, match, anchor, job):
        return entry(check, "unproven", anchor, words=why)
    c.mem.last_match = match
    c.mem.last_looks = [look | {"store_version": reply["answer"]["store_version"]} for look in reply["looks"]]
    c.mem.replies[f"match:{match['match_id']}"] = job.attempt_id
    named = check["args"][0]
    if named == "target" and (two := _two_red(c, attempt, anchor)):
        places = " and ".join(f"at x {o['pose']['x_m']:.2f}, y {o['pose']['y_m']:.2f}" for o in two)
        return entry(check, "failed", anchor, [evidence(c.mem, o["observation_id"], o["observer"], o["captured_at"]) for o in two],
                     f"Two red boxes stand on the floor: {places}.")
    if named != "target" and match.get("object", named) != named:
        return entry(check, "unproven", anchor, _red(c, match), f"The newest match names {match['object']}, not {named}.")
    if match["result"] != "bound" or _other_pattern(match):
        return entry(check, "unproven", anchor, _red(c, match) if observe else (), _match_words(match))
    broken = [r for r in arena.from_match(match, c.state.arena, c.margins) if r["verdict"] != "proved"]
    if match["layout"] == "failed" or broken:
        if match["layout"] != "failed":
            await worldq.match(c.world, "refuse", match["match_id"])
        rule = f": rule {broken[0]['rule']}. {broken[0]['words']}" if broken else "."
        return entry(check, "unproven", anchor, _red(c, match), f"The floor in that picture does not fit the rules{rule}")
    return await _settle(c, check, anchor, job, "accept", match["match_id"])


def _two_red(c: CheckCtx, attempt: AttemptRec | None, anchor: float) -> tuple[dict, dict] | None:
    """Two red things that the looks of this attempt show too far apart to be one box, or None. The newest look comes first."""
    since = attempt.sent_at if attempt else anchor
    seen = sorted((o for o in c.mem.observations.values() if o.get("property") == "color" and o.get("value") == "red" and "pose" in o
                   and o["captured_at"] >= since), key=lambda o: o["captured_at"], reverse=True)
    one_box = c.margins.number("M-gate-map")
    return next(((a, b) for i, a in enumerate(seen) for b in seen[i + 1:]
                 if math.dist((a["pose"]["x_m"], a["pose"]["y_m"]), (b["pose"]["x_m"], b["pose"]["y_m"])) > one_box), None)


async def _confirm(c: CheckCtx, check: dict, anchor: float, job: Job) -> dict:
    """The rover stands in front of one box, and the drone looks which box that is. It settles the last open match."""
    last = c.mem.last_match
    if not last:  # a restart lost the note
        last = (await worldq.match(c.world, "read"))["match"]
    if not last or last["result"] != "ambiguous" or not last.get("nearest"):
        return judge(c, check, anchor, job, None, "There is no open match that this look could settle.")
    return await _settle(c, check, anchor, job, "confirm", last["match_id"], last["nearest"]["object"])


async def _settle(c: CheckCtx, check: dict, anchor: float, job: Job, action: str, match_id: str, name: str = "") -> dict:
    """Tells shared perception that the match counts, or asks it to look again. Its answer is the fact, not our wish."""
    reply = await worldq.match(c.world, action, match_id, name)
    head, match = reply["answer"], reply["match"]
    if head["code"] != "ok" or not match:
        return judge(c, check, anchor, job, None, head["sentence"] or "Shared perception did not take the match.")
    if action == "confirm" and (why := _old_match(c, check, match, anchor, job)):
        return entry(check, "unproven", anchor, words=why)
    if match["result"] != "bound" or match["layout"] != "passed":
        words = _match_words(match) if match["result"] != "bound" else "Shared perception has not stored the box as red."
        return entry(check, "unproven", anchor, _red(c, match), words)
    c.mem.last_match, c.mem.last_looks = match, []
    c.mem.replies[f"match_of:{job.attempt_id}"] = {"match": match, "store_version": head["store_version"]}
    return _tied(c, check, anchor, match, head["store_version"])


def _tied(c: CheckCtx, check: dict, anchor: float, match: dict, store_version: int) -> dict:
    proofs = _red(c, match, store_version)
    if why := cannot_see(c.fleet, proofs[0]["robot_id"], proofs[0]["sensor"], "color"):
        return entry(check, "unproven", anchor, proofs, why)
    apart = match.get("nearest", {}).get("distance_m")
    limit = None if apart is None else c.margins.number("M-gate-bind")
    return entry(check | {"args": [check["args"][0], match["object"]]}, "proved", anchor, proofs, value=apart, limit=limit, unit="m")


def _old_match(c: CheckCtx, check: dict, match: dict, anchor: float, job: Job) -> str | None:
    """The common rules for the picture of a match, and: a match that an earlier attempt has read is not a new look."""
    reader = c.mem.replies.get(f"match:{match['match_id']}", job.attempt_id)
    if reader != job.attempt_id:
        return f"There is no new match since the one of {parse_attempt_id(reader)[2]}."
    taken = match["captured_at"]
    return before_anchor(taken, anchor, c.margins) or before_resume(taken, c.state.resumed_at) \
        or too_old(taken, c.now, _max_age(c, check))


def _other_pattern(match: dict) -> str | None:
    """The box that the pattern of the boxes names, when it is not the one under the red patch. A match needs no pattern."""
    nearest, pattern = match.get("nearest", {}).get("object"), match.get("pattern", {}).get("object")
    return pattern if nearest and pattern != nearest else None


def _match_words(match: dict) -> str:
    nearest = match.get("nearest", {}).get("object")
    if match["result"] in ("bound", "ambiguous") and (other := _other_pattern(match)):
        return f"The nearest box is {nearest}, but the pattern of all boxes names {other}."
    return {"ambiguous": "Two boxes fit the red patch." if nearest else "The red patch has no place on the map yet.",
            "not_visible_to_rover": "The rover sees no box where the drone sees red.",
            "ruled_out": f"The drone sees that {match.get('object') or nearest or 'that box'} is not the red one."}[match["result"]]


def _red(c: CheckCtx, match: dict, store_version: int | None = None) -> list[dict]:
    """The look that saw red: the red fact about the box when it is known, else the red patch that the match rests on.

    The accept writes the red fact as the next entry of the store. When its answer has read exactly one entry more than the
    match, that entry is this fact.
    """
    if not match.get("red_observation_id"):
        return []
    fact = _newest_heard(c, lambda o: o.get("property") == "color" and match.get("object") and o.get("subject") == match["object"]
                         and o["captured_at"] == match["captured_at"])
    patch = evidence(c.mem, match["red_observation_id"], match["color_seen_by"], match["captured_at"]) | {"has_picture": True}
    if fact:
        return [patch | {"observation_id": fact["observation_id"]}]
    if store_version is not None and store_version == int(match["match_id"][1:]) + 1:
        return [patch | {"observation_id": f"o{store_version}"}]
    return [patch]


async def arena_ok(c: CheckCtx, check: dict, anchor: float, job: Job = Job()) -> dict:
    """The newest report of the floor. A report of the picture repeats the rules of the map, so it counts as well."""
    report = c.state.arena
    if report is None or report["rules_id"] != check["args"][0]:
        return judge(c, check, anchor, job, None, "The floor has not been checked yet.")
    mapper = next((r.robot_id for r in c.fleet.robots.values() if r.package and "map_area" in {s["skill"] for s in r.package["skills"]}),
                  job.robot_id)
    proofs = [evidence(c.mem, o, mapper, report["made_at"]) for o in report["observation_ids"]]
    if _needs_anchor(c.state, check, job.attempt_id) and report["made_at"] < anchor:
        # A report from before the event says how the floor was, not how it is now.
        return entry(check, "unproven", anchor, proofs, "The floor has not been checked since then.")
    if why := too_old(report["made_at"], c.now, _max_age(c, check)):
        return entry(check, "unproven", anchor, proofs, why)
    broken = [r["words"] for r in report["rules"] if r["verdict"] != "proved"]
    return entry(check, report["verdict"], anchor, proofs, " ".join(broken))


async def saved(c: CheckCtx, check: dict, anchor: float, job: Job = Job()) -> dict:
    reply = c.mem.close_answer
    if reply is None:
        return judge(c, check, anchor, job, None, "The mission files are not saved yet.")
    head = reply["answer"]
    done = head["code"] == "ok" and bool(reply["contents_file"])
    verdict = "proved" if done else "failed" if head["code"] == "save_failed" else "unproven"
    words = head["sentence"] or "Shared perception did not say that the files are saved."
    return entry(check, verdict, anchor, (_world_answer("close_mission", head, job, head["answered_at"]),), words)


async def only_the_agent(c: CheckCtx, check: dict, anchor: float, job: Job = Job()) -> dict:
    return entry(check, "unproven", anchor, words=f"Only the agent of the robot can prove {check['pred']}.")


def one_frame(fleet: Fleet, entries: list[dict]) -> str | None:
    """The delivery is proved by one picture: place, surface and color must rest on one frame of the drone's color camera."""
    three = [e for e in entries if e["check"]["pred"] in DELIVERY and e["check"]["prover"] != "self"]
    if {e["check"]["pred"] for e in three} != DELIVERY or any(e["verdict"] != "proved" for e in three):
        return None
    frames = {(p["robot_id"], p["sensor"], p["captured_at"]) for e in three for p in e["evidence"][:1]}
    if len(frames) > 1:
        return "Place, surface and color rest on different pictures; one picture must show all three."
    robot_id, stream, _ = frames.pop()
    card = _stream(fleet, robot_id, stream)
    return None if card and card["kind"] == "color_camera" else "Place, surface and color must come from a color picture."


TABLE: dict[str, Predicate] = {
    "pose_known": pose_known, "at": at, "refound": refound, "still": stands_still, "facing": facing, "on": related,
    "in_zone": related, "color": color, "empty": empty, "clear": clear, "mapped": mapped, "bound": bound, "arena_ok": arena_ok,
    "saved": saved, "docked": only_the_agent, "held_by": only_the_agent, "located": only_the_agent, "class": only_the_agent,
    "airborne": only_the_agent, "landed": only_the_agent,
}
AGENT_ONLY = frozenset(pred for pred, test in TABLE.items() if test is only_the_agent)


def by_the_executive(check: dict) -> bool:
    """Whether the Executive itself proves this check of a task. Only such a proof counts for the goal of the mission."""
    return check["prover"] != "self" and check["pred"] not in AGENT_ONLY
