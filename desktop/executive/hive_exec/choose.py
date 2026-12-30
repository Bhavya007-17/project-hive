"""Which robot does a task. Code decides this, never the planner model."""

from .cards import has_color, part, skill_missing
from .shapes import FLYING, arg
from .types import Card, Shape

# Parts that the skill list does not show: the mule drives too, but it has no arm that reaches a box.
PARTS = {"drive": "arm", "look_point": "arm", "pick": "gripper", "place": "gripper", "dock": "deck", "carry": "deck", "bring": "gripper"}
COLOR = frozenset(("search", "look_bound", "look_confirm", "look_home"))
FLIGHT = "flight"  # key of `used` for the robot whose safety pilot is ready


def skills(shape: Shape) -> tuple[str, ...]:
    """The skills that a robot needs for this kind of task."""
    return shape.robot_skill, *(("fly_to",) if shape.name in FLYING and shape.name != "take_off" else ())


def cannot(shape: Shape, card: Card) -> str | None:
    """Why the robot cannot do this kind of task, as a sentence. None when it can."""
    for skill in skills(shape):
        if reason := skill_missing(card, skill):
            return reason
    needed = PARTS.get(shape.name)
    if needed and not part(card, needed):
        return f"It has no {needed}."
    if shape.name in COLOR and not has_color(card):
        return "It has no color camera."
    return None


def named(shape: Shape, task: dict) -> str | None:
    """The robot that the task's own checks name as the one that acts. None when they name none."""
    name = {
        "map": arg(task, "still", 0),
        "land": arg(task, "landed", 0),
        "take_off": arg(task, "airborne", 0),
        "fly": arg(task, "at", 0),
        "drive": arg(task, "at", 0),
        "look_point": arg(task, "at", 0),
        "carry": arg(task, "at", 0),
        "bring": arg(task, "at", 0),
        "dock": arg(task, "docked", 0),
        "pick": arg(task, "held_by", 1),
        "place": arg(task, "held_by", 1),
    }.get(shape.name)
    return name.split("/")[0] if name else None


def pick(shape: Shape, task: dict, cards: list[Card], used: dict[str, str]) -> tuple[Card | None, dict[str, str]]:
    """The robot for a task, and for each robot that cannot do it the reason as a sentence.

    `used` holds the robots chosen so far, by task id, by handoff id and under FLIGHT. Of several robots that can, the
    order is: the one that already works on the same handoff or flight, one that no other task uses, the lowest id.
    """
    actor = named(shape, task)
    watched = arg(task, "pose_known", 0) if shape.name == "look_robot" else None
    dropped: dict[str, str] = {}
    fit: list[Card] = []
    for card in cards:
        if reason := cannot(shape, card):
            dropped[card.robot_id] = reason
        elif actor and card.robot_id != actor:
            dropped[card.robot_id] = f"The checks of {task['task_id']} name {actor}."
        elif card.robot_id == watched:
            dropped[card.robot_id] = "It cannot be the witness of its own place."
        else:
            fit.append(card)
    same = used.get(task.get("handoff_id", "")) or (used.get(FLIGHT) if shape.name in FLYING else None)
    busy = {robot for key, robot in used.items() if key != task["task_id"]}
    fit.sort(key=lambda c: (c.robot_id != same, c.robot_id in busy, c.robot_id))
    return (fit[0] if fit else None), dropped


def why(shape: Shape, task: dict, cards: list[Card]) -> str | None:
    """The sentence of the plan card that says why this robot. None for a shape that needs no reason."""
    if not shape.why:
        return None
    watched = arg(task, "pose_known", 0) if shape.name == "look_robot" else None
    able = sum(cannot(shape, card) is None and card.robot_id != watched for card in cards)
    return f"Chosen from {able} robots that can." if able > 1 else shape.why
