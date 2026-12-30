"""New plan versions made by code: the same tasks again, a person's step, or one more look. They follow the mission script.

Whatever asks for other work than the plan already holds goes to the planner or to the lead.
"""

from collections.abc import Callable

from hive_common import pages

from .cards import is_drone
from .compile import finish
from .ids import parse_attempt_id
from .predicates import box_at
from .project import step_of
from .recovery import TO_THE_BOX, and_words, came_to_nothing, floor_unfit, thing_of
from .rules import ARENA_RULES
from .shapes import ON_FLOOR, arg, check, shape_of
from .types import AttemptRec, Card, MissionView, Outcome, PlanFrame

LANDING_ZONE = "landing_pad"  # list perception:zone_type
_OPEN = ("waiting", "running", "interrupted")

_PILOT = "Safety pilot: take the remote and say that you are ready for {}."
_SWAP = "Change the drone battery and put the drone back on its pad."
_LAYOUT = "Move the boxes until the floor fits the rules, then leave the arena."
_LOOK_BOUND = "Fly to where the rover, the box and the boxes around it are in one picture, and take it."
_LOOK_DECK = "Hover beside the mule and take one picture of its deck."
_LAND = "Fly back to the pad and land."


class NoRobot(ValueError):
    """No robot can do one of the tasks of the new plan. The text says which one and why, in words for the lead."""


def plan_for(state: MissionView, task_id: str, outcome: Outcome, frame: PlanFrame, cards: list[Card]) -> dict | None:
    """The next version of the plan after `task_id` failed, or None when code has no template for this failure.

    Raises NoRobot when there is a template, but nobody who can do its work.
    """
    rec = state.tasks.get(task_id)
    if rec is None or state.plan is None or outcome.action not in ("look", "replan", "reorder"):
        return None
    task, reason = rec.task, outcome.reason
    shape = shape_of(task)
    kind = shape.name if shape else ""
    drone = next((card.robot_id for card in cards if is_drone(card)), None)
    rest = remaining(state, task_id)
    after = [t for t in rest if t["task_id"] != task_id]

    if floor_unfit(state, task, reason):
        return _made(state, [_fix_layout()], rest, None, frame, cards)
    if outcome.action == "reorder":
        return _made(state, [], _others_first(rest, task_id), ("reorder", "The same tasks, after the other goal of the robot."), frame, cards)
    if reason in ("PATH_BLOCKED", "PRECONDITION_MISSING") and kind in (*ON_FLOOR, "look_point"):
        return _made(state, [], rest, ("repeat_after_look", "The same task again, on the newest map."), frame, cards)
    if drone is None:
        return None  # every other template needs a flight
    if reason == "BATTERY_LOW" and kind == "search":
        first = _before(state, task_id, lambda t: step_of(t) == "pilot_ready") or task_id
        change = ("repeat_after_look", "Change the drone battery, then search only the parts that were not seen yet.")
        return _made(state, [_person("swap_battery", _SWAP, drone)], remaining(state, first), change, frame, cards)
    if again := came_to_nothing(state, task_id, reason):
        steps, drive = [TO_THE_BOX[name][1] for name in again], _before(state, task_id, _is("drive"))
        change = ("repeat_after_look", f"Find the {thing_of(state)} again from the air, then {and_words(steps)} again.")
        flight = _flight(drone, "one more search flight", _look_bound())
        return _made(state, flight, remaining(state, drive), change, frame, cards)
    if outcome.action == "look" and kind == "place":
        change = ("extra_look", "The drone looks at the mule's deck once, and then lands.")
        return _made(state, _flight(drone, "one short look", _look_deck(task)), after, change, frame, cards)
    if outcome.action == "look" and kind in ("look_bound", "look_home"):
        if any(t.get("only_if_unproven") == task_id for t in after):
            return None  # looks that the plan holds for this case still wait: after the landing made here they would fly with no pilot
        change = ("extra_look", "The drone takes the same picture once more, and then lands.")
        # The landing that followed the first look is done by the landing made here.
        names = {t["task_id"] for t in after}
        after = [t for t in after if not _is("land")(t) or names & set(t.get("after", []))]
        return _made(state, _flight(drone, "one short look", _again(task)), after, change, frame, cards)
    return None


def look_plan(state: MissionView, attempt: AttemptRec, frame: PlanFrame, cards: list[Card]) -> dict | None:
    """A plan that adds one flight with a look, to answer the question of an agent. None when no look can answer it."""
    rec = state.tasks.get(attempt.task_id)
    shape = shape_of(rec.task) if rec else None
    drone = next((card.robot_id for card in cards if is_drone(card)), None)
    if shape is None or state.plan is None or drone in (None, attempt.robot_id):
        return None
    if shape.name in TO_THE_BOX and box_at(state)[0] is None:  # a box in the jaws stands nowhere on the floor
        look, words = _look_bound(), "The drone takes one picture of the rover, the box and the boxes around it, and then lands."
    elif shape.name in ("place", "carry") and (place := _before(state, attempt.task_id, _is("place"))):
        look, words = _look_deck(state.tasks[place].task), "The drone looks at the mule's deck once, and then lands."
    else:
        return None
    flight = _numbered(state, _flight(drone, "one short look", look))
    rest = remaining(state, attempt.task_id)
    # A look at the deck follows the task that sets the box down; every other look comes before the task that asks.
    tasks = [rest[0], *flight, *rest[1:]] if shape.name == "place" else [*flight, *rest]
    try:
        return _finished(state, tasks, ("extra_look", words), frame, cards)
    except NoRobot:
        return None


def stage_plan(state: MissionView, frame: PlanFrame, cards: list[Card]) -> dict | None:
    """The tasks that are still open, unchanged, so that the lead can say yes to the next stage."""
    rest = [dict(rec.task) for rec in state.tasks.values() if rec.state in _OPEN]
    return _made(state, [], rest, ("next_stage", "The stage before is over. The next one runs as it was shown."), frame, cards)


def remaining(state: MissionView, from_task: str) -> list[dict]:
    """What is still to be done when the work starts again at `from_task`: that task, the search and the way to the box after
    it, and every task that is not over. The tasks keep their ids and their order."""
    found, reached = [], False
    for task_id, rec in state.tasks.items():
        reached = reached or task_id == from_task
        again = task_id == from_task or (reached and any(_is(name)(rec.task) for name in ("search", *TO_THE_BOX)))
        if again or rec.state in _OPEN:
            found.append(dict(rec.task))
    return found if reached else []


def new_ids(state: MissionView, count: int) -> list[str]:
    """The next free task ids: above every id that this mission has used."""
    names = {*state.tasks, *(parse_attempt_id(a)[2] for a in state.attempts)}
    names |= {task["task_id"] for plan in (state.plan, state.proposed) if plan for task in plan["tasks"]}
    top = max((int(name[1:]) for name in names if name[:1] == "t" and name[1:].isdigit()), default=0)
    return [f"t{top + i}" for i in range(1, count + 1)]


# The new tasks. The words are those of contracts/mission/cases.json.


def _person(step: str, words: str, drone: str) -> dict:
    known = check("pose_known", drone, "M-sigma-pose", "M-sigma-yaw", after="person_done", max_age="M-age-telemetry")
    return {"kind": "person", "words": words, "person": {"step": step, "about": [drone]}, "success": [known]}


def _fix_layout() -> dict:
    fits = check("arena_ok", ARENA_RULES, after="person_done", max_age="M-age-box")
    return {"kind": "person", "words": _LAYOUT, "person": {"step": "fix_layout"}, "success": [fits]}


def _flight(drone: str, purpose: str, look: dict) -> list[dict]:
    """The pilot's step, the look and the landing: the drone never looks without the other two."""
    landed = check("landed", drone, LANDING_ZONE, after="move_end", max_age="M-age-telemetry", prover="self")
    return [_person("pilot_ready", _PILOT.format(purpose), drone), look, {"kind": "task", "words": _LAND, "success": [landed]}]


def _look_bound() -> dict:
    bound = check("bound", "target", after="hover_start", max_age="M-age-relation")
    return {"kind": "observe", "words": _LOOK_BOUND, "success": [bound]}


def _look_deck(place: dict) -> dict:
    on = check("on", arg(place, "on", 0), arg(place, "on", 1), after="release_end", after_task=place["task_id"], max_age="M-age-relation")
    return {"kind": "observe", "words": _LOOK_DECK, "success": [on]}


def _again(look: dict) -> dict:
    return {key: value for key, value in look.items() if key not in ("task_id", "stage", "after", "only_if_unproven")}


# The page


def _made(state: MissionView, new: list[dict], rest: list[dict], change: tuple[str, str] | None, frame: PlanFrame,
          cards: list[Card]) -> dict | None:
    """The new tasks one after the other, then the old ones."""
    first = _numbered(state, new)
    return _finished(state, first + _waiting_for(first[-1]["task_id"] if first else None, rest), change, frame, cards)


def _finished(state: MissionView, tasks: list[dict], change: tuple[str, str] | None, frame: PlanFrame, cards: list[Card]) -> dict | None:
    page = {"class": change[0], "words": change[1]} if change else None
    try:
        return finish(tasks, state.goal_pins or state.plan["goal_checks"], frame, cards, page)
    except pages.BadMessage:
        return None
    except ValueError as error:
        raise NoRobot(_in_plain_words(str(error), tasks)) from error


def _in_plain_words(said: str, tasks: list[dict]) -> str:
    """The lead has never seen the number of a task that this plan would have added."""
    for task in tasks:
        said = said.replace(f"No robot can do {task['task_id']}.", f"No robot can do this: {task['words']}")
    return said


def _numbered(state: MissionView, tasks: list[dict]) -> list[dict]:
    """New ids for the tasks, each one waiting for the one before."""
    ids = new_ids(state, len(tasks))
    return [{"task_id": ids[i], **task} | ({"after": [ids[i - 1]]} if i else {}) for i, task in enumerate(tasks)]


def _waiting_for(last: str | None, rest: list[dict]) -> list[dict]:
    """The old tasks no longer wait for finished ones. What could start at once waits for the last new task instead."""
    ids = {task["task_id"] for task in rest}
    found = []
    for task in rest:
        after = [t for t in task.get("after", []) if t in ids or t == task.get("only_if_unproven")]
        if last and not [t for t in after if t in ids]:
            after.append(last)
        found.append({k: v for k, v in task.items() if k != "after"} | ({"after": after} if after else {}))
    return found


def _others_first(tasks: list[dict], task_id: str) -> list[dict]:
    """The refused task after the next one that does not depend on it; the same order when all of them do."""
    held = {task_id}
    for task in tasks:
        if held & {*task.get("after", []), task.get("only_if_unproven")}:
            held.add(task["task_id"])
    free = next((task for task in tasks if task["task_id"] not in held), None)
    return [free, *(task for task in tasks if task is not free)] if free else tasks


def _is(name: str) -> Callable[[dict], bool]:
    return lambda task: (shape := shape_of(task)) is not None and shape.name == name


def _before(state: MissionView, task_id: str, fits: Callable[[dict], bool]) -> str | None:
    """The last task that fits, up to and including `task_id`, in the order of the plan."""
    found = None
    for name, rec in state.tasks.items():
        found = name if fits(rec.task) else found
        if name == task_id:
            return found
    return None
