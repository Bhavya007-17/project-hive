"""From "suspended" back to a plan: what must be true before Resume, and the looks after it.

No robot moves here. The world may have changed while the mission stood, so nothing seen before Resume counts any more.
"""

import logging

from . import flow, shapes, worldq
from .ctx import Ctx
from .errors import MapLost, Refused, WorldDown
from .margins import Margins
from .predicates import box_at, lost_at, still
from .rules import PRE_WAIT_S
from .types import Fleet, MissionView, TaskRec

log = logging.getLogger(__name__)

WORDS_MAX = 300  # hive.log_event/v1, words
BOX_WIDTH_M = 0.127  # contracts/perception/examples/observation--red_from_drone.json, size
WRIST = "wrist_camera"
BY_HAND = ("manual", "pilot")  # list gateway:control_mode

_NOT_SEEN = {
    "relations": "The wrist camera of {robot} did not show what its jaws hold.",
    "deck_view": "The wrist camera of {robot} did not show the deck.",
    "wrist_box": "The wrist camera of {robot} did not show the box.",
}


# ---- what the tasks say

def covered(state: MissionView, robot_id: str) -> bool:
    """The next thing to happen to this robot is a person step that brings it back. Until then it may be latched or silent.

    A battery change that comes after a flight does not cover the flight.
    """
    for rec in _unfinished(state):
        person = rec.task.get("person")
        if person and person["step"] in flow.COVERING and robot_id in person.get("about", []):
            return True
        if rec.task.get("robot_id") == robot_id:
            return False
    return False


def _unfinished(state: MissionView) -> list[TaskRec]:
    """A failure that a later plan has settled is over too."""
    return [rec for rec in state.tasks.values() if rec.state not in ("done", "skipped") and not (rec.state == "failed" and rec.recovered)]


def _robots(state: MissionView) -> list[str]:
    """Every robot that still has work and that no person is about to bring back."""
    named = dict.fromkeys(rec.task["robot_id"] for rec in _unfinished(state) if rec.task["kind"] != "person")
    return [robot_id for robot_id in named if not covered(state, robot_id)]


def box_on_deck(state: MissionView) -> str | None:
    return box_at(state)[1] if state.target else None


def looks_needed(state: MissionView) -> list[tuple[str, str, str]]:
    """(filter_id, robot_id, stream) of every picture that says where the box is now."""
    holder, _ = box_at(state)
    coming = [(shape.name, rec) for rec in _unfinished(state) if (shape := shapes.shape_of(rec.task))]
    if holder:
        looks = [("relations", holder, WRIST)]
        if coming and coming[0][0] == "place":
            looks.append(("deck_view", holder, WRIST))
        return looks
    return [("wrist_box", rec.task["robot_id"], WRIST) for name, rec in coming if name == "pick" and rec.attempt_id]


# ---- Resume

def blocked_by(state: MissionView, fleet: Fleet, now_mono: float, margins: Margins) -> tuple[str, str] | None:
    """The refusal and its words, or None when the lead may press Resume."""
    for robot_id, robot in fleet.robots.items():
        if flow.in_air(fleet, robot_id) and robot.gateway["mode"] not in BY_HAND:
            return "drone_in_air", f"{robot_id} is in the air. It must be on the floor first."
    for robot_id in _robots(state):
        robot = fleet.robots.get(robot_id)
        if robot and not robot.stream_open:
            return "robot_not_ready", f"The agent of {robot_id} is not connected."
        if not_ready := fleet.ready(robot_id, now_mono, margins):
            return "robot_not_ready", not_ready
        if not still(robot, margins, now_mono):
            return "robot_not_ready", f"{robot_id} does not stand still yet."
    asked = fleet.robots.get(state.suspend_robot_id or "") if state.suspend_cause == "model_outage" else None
    if asked and (asked.heartbeat or {}).get("model_state") != "ok":
        return "robot_not_ready", f"The model of {asked.robot_id} does not answer yet."
    return None


async def on_resume(ctx: Ctx, act: dict) -> None:
    if ctx.state.state != "suspended":
        raise Refused("wrong_state", "The mission is not suspended.")
    if found := blocked_by(ctx.state, ctx.fleet, ctx.clock.mono(), ctx.margins):
        raise Refused(*found)
    try:
        same_map = await _same_map(ctx)
    except WorldDown as error:
        raise Refused("robot_not_ready", f"The map cannot be checked: {error}"[:WORDS_MAX]) from error
    if not same_map:
        from . import ending

        await ending.begin(ctx, "map_lost")  # without the act: a name in this row means that the lead ended the mission
        return
    ctx.write("resume_requested", f"{act['operator_name']} pressed Resume.", operator_name=act["operator_name"])
    ctx.mem.tried.clear()  # every step may be tried at once
    ctx.mem.planner_test_due = True


async def _same_map(ctx: Ctx) -> bool:
    """Places of another map session mean nothing, and no robot can find its old place again in it."""
    try:
        head, _ = await worldq.find_boxes(ctx.world, 0.0)
    except MapLost:
        return False
    now, before = worldq.map_session(head), ctx.mem.map_session
    return not now or not before or now == before


# ---- the looks after it

async def fresh_looks(ctx: Ctx) -> None:
    """Writes the row fresh_look once every answer is in, or when a robot's place stays unknown for PRE_WAIT_S."""
    state, delay_s = ctx.state, ctx.margins.number("M-delay-stream")
    flow.note_try(ctx.mem, flow.FreshLooks(), ctx.clock.mono())
    waited_s = ctx.clock.now() - state.resumed_at
    if waited_s < delay_s:
        return  # a picture that arrives now may be from before Resume
    looks = looks_needed(state)
    used, missing = await _places(ctx)
    missing += [f"The gripper of {robot_id} has sent no reading." for robot_id in dict.fromkeys(look[1] for look in looks)
                if _reading(ctx, robot_id) is None]
    if missing and waited_s < PRE_WAIT_S:
        return
    for filter_id, robot_id, stream in looks:
        if filter_id == "wrist_box" and not _may_hold(ctx, robot_id):
            continue
        seen = [o for o in await worldq.run_filter(ctx.world, filter_id, robot_id, stream, delay_s) if o["captured_at"] > state.resumed_at]
        used += [o["observation_id"] for o in seen]
        if not seen:
            missing.append(_NOT_SEEN[filter_id].format(robot=robot_id))
    if deck := box_on_deck(state):
        beliefs = await worldq.relations(ctx.world, state.target, ctx.margins.number("M-age-relation"), "on", deck)
        since = [belief for belief in beliefs if belief["captured_at"] > state.resumed_at]
        used += [belief["observation_ids"][0] for belief in since if belief["observation_ids"]]  # the newest: the others may be older
        if not since:
            missing.append(f"Nobody has seen {state.target} on {deck} since Resume.")
    used += _heard(ctx)
    ctx.mem.replies["not_seen"] = missing
    ids = sorted({o for o in used if o[:1] == "o" and o[1:].isdigit()}, key=lambda o: int(o[1:]))
    ctx.write("fresh_look", " ".join(["The looks after Resume are in.", *missing])[:WORDS_MAX], observation_ids=ids)


async def _places(ctx: Ctx) -> tuple[list[str], list[str]]:
    """The observations behind the newest place of each robot, and a sentence for each place that is not known again yet."""
    used, missing = [], []
    for robot_id in _robots(ctx.state):
        pose = await worldq.robot_pose(ctx.world, robot_id, ctx.margins.number("M-age-telemetry", robot_id))
        if pose and pose["captured_at"] > ctx.state.resumed_at:
            used.append(pose["observation_id"])
        else:
            missing.append(f"The place of {robot_id} is not known since Resume.")
    return used, missing


def _reading(ctx: Ctx, robot_id: str) -> dict | None:
    """The newest reading of the jaws, if it is from after Resume."""
    robot = ctx.fleet.robots.get(robot_id)
    gripper = (robot.gateway or {}).get("gripper") if robot else None
    return gripper if gripper and gripper["seen_at"] > ctx.state.resumed_at else None


def _may_hold(ctx: Ctx, robot_id: str) -> bool:
    """Open, empty jaws need no look. Without a reading the look decides."""
    gripper = _reading(ctx, robot_id)
    return gripper is None or gripper["stalled"] or _as_wide_as_the_box(ctx, robot_id, gripper)


def _as_wide_as_the_box(ctx: Ctx, robot_id: str, gripper: dict) -> bool:
    low, high = ctx.margins.span("M-held-gap", robot_id)
    return BOX_WIDTH_M + low <= gripper["gap_m"] <= BOX_WIDTH_M + high


def box_by_the_jaws(ctx: Ctx) -> tuple[str, str | None]:
    """Where the box of the mission is while no look says that a robot or a deck has it, and the robot whose jaws closed on it.

    Jaws that stalled at the width of the box have it. After a grip that was stopped only jaws that are read as open do not.
    """
    state, since = ctx.state, lost_at(ctx.state, ctx.state.target)
    for robot_id in ctx.fleet.robots:
        gripper = _reading(ctx, robot_id)
        if gripper and gripper["seen_at"] > since and gripper["stalled"] and _as_wide_as_the_box(ctx, robot_id, gripper):
            return "gripper", robot_id
    stopped = [rec.task["robot_id"] for rec in state.tasks.values() if rec.state == "interrupted" and rec.attempt_id
               and (shape := shapes.shape_of(rec.task)) and shape.name == "pick"]
    return "unknown" if any(_may_hold(ctx, robot_id) for robot_id in stopped) else "floor", None


def _heard(ctx: Ctx) -> list[str]:
    """What the running filters saw of the box and the robots since Resume: the newest of each kind from each observer."""
    about = {ctx.state.target, *_robots(ctx.state)}
    newest: dict[tuple, dict] = {}
    for seen in ctx.mem.observations.values():
        key = (seen.get("subject"), seen["kind"], seen["observer"])
        if key[0] in about and seen["captured_at"] > ctx.state.resumed_at and seen["captured_at"] >= newest.get(key, seen)["captured_at"]:
            newest[key] = seen
    return [seen["observation_id"] for seen in newest.values()]
