"""Walks a plan from task to task and keeps the few facts that the next task depends on."""

from collections.abc import Iterable
from dataclasses import dataclass

from .choose import named
from .shapes import BINDING, DRIVING, FLYING, ON_FLOOR, TO_PLACE, arg, shape_of
from .types import ValidateFacts


@dataclass
class _Floor:
    mapped: bool = False
    bound: bool = False
    flying: bool = False
    pilot: bool = False  # the safety pilot said ready since the last landing
    at_box: str | None = None  # the robot that stands at the box
    docked: tuple[str, str] | None = None  # a deck, and the robot that it stands beside
    box: str = "floor"  # as ValidateFacts.box_place
    holder: str | None = None  # the robot whose jaws hold the box, when a task of the plan says so
    closed_on: str | None = None  # as in ValidateFacts: this robot may still prove its grip

    def leaves(self, robot_id: str | None) -> None:
        """A robot that drives stands at the box no more, and a docking that it was part of is over."""
        if self.at_box == robot_id:
            self.at_box = None
        if self.docked and robot_id in (self.docked[0].split("/")[0], self.docked[1]):
            self.docked = None


def step_of(task: dict) -> str | None:
    """The person step: a word in a draft, an object in a plan."""
    person = task.get("person")
    return person["step"] if isinstance(person, dict) else person


def _waits_for(task: dict) -> list[str]:
    """The tasks that must be over first: those in `after`, and the one whose proof decides whether this one runs at all."""
    unproven = task.get("only_if_unproven")
    return [*task.get("after", []), *([unproven] if unproven else [])]


def in_order(tasks: list[dict]) -> list[dict]:
    """The tasks so that each comes after the ones it waits for; otherwise in the order of the plan card. What hangs in a circle is left out."""
    ids = {task["task_id"] for task in tasks}
    placed: set[str] = set()
    found: list[dict] = []
    rest = list(tasks)
    while ready := next((t for t in rest if all(a in placed or a not in ids for a in _waits_for(t))), None):
        rest.remove(ready)
        placed.add(ready["task_id"])
        found.append(ready)
    return found


def stages_of(tasks: list[dict], done: Iterable[dict] = ()) -> dict[str, int]:
    """The stage of each task. A person's step and a flight that only goes somewhere belong to the task they make possible, a landing
    to the flight before it.

    `done` holds the finished tasks in the order they ended: the flight before a landing may be one of them.
    """
    ordered = in_order(tasks)
    shapes = [shape_of(task) for task in ordered]
    own: list[int | None] = []
    flight = next((s.stage for task in reversed(list(done)) if (s := shape_of(task)) and s.name in FLYING - TO_PLACE), 2)
    for shape in shapes:
        if shape and shape.name in FLYING - TO_PLACE:
            flight = shape.stage
        own.append(None if shape is None or shape.name in TO_PLACE else flight if shape.name == "land" else shape.stage)
    stages: dict[str, int] = {}
    for i, task in enumerate(ordered):
        stage = next((s for s in own[i:] if s), None) or next((s for s in reversed(own[:i]) if s), 2)
        stages[task["task_id"]] = max([stage, *(stages[a] for a in task.get("after", []) if a in stages)])
    return stages


def _walk(task: dict, floor: _Floor) -> list[str]:
    """What is wrong with starting this task now. Then changes the facts as if the task had gone well.

    Each finding is about what the tasks before have left behind, never about an order: every order in which each task
    finds what it needs is a good one. It also says what the task needs, because the planner model reads nothing else.
    """
    name, shape, found = task["task_id"], shape_of(task), []
    if shape is None:
        if step_of(task) == "pilot_ready":
            floor.pilot = True
        elif task["kind"] == "person" and floor.flying:
            found.append(f"{name} sends a person onto the floor while the drone is in the air. Land the drone before {name}.")
        return found
    kind, robot_id = shape.name, task.get("robot_id") or named(shape, task)

    def misplaced(does: str, needed: str) -> None:
        if floor.box == "unknown" and needed in ("floor", "gripper"):
            return  # one of the two is right, and the robot looks before it moves
        if floor.box != needed:
            found.append(f"{name} {does}, but the box is {_WHERE[floor.box]}. {name} fits only where the box is {_WHERE[needed]}: "
                         "move it there or leave it out.")

    if kind in FLYING:
        if not floor.flying and not floor.pilot:
            found.append(f"{name} flies before the safety pilot has said ready. Each flight needs its own pilot_ready step before it.")
        if kind == "take_off" and floor.flying:
            found.append(f"{name} takes off, but the drone is in the air already. Leave {name} out.")
        floor.flying = True
    elif kind in ON_FLOOR and floor.flying:
        found.append(f"{name} moves a robot on the floor while the drone is in the air. Land the drone before {name}.")
    if kind in DRIVING:
        floor.leaves(robot_id)

    if kind == "map":
        floor.mapped = True
    elif kind == "search":
        if not floor.mapped:
            found.append(f"{name} searches before the floor is mapped. A task must map the floor before {name}.")
        if floor.box == "home":
            floor.box = "floor"  # the next box
    elif kind == "land":
        floor.flying = floor.pilot = False
    elif kind in ("drive", "look_point"):
        if kind == "drive" and not floor.bound:
            found.append(f"{name} drives to the box before the box is tied to one LiDAR box. A task or a look with the check bound must come "
                         f"before {name}.")
        if floor.box == "gripper":
            misplaced("drives to the box", "floor")
        if kind == "drive":  # a look that points is left out when the look before it is proved
            floor.at_box = robot_id
    elif kind == "dock":
        floor.docked = arg(task, "docked", 0), arg(task, "docked", 1)
    elif kind == "pick":
        if robot_id is None or floor.at_box != robot_id:
            who = robot_id or "a robot"
            found.append(f"{name} grips the box before {who} stands at it. {who[0].upper()}{who[1:]} must drive to the box before {name} and then "
                         "stand still.")
        if floor.box != "gripper" or robot_id != floor.closed_on:
            misplaced("grips the box", "floor")
        floor.box, floor.holder, floor.closed_on = "gripper", robot_id, None
    elif kind == "place":
        deck, holder = arg(task, "on", 1), floor.holder or robot_id
        misplaced("sets the box on the deck", "gripper")
        if floor.box == "gripper" and (floor.docked is None or floor.docked[0] != deck or holder not in (None, floor.docked[1])):
            beside = holder or "the robot that holds the box"
            found.append(f"{name} sets the box on {deck}, but that deck does not stand beside {beside}. A docking at {beside} must come before "
                         f"{name}, and neither of the two may drive after it.")
        floor.box, floor.holder, floor.at_box = "deck", None, None
    elif kind == "carry":
        misplaced("carries the box", "deck")
        floor.box = "home"
    elif kind == "bring":
        misplaced("drives with the box in the gripper", "gripper")
    elif kind == "look_deck":
        floor.box = "deck"
    if kind in BINDING:
        floor.bound = True
    return found


_WHERE = {"floor": "on the floor", "gripper": "in the gripper", "deck": "on the deck", "home": "at home base already",
          "unknown": "in the gripper or on the floor"}


def _now(facts: ValidateFacts) -> _Floor:
    """What the finished tasks have left behind and what is seen now."""
    floor = _Floor()
    for task in in_order(list(facts.done.values())):
        _walk(task, floor)
        if task["task_id"] in facts.outdated:
            floor.at_box = floor.docked = None
    # What is seen now wins over what the finished tasks should have left behind.
    if floor.flying != facts.drone_flying:
        floor.flying = floor.pilot = facts.drone_flying
    if facts.pilot_used:  # also when that flight never got to its landing, because the pilot took over
        floor.pilot = False
    floor.bound, floor.box, floor.closed_on = facts.target_known, facts.box_place, facts.closed_on
    floor.holder = facts.closed_on or floor.holder
    return floor


def state_now(facts: ValidateFacts) -> list[str]:
    """The facts that a new plan starts from, as sentences for the planner: the same that `project` starts from."""
    floor = _now(facts)
    return [words for holds, words in (
        (floor.mapped, "The floor is mapped."),
        (floor.at_box and floor.box == "floor", f"{floor.at_box} stands at the box."),
        (floor.docked, "{0} is docked at {1}.".format(*floor.docked or ("", ""))),
        (floor.pilot and not floor.flying, "The safety pilot is ready for the next flight."),
    ) if holds]


def project(tasks: list[dict], facts: ValidateFacts) -> list[str]:
    """What cannot work in this order, as sentences that name the task. Empty when the plan fits together."""
    floor, ordered = _now(facts), in_order(tasks)
    found = [finding for task in ordered for finding in _walk(task, floor) if task["task_id"] not in facts.running]
    if floor.flying:
        last = next((t["task_id"] for t in reversed(ordered) if (s := shape_of(t)) and s.name in FLYING), None)
        found.append(f"The plan ends with the drone in the air: {f'after {last} ' if last else ''}a task must land it.")
    return found
