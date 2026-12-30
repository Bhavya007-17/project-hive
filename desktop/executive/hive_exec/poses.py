"""Asks shared perception for places, picks one and claims it. Also the views that a person asks for.

A claim is a plan and no fact. It keeps other robots off the way until the task is over.
"""

from __future__ import annotations

import math
from pathlib import Path

from . import rules, worldq
from .arena import distance, mapped_boxes, robot_with
from .ctx import Ctx
from .errors import NotFound, Refused
from .ids import parse_attempt_id
from .predicates import slot_pose
from .shapes import FLYING, find_of, shape_of
from .types import Shape

COLOR_STREAM = "color"  # contracts/mission/mission.jsonl, propose_pose for the drone
REACH_PLACES = 3  # the same, propose_pose with purpose reach
LOOK_POINT_CLEAR_M = 0.3  # the same, case two-boxes-fit, t6
LOOK_DOWN_CLEAR_M = 1.0  # the same, t18
SHARED_BOXES = 3  # contracts/perception/match.schema.json, pattern.shared_boxes: "At least 3 to pass"
PICTURES = 4  # chosen: as many kept pictures as fit beside each other
WATCH_HZ = 1.0  # contracts/perception/srv/Watch.srv: at most 1


# ---- picking a place

async def pick(ctx: Ctx, task: dict, shape: Shape) -> dict | None:
    """The best place that nobody has claimed, as a PlaceOption with the `store_version` of the answer it came from.

    None: there is no place now. A place that `claim` found taken is left out until every offered place was tried.
    """
    if shape.name == "look_bound" and ctx.mem.last_looks:
        # Shared perception has already said where a new look would help.
        places, version = ctx.mem.last_looks[:1], None
    else:
        question = await _question(ctx, task, shape)
        if question is None:
            return None
        reply = await worldq.propose(ctx.world, task["robot_id"], **question)
        if shape.name == "look_bound" and reply["answer"]["code"] == "no_pose":
            # The boxes stand too far apart for that. This picture may leave the target open as well, and then the plan goes on.
            reply = await worldq.propose(ctx.world, task["robot_id"], **question | {"targets": question["targets"][:2]})
        if reply["answer"]["code"] != "ok":
            return None
        places, version = reply["places"], reply["answer"]["store_version"]
    taken = ctx.mem.replies.get(_taken(task["task_id"]), [])
    place = next((p for p in places if _spot(p) not in taken), None)
    if place is None:
        ctx.mem.replies.pop(_taken(task["task_id"]), None)
        ctx.mem.poses.pop(task["task_id"], None)
        if version is None:
            ctx.mem.last_looks = []  # the one hint is taken; next time the question is asked
        return None
    ctx.mem.poses[task["task_id"]] = place = place | ({} if version is None else {"store_version": version})
    return place


def _taken(task_id: str) -> str:
    return f"taken:{task_id}"


def _spot(place: dict) -> tuple[float, float, float | None]:
    return place["pose"]["x_m"], place["pose"]["y_m"], place["pose"].get("z_m")


def _args(task: dict, pred: str) -> list[str] | None:
    return next((check["args"] for check in task.get("success", ()) if check["pred"] == pred), None)


async def _question(ctx: Ctx, task: dict, shape: Shape) -> dict | None:
    """What to ask for a kind of task. None when a name is not known yet."""
    rover, mule = robot_with(ctx.fleet, "wheeled_base_with_arm"), robot_with(ctx.fleet, "wheeled_base")
    likely = ((ctx.mem.last_match or {}).get("nearest") or {}).get("object")
    named = next((args[0] for pred in ("refound", "in_zone", "on") if (args := _args(task, pred))), "target")
    box = ctx.state.target if named == "target" else named
    deck = (_args(task, "on") or [None, f"{mule}/deck" if mule else None])[1]
    least = int(ctx.margins.number("M-px-min"))
    ask: dict = {}
    targets: list[str | None]
    match shape.name:
        case "look_bound":
            targets = [rover, *await _around_target(ctx, task)]
        case "look_point":
            targets, ask = [likely], {"min_clearance_m": LOOK_POINT_CLEAR_M, "max_count": REACH_PLACES}
        case "look_confirm":
            targets = [likely, rover]
        case "drive":
            targets, ask = [box], {"max_count": REACH_PLACES}
        case "dock":
            targets = [(_args(task, "docked") or [None, rover])[1]]
        case "look_home":
            targets, ask = [box, deck, (_args(task, "in_zone") or [None, None])[1]], {"min_clearance_m": LOOK_DOWN_CLEAR_M}
        case "look_deck":
            targets, ask = [box, deck], {"min_clearance_m": LOOK_DOWN_CLEAR_M}
        case _:
            return None
    if any(target is None for target in targets):
        return None
    purpose = {"look_point": "reach", "drive": "reach", "dock": "beside"}.get(shape.name, "hover_view")
    if purpose == "hover_view":
        ask |= {"stream": COLOR_STREAM, "min_expected": least}
    return {"purpose": purpose, "targets": targets, **ask}


async def _around_target(ctx: Ctx, task: dict) -> list[str | None]:
    """The target where it was seen last, and the mapped boxes nearest to it: as many as a match needs to compare them."""
    seen = await worldq.find_target(ctx.world, ctx.state.target or "", find_of(task, ctx.state))
    if seen is None:
        return [None]
    boxes = await mapped_boxes(ctx.world, ctx.margins)
    near = sorted(boxes, key=lambda box: distance(box["pose"], seen["pose"]))[:SHARED_BOXES]
    return list(dict.fromkeys([seen["name"], *(box["name"] for box in near)]))


def pose_goal(place: dict, store_version: int) -> dict:
    """The `pose_goal` of a goal: where to go, how exactly, and which state of the world the place comes from."""
    return {"pose": dict(place["pose"]), "tolerance_m": place["tolerance_m"], "tolerance_yaw_rad": place["tolerance_yaw_rad"],
            "store_version": store_version}


# ---- claims

def _bare(pose: dict) -> dict:
    """A place to go to has no error of its own. A height or a heading that the pose does not name stays left out."""
    known = {name: pose[name] for name in ("map_session", "x_m", "y_m", "z_m", "yaw_rad") if name in pose}
    return known | {"sigma_x_m": 0.0, "sigma_y_m": 0.0, "sigma_yaw_rad": 0.0}


def _plan(ctx: Ctx, kind: str, attempt_id: str, robot_id: str, poses: list[dict], replaces: str = "") -> dict:
    """The Plan message. Its id names the attempt, so that a restart finds it again: the log holds every attempt."""
    look = kind == "look_spot"
    valid_s = rules.LOOK_VALID_S if look else rules.HANDOFF_VALID_S if kind == "handoff_spot" else rules.PATH_VALID_S
    return {"plan_id": f"{attempt_id}-{kind}", "kind": kind, "state": "active", "robot_id": robot_id,
            "task_id": parse_attempt_id(attempt_id)[2], "poses": poses,
            "half_width_m": rules.LOOK_HALF_WIDTH_M if look else rules.PATH_HALF_WIDTH_M, "z_min_m": 0.0,
            "z_max_m": rules.LOOK_Z_M if look else rules.PATH_Z_M,
            "valid_until_mono_s": ctx.clock.mono() + valid_s, "replaces": replaces}


def _has_way(task: dict, place: dict | None) -> bool:
    """False: the robot keeps its place, or finds its way step by step, so there is nothing to claim."""
    slot = _args(task, "at")
    return place is not None or (slot is not None and slot[1] != "{pose}")


def _spot_beside(place: dict) -> dict:
    """Where the mule stands after it has closed the gap to the rover."""
    yaw = place["yaw_rad"]
    return place | {"x_m": round(place["x_m"] + rules.DOCK_CLOSE_M * math.cos(yaw), 3),
                    "y_m": round(place["y_m"] + rules.DOCK_CLOSE_M * math.sin(yaw), 3)}


async def _here(ctx: Ctx, robot_id: str) -> dict | None:
    robot = ctx.fleet.robots.get(robot_id)
    now = (robot.pose if robot else None) or await worldq.robot_pose(ctx.world, robot_id, ctx.margins.number("M-age-telemetry"))
    return _bare(now["pose"]) if now else None


async def _slot(ctx: Ctx, task: dict, here: dict) -> dict | None:
    """Where a drive to a zone slot ends. The robot drives in forward, so it ends in the direction it comes in."""
    name = (_args(task, "at") or ["", "{pose}"])[1]
    if name == "{pose}":
        return None
    zone = next((z for z in ctx.mem.zones if z["name"] == name), None) or await worldq.zone(ctx.world, name)
    if zone is None:
        return None
    middle_x, middle_y, _ = slot_pose(zone, 0.0)
    x, y, yaw = slot_pose(zone, math.atan2(middle_y - here["y_m"], middle_x - here["x_m"]))
    return here | {"x_m": round(x, 3), "y_m": round(y, 3), "yaw_rad": round(yaw, 3)}


async def claim(ctx: Ctx, attempt_id: str, place: dict | None, shape: Shape) -> bool:
    """Writes the way or the spot of the coming attempt into shared perception. False: it is not ours, so take the next place or wait."""
    task_id = parse_attempt_id(attempt_id)[2]
    task = ctx.state.tasks[task_id].task
    robot_id = task["robot_id"]
    if not _has_way(task, place):
        return True
    here = await _here(ctx, robot_id)
    if here is None:
        return False
    end = _bare(place["pose"]) if place else await _slot(ctx, task, here)
    if end is None or (shape.name == "dock" and "yaw_rad" not in end):  # the spot beside the rover lies ahead of the place
        return False
    left_open = next((plan for plan in ctx.mem.claims.values() if plan["robot_id"] == robot_id), None)
    replaces = left_open["plan_id"] if left_open else ""
    robot = ctx.fleet.robots.get(robot_id)
    if robot and robot.package and robot.package["body"] == "multirotor":
        plans = [_plan(ctx, "look_spot", attempt_id, robot_id, [end | {"z_m": 0.0}], replaces)]
    else:
        plans = [_plan(ctx, "path", attempt_id, robot_id, [here, end], replaces)]
    beside = ctx.mem.replies.get(_beside(robot_id))
    if shape.name == "dock":
        plans.append(_plan(ctx, "handoff_spot", attempt_id, robot_id, [_spot_beside(end)], beside["plan_id"] if beside else ""))
    elif beside:
        # The robot leaves the spot beside the rover, so the spot ends together with the way out.
        plans.append(beside | {"state": "done", "valid_until_mono_s": plans[0]["valid_until_mono_s"]})
    reply = await worldq.write_plans(ctx.world, plans)
    if reply["answer"]["code"] != "ok":
        if reply["answer"]["code"] == "spot_taken" and place:
            ctx.mem.replies.setdefault(_taken(task_id), []).append(_spot(place))
        return False
    ctx.mem.replies.pop(_taken(task_id), None)
    for old in [name for name, plan in ctx.mem.claims.items() if plan["plan_id"] == replaces]:
        del ctx.mem.claims[old]
    ctx.mem.claims[task_id] = plans[0]
    if shape.name == "dock":
        ctx.mem.replies[_beside(robot_id)] = plans[1]
    else:
        ctx.mem.replies.pop(_beside(robot_id), None)
    return True


def _beside(robot_id: str) -> str:
    """The open handoff spot of a robot. It outlives the claim of its dock task, so it is not in `mem.claims`."""
    return f"handoff_spot:{robot_id}"


def remember(ctx: Ctx) -> None:
    """After a restart: the claims that the attempts in the log have left open, so that the next one of the robot replaces them.

    A claim of a finished task was closed. Its last pose is enough here: the same id again changes only the state.
    """
    for attempt in ctx.state.attempts.values():  # oldest first
        rec, robot_id, place = ctx.state.tasks.get(attempt.task_id), attempt.robot_id, attempt.goal.get("pose_goal")
        shape = shape_of(rec.task) if rec else None
        if shape is None or not _has_way(rec.task, place):
            continue
        ends = [_bare(place["pose"])] if place else []
        if rec.state not in ("done", "failed", "skipped"):
            kind = "look_spot" if shape.name in FLYING else "path"
            ctx.mem.claims[attempt.task_id] = _plan(ctx, kind, attempt.attempt_id, robot_id, ends)
        if shape.name == "dock":
            ctx.mem.replies[_beside(robot_id)] = _plan(ctx, "handoff_spot", attempt.attempt_id, robot_id, [_spot_beside(ends[0])])
        else:
            ctx.mem.replies.pop(_beside(robot_id), None)


async def close_claim(ctx: Ctx, task_id: str) -> None:
    """Ends the claim of a task: done when its attempt was completed, else canceled."""
    plan = ctx.mem.claims.get(task_id)
    if plan is None:
        return
    record = ctx.state.tasks.get(task_id)
    attempt = ctx.state.attempts.get(record.attempt_id) if record and record.attempt_id else None
    valid_s = rules.LOOK_VALID_S if plan["kind"] == "look_spot" else rules.PATH_VALID_S
    ended = plan | {"state": "done" if attempt and attempt.state == "completed" else "cancelled",
                    "valid_until_mono_s": ctx.clock.mono() + valid_s}
    reply = await worldq.write_plans(ctx.world, [ended])
    if reply["answer"]["code"] in ("ok", "unknown_name"):  # an unknown plan needs no end
        ctx.mem.claims.pop(task_id, None)


# ---- views for a person

async def view(ctx: Ctx, request: dict) -> dict:
    """Kept pictures or a feed with an end. It never moves a robot and never starts a camera."""
    target = {"name": request["target"], "elsewhere": False}
    robot_id, kind = request.get("robot_id", ""), request.get("camera_kind", "")
    if request["live"]:
        reply = await ctx.world.call("watch", {"watch_id": "", "target": target, "robot_id": robot_id, "camera_kind": kind,
                                               "rate_hz": WATCH_HZ, "until_mono_s": ctx.clock.mono() + request["seconds"]})
        if reply["answer"]["code"] != "ok":
            raise Refused("robot_not_ready", reply["answer"]["sentence"] or "No robot can show that now.")
        return {"feed": reply["watch_id"]}
    reply = await ctx.world.call("get_view", {"target": target, "camera_kind": kind, "robot_id": robot_id, "taken_after": 0.0,
                                              "max_age_s": request.get("max_age_s", 0.0), "max_count": PICTURES})
    if reply["answer"]["code"] == "no_fresh_view":
        return {"pictures": []}
    if reply["answer"]["code"] != "ok":
        raise Refused("robot_not_ready", reply["answer"]["sentence"] or "No robot has a picture of that.")
    found = []
    for shown in reply["views"]:
        ctx.mem.pictures[shown["picture_id"]] = shown["file"]
        found += [o["observation_id"] for o in ctx.mem.observations.values()
                  if o.get("evidence", {}).get("picture_id") == shown["picture_id"]][:1]
    return {"pictures": found}


async def frame(ctx: Ctx, mission_id: str, observation_id: str) -> Path:
    """The picture behind an observation, as a file on the desktop."""
    seen = ctx.mem.observations.get(observation_id) if mission_id == ctx.state.mission_id else None
    file = ctx.mem.pictures.get((seen or {}).get("evidence", {}).get("picture_id", ""))
    if not file:
        raise NotFound(f"There is no picture for {observation_id} of {mission_id}.")
    folder = (ctx.settings.missions_dir / mission_id).resolve()
    path = (folder / file).resolve()
    if not path.is_relative_to(folder) or not path.is_file():
        raise NotFound(f"The picture for {observation_id} is not in the folder of {mission_id}.")
    return path
