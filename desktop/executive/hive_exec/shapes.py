"""The kinds of tasks that a plan may hold: how each is recognized, what it needs and what must hold before and while it runs."""

from dataclasses import dataclass

from .rules import ARENA_RULES
from .types import MissionView, Shape


@dataclass(frozen=True)
class Links:
    """What the before and hold conditions of a task refer to, taken from the tasks before it."""

    robot_id: str
    map_task: str | None = None
    dock_task: str | None = None  # the docking that still holds: neither of the two robots has driven off since
    place_task: str | None = None
    deck: str | None = None  # for example "mule-01/deck"
    partner: str | None = None  # the robot that the deck stands beside
    thing: str = "target"


def check(pred: str, *args: str, after: str, max_age: str, after_task: str | None = None, prover: str = "executive") -> dict:
    fresh = {"after": after, "max_age": max_age}
    if after_task:
        fresh["after_task"] = after_task
    return {"pred": pred, "args": list(args), "fresh": fresh, "prover": prover}


def _none(links: Links) -> list[dict]:
    return []


def _pose_known(links: Links) -> list[dict]:
    return [check("pose_known", links.robot_id, "M-sigma-pose", "M-sigma-yaw", after="goal_sent", max_age="M-age-telemetry")]


def _arena_ok(links: Links) -> list[dict]:
    return [check("arena_ok", ARENA_RULES, after="goal_sent", after_task=links.map_task, max_age="M-age-box")]


def _refound(links: Links) -> list[dict]:
    return [check("refound", links.thing, links.robot_id, after="goal_sent", max_age="M-age-relation", prover="self")]


def _event(anchor: str, task_id: str | None) -> dict:
    """An event of another task. Without that task only "newer than this goal" can be asked for."""
    return {"after": anchor, "after_task": task_id} if task_id else {"after": "goal_sent"}


def _deck_empty(links: Links) -> list[dict]:
    return [check("empty", links.deck, max_age="M-age-relation", **_event("move_end", links.dock_task))] if links.deck else []


def _on_deck(links: Links) -> list[dict]:
    if not links.deck:
        return []
    return [check("on", links.thing, links.deck, max_age="M-age-relation", **_event("release_end", links.place_task))]


def _held(links: Links) -> list[dict]:
    return [check("held_by", links.thing, f"{links.robot_id}/gripper", after="goal_sent", max_age="M-age-relation", prover="self")]


def _still(robot_id: str) -> list[dict]:
    return [check("still", robot_id, after="goal_sent", max_age="M-age-telemetry")]


def _mule_still(links: Links) -> list[dict]:
    return _still(links.deck.split("/")[0]) if links.deck else []


def _mule_beside_still(links: Links) -> list[dict]:
    """A grip needs no mule. One that has docked must not move while the arm works beside it."""
    return _mule_still(links) if links.dock_task else []


def _partner_still(links: Links) -> list[dict]:
    return _still(links.partner) if links.partner else []


_COLOR = "The only one with a color camera."
_DECK = "The only one with a deck."
_ARM = "The only one with an arm."

_DRIVE = ("navigate_to", "drive_step", "hold")
_LOOK = ("fly_to", "give_view", "hold")
_FLY = "The only one that flies."
_ARM_WORK = ("give_view", "arm_step", "hold")

# The slow limits and the skills are those of the goals in contracts/mission/mission.jsonl and cases.json. No goal there is only
# a take-off or a flight to a zone: these two have the limit of a look, which is guessed.
SHAPES: dict[str, Shape] = {
    shape.name: shape
    for shape in (
        Shape("map", "map_area", ("map_area", *_DRIVE), 420, _pose_known, _none, stage=1, why="The only robot that makes the map."),
        Shape("search", "search_area", ("take_off", "fly_to", "search_area", "hold"), 240, _arena_ok, _none, why=_COLOR),
        Shape("look_bound", "give_view", _LOOK, 60, _none, _none, pose="hover_view", why=_COLOR),
        Shape("look_point", "navigate_to", _DRIVE, 60, _pose_known, _none, pose="reach",
              why="The only one that can point at a box on the floor."),
        Shape("look_confirm", "give_view", _LOOK, 60, _none, _none, pose="hover_view", why=_COLOR),
        Shape("take_off", "take_off", ("take_off", "hold"), 60, _pose_known, _none, why=_FLY),
        Shape("fly", "fly_to", ("fly_to", "hold"), 60, _pose_known, _none, why=_FLY),
        Shape("land", "land", ("fly_to", "land", "hold"), 90, _none, _none),
        Shape("look_robot", "drive_step", ("drive_step", "hold"), 60, _none, _none, stage=3,
              why="The second witness of the mule's place."),
        Shape("drive", "navigate_to", _DRIVE, 180, _pose_known, _none, stage=3, pose="reach", why=_ARM),
        Shape("dock", "dock_to", ("navigate_to", "dock_to", "hold"), 240, _pose_known, _partner_still, stage=3, pose="beside",
              why=_DECK, handoff=True),
        Shape("pick", "pick", ("move_arm", "pick", *_ARM_WORK), 240, _refound, _mule_beside_still, stage=3, why=_ARM, handoff=True),
        Shape("place", "place", ("move_arm", "place", *_ARM_WORK), 240, _deck_empty, _mule_still, ("motion", "mule_deck"),
              stage=3, handoff=True),
        Shape("carry", "navigate_to", ("navigate_to", "hold"), 240, _on_deck, _none, stage=3, why=_DECK),
        Shape("bring", "navigate_to", ("navigate_to", "hold"), 240, _held, _none, stage=3, why=_ARM),
        Shape("look_home", "give_view", _LOOK, 120, _none, _none, stage=4, pose="hover_view", why=_COLOR),
        Shape("look_deck", "give_view", _LOOK, 60, _none, _none, stage=3, pose="hover_view",
              why="It can look at the deck from another side."),
    )
}

FLYING = frozenset(("take_off", "fly", "search", "look_bound", "look_confirm", "look_home", "look_deck"))
ON_FLOOR = frozenset(("map", "look_robot", "drive", "dock", "pick", "place", "carry", "bring"))  # look_point may drive under the hovering drone
DRIVING = frozenset(("map", "look_point", "look_robot", "drive", "dock", "carry", "bring"))  # the wheels of the robot turn
TO_PLACE = frozenset(("take_off", "fly"))  # flights that only bring the drone somewhere
BINDING = frozenset(("search", "look_bound", "look_confirm"))


def preds(task: dict) -> set[str]:
    """The names of the success checks. A check for the opposite counts as "not <name>"."""
    return {("not " if c.get("negate") else "") + c["pred"] for c in task["success"]}


def shape_of(task: dict) -> Shape | None:
    """The shape of a robot's task or look. None for a person's step and for anything that is not in the table."""
    found = preds(task)
    name = None
    if task["kind"] == "task":
        if "mapped" in found:
            name = "map"
        elif "located" in found:
            name = "search"
        elif "landed" in found:
            name = "land"
        elif "airborne" in found:
            name = "fly" if "at" in found else "take_off"
        elif "docked" in found:
            name = "dock"
        elif "on" in found:
            name = "place"
        elif "held_by" in found:
            name = "bring" if "at" in found else "pick"
        elif "at" in found:
            name = "drive" if "refound" in found else "carry"
    elif task["kind"] == "observe":
        if "in_zone" in found:
            name = "look_home"
        elif "bound" in found:
            name = "look_confirm" if _confirms(task) else "look_bound"
        elif {"at", "refound"} <= found:
            name = "look_point"
        elif "pose_known" in found:
            name = "look_robot"
        elif found == {"on"}:
            name = "look_deck"
    return SHAPES[name] if name else None


def _confirms(task: dict) -> bool:
    """A look that follows the pointing at a box runs for an earlier look, not for the task right before it."""
    unproven = task.get("only_if_unproven")
    return bool(unproven) and unproven not in task.get("after", [])


def success(task: dict, pred: str) -> dict | None:
    """The success check with that name; a check for the opposite only when there is no other."""
    found = [c for c in task["success"] if c["pred"] == pred]
    return min(found, key=lambda c: bool(c.get("negate")), default=None)


def arg(task: dict, pred: str, number: int) -> str | None:
    found = success(task, pred)
    return found["args"][number] if found and len(found["args"]) > number else None


# What a goal is about

SEARCH_ZONE = "search_area"  # list perception:zone_type
HOME_ZONE = "home_base"  # the same
PAD_ZONE = "landing_pad"  # the same


def targets_of(shape: Shape, task: dict, state: MissionView) -> dict:
    """The `targets` of the goal. The box has its id once it is bound; before that the goal says what to look for."""
    name = shape.name
    if name in ("search", "look_bound"):
        return {"find": find_of(task, state), "zones": [SEARCH_ZONE]}
    if name == "map":
        return {"zones": [arg(task, "mapped", 0)]}
    if name == "land":
        return {"zones": [arg(task, "landed", 1)]}
    if name == "take_off":
        return {"zones": [PAD_ZONE]}
    if name == "fly":
        return {"zones": [arg(task, "at", 1)]}
    if name == "look_robot":
        return {"parts": [f"{arg(task, 'pose_known', 0)}/deck"], "zones": [HOME_ZONE]}
    if name == "dock":
        return {"parts": [arg(task, "docked", 0), f"{arg(task, 'docked', 1)}/base"]}
    if name == "look_point":
        return _box(arg(task, "refound", 0), task, state)
    if name == "look_confirm":
        pointing = _pointing(task, state)
        rover = arg(pointing, "refound", 1) if pointing else None
        box = _pointed_at(pointing, state) if pointing else {}
        found = {"zones": [SEARCH_ZONE], **(box or _box(arg(task, "bound", 0), task, state))}
        return found | ({"parts": [f"{rover}/gripper"]} if rover else {})
    if name == "drive":
        return _box(arg(task, "refound", 0), task, state)
    if name == "pick":
        return _box(arg(task, "held_by", 0), task, state) | {"parts": [arg(task, "held_by", 1), *_deck_of(task)]}
    if name == "place":
        gripper = arg(task, "held_by", 1) or f"{task['robot_id']}/gripper"
        return _box(arg(task, "on", 0), task, state) | {"parts": [gripper, arg(task, "on", 1)]}
    if name == "carry":
        carried = next((c["args"][0] for c in task.get("pre", []) if c["pred"] == "on"), None)
        return _box(carried, task, state) | {"zones": [arg(task, "at", 1)]}
    if name == "bring":
        return _box(arg(task, "held_by", 0), task, state) | {"parts": [arg(task, "held_by", 1)], "zones": [arg(task, "at", 1)]}
    if name == "look_home":
        found = _box(arg(task, "in_zone", 0), task, state)
        return found | ({"parts": [arg(task, "on", 1)]} if arg(task, "on", 1) else {}) | {"zones": [arg(task, "in_zone", 1)]}
    return _box(arg(task, "on", 0), task, state) | {"parts": [arg(task, "on", 1)]}  # look_deck


def _box(name: str | None, task: dict, state: MissionView) -> dict:
    known = state.target if name in (None, "target") else name
    return {"objects": [known]} if known else {"find": find_of(task, state)}


def find_of(task: dict, state: MissionView) -> dict:
    """Class and color of the thing the mission is about. A check of the task wins over the goal of the mission."""
    goal = state.goal_pins or (state.plan or {}).get("goal_checks", [])
    checks = [*task["success"], *goal, *(c for rec in state.tasks.values() for c in rec.task["success"])]
    said = {pred: next((c["args"][1] for c in checks if c["pred"] == pred and not c.get("negate")), None) for pred in ("class", "color")}
    return {"class": said["class"] or "box"} | ({"color": said["color"]} if said["color"] else {})


def _pointing(task: dict, state: MissionView) -> dict | None:
    """The look that points at a box, which this look confirms."""
    before = [state.tasks[t].task for t in task.get("after", []) if t in state.tasks]
    others = [rec.task for rec in reversed(state.tasks.values())]
    return next((t for t in (*before, *others) if shape_of(t) is SHAPES["look_point"]), None)


def _pointed_at(pointing: dict, state: MissionView) -> dict:
    """The box that the rover was sent to, from the goal it got."""
    goals = [a.goal for a in state.attempts.values() if a.task_id == pointing["task_id"]]
    objects = goals[-1].get("targets", {}).get("objects") if goals else None
    return {"objects": list(objects)} if objects else {}


def _deck_of(task: dict) -> list[str]:
    """The deck that stands beside the robot: that of the robot that must stand still meanwhile. None while no mule is there."""
    return [f"{c['args'][0]}/deck" for c in task.get("hold", []) if c["pred"] == "still"]
