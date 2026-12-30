"""The checks of a plan before a person sees it, again at the approval and again before a task is sent.

Each finding names the task and says what to change: it goes back to the planner model, which reads nothing else, or to the lead.
"""

import re
from collections import Counter
from collections.abc import Collection, Iterable

from hive_common import pages

from .cards import is_drone
from .choose import pick
from .predicates import AGENT_ONLY, by_the_executive
from .project import in_order, project, stages_of, step_of
from .rules import ARENA_RULES, MAX_GOAL_CHECKS, MAX_PLAN_TASKS, MAX_STAGE_TASKS, MAX_STAGES, OBJECT_CHARS, OBJECT_WORDS
from .shapes import HOME_ZONE, arg, shape_of
from .types import Card, Shape, ValidateFacts

# What the Executive can test by itself after a click on Done, without an agent that acted. Chosen here, guessed.
PERSON_CHECKS = frozenset(("pose_known", "still", "clear", "empty", "arena_ok"))
WORD_LISTS = {"class_word": "perception:object_class", "color_word": "perception:color_name"}
MAX_DRAFT_TASKS = 30  # contracts/executive/plan_draft.schema.json
# The unit that the list of margins must give for each margin a check takes. A margin of another unit would be read as
# if it were this one: a time as a distance, a heading as a place.
_UNITS = {"max_sigma_xy": ("m",), "max_sigma_yaw": ("rad",), "tolerance": ("m",), "max_sigma": ("m",), "gap_range": ("m",),
          "min_expected": ("points", "pixels"), "min_coverage": ("share 0 to 1",)}
_WORDS = re.compile(r"[a-z_ ]+")


def check_draft(draft: dict, cards: list[Card], facts: ValidateFacts) -> list[str]:
    """What is wrong with the planner model's answer. Empty when it can become a plan."""
    if wrong := _page(draft, "hive.plan_draft/v1", MAX_DRAFT_TASKS):
        return wrong
    if draft["disposition"] != "plan":
        return ["The answer holds no plan."]
    tasks = draft["tasks"]
    if found := _ids(tasks, facts.done):
        return found
    stages = stages_of(tasks, facts.done.values())
    return [*_sizes(draft["goal_checks"], list(stages.values())), *_check(draft["goal_checks"], tasks, facts.done, cards, facts)]


def check_plan(plan: dict, cards: list[Card], facts: ValidateFacts) -> list[str]:
    """What is wrong with a finished plan now. The robots of the plan must still be able to do their tasks."""
    if wrong := _page(plan, "hive.plan/v1", MAX_PLAN_TASKS):
        return wrong
    over = _over(plan["tasks"], facts.done)
    tasks = [task for task in plan["tasks"] if task["task_id"] not in over]
    if found := _ids(tasks, over):
        return found
    found = _sizes(plan["goal_checks"], [task["stage"] for task in plan["tasks"]])
    found += _check(plan["goal_checks"], tasks, over, cards, facts)
    fleet = {card.robot_id: card for card in cards}
    for task in tasks:
        shape, robot_id = shape_of(task), task.get("robot_id")
        if shape is None or robot_id is None:
            continue
        if robot_id not in fleet:
            found.append(f"{task['task_id']} is for {robot_id}, but that robot is not ready.")
            continue
        chosen, dropped = pick(shape, task, [fleet[robot_id]], {})
        if chosen is None:
            found.append(f"{task['task_id']} is for {robot_id}, but that robot cannot do it now. {dropped[robot_id]}")
    return list(dict.fromkeys(found))


def _page(page: dict, name: str, most: int) -> list[str]:
    wrong = pages.errors(page, name)
    if not wrong:
        return []
    page = page if isinstance(page, dict) else {}  # a model may answer with anything that is JSON
    tasks = page.get("tasks") if isinstance(page.get("tasks"), list) else []
    if len(tasks) > most:
        return [f"The plan has {len(tasks)} tasks. At most {most} are allowed. {_SHORTER}"]
    if miscounted := _miscounted(page.get("goal_checks"), tasks):
        return miscounted
    ids = [str(task.get("task_id")) if isinstance(task, dict) else "?" for task in tasks]
    named = re.sub(r"\$\.tasks\[(\d+)\]", lambda found: ids[int(found[1])], wrong[0])
    return [f"The plan does not fit its page. {named[:200]}"]  # the text may quote the whole wrong value


def _miscounted(goal_checks: object, tasks: list) -> list[str]:
    """Checks with too few or too many arguments. The page finds them too, but it cannot say how many are right."""
    found = []
    owners = [("The goal", goal_checks), *((task.get("task_id"), task.get("success")) for task in tasks if isinstance(task, dict))]
    for who, checks in owners:
        for check in checks if isinstance(checks, list) else []:
            if not isinstance(check, dict) or check.get("pred") not in pages.values("executive:check") or not isinstance(check.get("args"), list):
                continue
            wanted, got = pages.entry("executive:check", check["pred"])["args"], len(check["args"])
            least = sum(":" not in kind or kind.startswith("margin:") for kind in wanted)
            if got < least or (got > len(wanted) and not any(kind.endswith(":any_number") for kind in wanted)):
                found.append(f"{who}: the check {check['pred']} needs {least} {'argument' if least == 1 else 'arguments'} and got {got}.")
    return found


def _over(tasks: list[dict], done: Collection[str]) -> set[str]:
    """The finished tasks, and every task that a finished one waited for: that one failed or was skipped."""
    waited_for = {task["task_id"]: task.get("after", []) for task in tasks}
    over, new = set(done), list(done)
    while new:
        new = [t for t in waited_for.get(new.pop(), []) if t not in over] + new
        over.update(new)
    return over


def _check(goal_checks: list[dict], tasks: list[dict], over: Collection[str], cards: list[Card], facts: ValidateFacts) -> list[str]:
    found = []
    if facts.goal_pins is not None and not _same_checks(goal_checks, facts.goal_pins):
        found.append("The goal checks differ from those the lead approved. They may not change: repeat the approved ones exactly.")
    names = _Names(cards, facts, {task["task_id"] for task in tasks} | set(over) | facts.begun)
    for check in goal_checks:
        found += names.check("The goal", check)
    found += _goal(goal_checks, [*facts.done.values(), *tasks], pinned=facts.goal_pins is not None)
    for task in tasks:
        found += _task(task, cards, names)
    # What a task with a wrong flight would leave behind is not known, so the tasks after it are not blamed for that.
    return found + _looks(tasks) + project([task for task in tasks if not _wrong_flight(task, cards)], facts)


def claim(check: dict) -> tuple:
    """What a check says, whoever proves it and however new the proof must be."""
    return check["pred"], tuple(check["args"]), bool(check.get("negate"))


def _goal(goal_checks: list[dict], tasks: list[dict], pinned: bool) -> list[str]:
    """The checks that would keep the goal open for ever, because the proof of an agent does not count for it. A goal that has no better
    check is no mistake: the plan names it in `cannot_prove`, and the lead decides. An approved check can no longer be taken out."""
    counted = {claim(check) for task in tasks for check in task["success"] if by_the_executive(check)}
    if not any(claim(check) in counted for check in goal_checks):
        return []
    found = []
    for check in goal_checks:
        pred, by = check["pred"], [task["task_id"] for task in tasks if claim(check) in map(claim, task["success"])]
        if pred in AGENT_ONLY and not pinned:
            found.append(f"The goal: only the agent of a robot can prove {pred}, and that does not count for the goal. "
                         f'Take {pred} out of "goal_checks".')
        elif pred not in AGENT_ONLY and by and claim(check) not in counted:
            found.append(f"The goal: only the agent proves {pred}, in {' and '.join(by)}, and that does not count for the goal. A task must prove it "
                         f"with the prover executive. Take {pred} out only when none of the TASKS does that for this goal.")
    return found


def _looks(tasks: list[dict]) -> list[str]:
    """A look that ties the box is read by its order: one after the pointing takes the box and the rover, the others take the boxes around the target."""
    shapes = {task["task_id"]: shape.name for task in tasks if (shape := shape_of(task))}
    found = []
    for task in tasks:
        name, before = task["task_id"], [t for t in task.get("after", []) if t in shapes]
        pointing = next((t for t in before if shapes[t] == "look_point"), None)
        if shapes.get(name) == "look_bound" and pointing:
            found.append(f'{name} confirms the box that {pointing} points at, so its "only_if_unproven" must name the look before {pointing}.')
        elif shapes.get(name) == "look_confirm" and before and not pointing:
            unproven = task["only_if_unproven"]
            found.append(f'{name} runs only if {unproven} ends unproven, so it must also wait for {unproven}: name {unproven} in its "after".')
    return found


def _ids(tasks: list[dict], done: Collection[str]) -> list[str]:
    """Wrong ids and a wrong order. Nothing else can be judged before these are right."""
    found = []
    count = Counter(task["task_id"] for task in tasks)
    found += [f"The id {t} is used {n} times. Give each task an id of its own." for t, n in count.items() if n > 1]
    found += [f"The id {t} belongs to a finished task. Use a new id." for t in count if t in done]
    known = set(count) | set(done)
    for task in tasks:
        name = task["task_id"]
        found += [f'{name} waits for {t}, but there is no such task. Take {t} out of its "after" or name another task.'
                  for t in task.get("after", []) if t not in known]
        unproven = task.get("only_if_unproven")
        if unproven and unproven not in known:
            found.append(f'{name} runs only if {unproven} ends unproven, but there is no such task. Name an earlier look or search.')
        if unproven == name:
            found.append(f"{name} runs only if it ends unproven itself. Name an earlier look or search.")
    if not found:
        placed = {task["task_id"] for task in in_order(tasks)}
        circle = [task["task_id"] for task in tasks if task["task_id"] not in placed]
        if circle:
            found.append(f"These tasks wait for each other in a circle: {', '.join(circle)}. Let each one wait only for tasks before it.")
    return found


def _sizes(goal_checks: list[dict], stages: list[int]) -> list[str]:
    found = []
    if len(goal_checks) > MAX_GOAL_CHECKS:
        found.append(f"The goal has {len(goal_checks)} checks. At most {MAX_GOAL_CHECKS} are allowed. Keep those that say what the goal asks for.")
    sizes = Counter(stages)
    if len(sizes) > MAX_STAGES:
        found.append(f"The plan has {len(sizes)} stages. At most {MAX_STAGES} are allowed.")
    found += [f"Stage {stage} has {n} tasks. At most {MAX_STAGE_TASKS} are allowed. {_SHORTER}"
              for stage, n in sorted(sizes.items()) if n > MAX_STAGE_TASKS]
    return found


def _same_checks(one: Iterable[dict], other: Iterable[dict]) -> bool:
    one, rest = list(one), list(other)
    if len(one) != len(rest):
        return False
    for check in one:
        if check not in rest:
            return False
        rest.remove(check)
    return True


def _task(task: dict, cards: list[Card], names: "_Names") -> list[str]:
    name = task["task_id"]
    found = [finding for check in (*task.get("pre", []), *task.get("hold", []), *task["success"])
             for finding in names.check(name, check)]
    if task.get("only_if_unproven") and task["kind"] != "observe":
        # The projection counts on every task and person's step; only a look may be skipped.
        found.append(f"{name} runs only if {task['only_if_unproven']} ends unproven, but only a look may be left out. "
                     f'Take "only_if_unproven" out of {name}.')
    if task["kind"] == "person":
        if not step_of(task):
            found.append(f'{name} is a person\'s step, but it does not say which one. Name it in "person".')
        found += [f"{name} is a person's step, and nothing can prove {'the opposite of ' if c.get('negate') else ''}{c['pred']} after it"
                  f"{'' if c['prover'] == 'executive' else ' with the prover self'}. {_PERSON}"
                  for c in task["success"] if c["pred"] not in PERSON_CHECKS or c["prover"] != "executive" or c.get("negate")]
        return found
    shape = shape_of(task)
    if shape is None:
        asked = ", ".join(c["pred"] for c in task["success"])
        return [*found, f"{name} is a {_KIND[task['kind']]} with the checks {asked}. Hive knows no task that proves this. Leave {name} out, or give "
                        f"it the checks of one of the sorts of tasks: {_SORTS[task['kind']]}."]
    if "person" in task:
        found.append(f"{name} is a {_KIND[task['kind']]}, so it may not name a step for a person. "
                     f'Take "person" out of {name}.')
    found += [f"{name} asks the Executive to prove {check['pred']}, and only the agent of a robot can do that. Write the checks of {name} as in the "
              "example of its sort of task." for check in task["success"] if check["prover"] != "self" and check["pred"] in AGENT_ONLY]
    missing = [part for part in _parts(shape, task) if part not in names.parts]
    if missing and shape.name == "look_robot":
        found.append(f"{name} looks at {arg(task, 'pose_known', 0)} as a second witness of its place. Hive does that only for a robot with a deck. "
                     f"Leave {name} out.")
    elif missing:
        found.append(f"{name} needs the part {missing[0]}, and there is none of that name. Take a part from the facts.")
    if shape.name == "dock" and (robot := arg(task, "docked", 0).split("/")[0]) == arg(task, "docked", 1):
        found.append(f"{name} docks {robot} beside itself. Name the robot that it drives to.")
    if shape.name == "place" and (surface := arg(task, "on", 1)) in names.parts and not surface.endswith("/deck"):
        found.append(f"{name} sets the box on {surface}, and that is no deck. Name a deck.")
    if wrong := _wrong_flight(task, cards):
        return [*found, wrong]
    if shape.pose is None and any("{pose}" in c["args"] for c in task["success"]):
        found.append(f"{name} must name the zone to stop in, not {{pose}}.")
    chosen, dropped = pick(shape, task, cards, {})
    if chosen is None:
        reasons = " ".join(f"{robot}: {reason}" for robot, reason in dropped.items()) or "No robot is ready."
        found.append(f"No robot can do {name}. {reasons} Plan without {name}, or reject the goal when it needs {name}.")
    return found


_KIND = {"task": "robot's task", "observe": "look"}
_PERSON = ("Every step for a person has one check, whatever the step is: pose_known of the robot that the step is about, counted from "
           "person_done, with the prover executive.")
_SHORTER = "Leave out what the goal does not need."
# The checks that tell the sorts of tasks apart (shapes.py), by the alphabet, for a model that has made up a sort of its own.
_SORTS = {"task": "airborne; airborne and at; at; at and held_by; at and refound; docked; held_by; landed; located; mapped; on",
          "observe": "at and refound; bound; in_zone; on; pose_known"}


def _wrong_flight(task: dict, cards: list[Card]) -> str | None:
    """What is wrong with sending a drone to a place. None for a right flight and for every task of another robot."""
    name, robot, place = task["task_id"], arg(task, "at", 0), arg(task, "at", 1)
    if not any(is_drone(card) and card.robot_id == robot for card in cards):
        return None
    if place == "{pose}":
        return f"{name} must name the zone to fly to, not {{pose}}. A search or a look finds its place by itself: before those, leave {name} out."
    if place.split(".")[0] == HOME_ZONE:
        return (f"{name} flies over {place}, and the drone must stay out of the air there. A look at that zone finds a place beside it by itself: "
                f"leave {name} out.")
    if (shape := shape_of(task)) is None or shape.name != "fly":
        return f"{name} sends {robot} to {place} without the check airborne. Add it, or leave {name} out."
    return None


def _parts(shape: Shape, task: dict) -> list[str]:
    """The parts that the goal of the task will name, where the checks alone do not show that they exist."""
    if shape.name == "look_robot":
        return [f"{arg(task, 'pose_known', 0)}/deck"]
    if shape.name in ("place", "look_deck", "look_home") and (surface := arg(task, "on", 1)):
        return [surface]  # the check `on` may name a zone, the goal of these tasks may not
    return []


class _Names:
    """What the arguments of a check may name right now."""

    def __init__(self, cards: list[Card], facts: ValidateFacts, tasks: set[str]) -> None:
        self.robots = {card.robot_id for card in cards}
        self.parts = {part["id"] for card in cards for part in card.package["parts"]}
        self.sensors = {stream for card in cards for stream in card.streams} | self.parts
        self.objects = {"target"} | facts.objects
        self.zones = facts.zones
        self.margins = facts.margins
        self.tasks = tasks

    def check(self, who: str, check: dict) -> list[str]:
        pred, args = check["pred"], check["args"]
        if pred not in pages.values("executive:check"):
            return [f"{who}: Hive knows no check {pred}. Take one from the list of checks."]
        wanted = pages.entry("executive:check", pred)["args"]
        kinds = [*wanted, *[wanted[-1]] * (len(args) - len(wanted))]  # the last one may stand for any number
        found = [f"{who}: {finding}" for kind, arg in zip(kinds, args, strict=False) if (finding := self._argument(pred, kind, arg))]
        words = " ".join(arg for kind, arg in zip(kinds, args, strict=False) if kind in WORD_LISTS)
        if not found and words:
            found += [f"{who}: {finding}" for finding in phrase(words)]
        fresh = check["fresh"]
        if self._margin(fresh["max_age"]) is None:
            found.append(f"{who}: there is no margin {fresh['max_age']}. {_MARGIN}")
        if (other := fresh.get("after_task")) and other not in self.tasks:
            found.append(f'{who}: the check {pred} counts from {other}, but there is no such task. Name another task in "after_task".')
        return found

    def _argument(self, pred: str, kind: str, arg: str) -> str | None:
        kind = kind.removesuffix(":optional").removesuffix(":any_number")
        if kind.startswith("margin:"):
            if (value := self._margin(arg)) is None:
                return f"{pred} needs the id of a margin, and {arg} is none. {_MARGIN}"
            sorts = ("one number", "a range")  # the proof reads the one or the other
            wanted, got = sorts[kind.endswith("_range")], sorts[isinstance(value, tuple)]
            if wanted != got:
                return f"{pred} needs a margin that is {wanted}, and {arg} is {got}. {_MARGIN}"
            units = _UNITS.get(kind.removeprefix("margin:"))
            unit = pages.entry("executive:margin", arg).get("unit") if arg in pages.values("executive:margin") else None
            return None if not units or unit in units else f"{pred} needs a margin in {' or '.join(units)}, and {arg} is in {unit}. {_MARGIN}"
        if kind in WORD_LISTS:
            words = pages.values(WORD_LISTS[kind])
            return None if arg in words else f"no sensor can say that something is {arg}. Take one of {', '.join(words)}, or reject the goal."
        if kind == "rules_id" and arg != ARENA_RULES:
            return f"{arg} is not a known set of floor rules. Only code uses {pred}: take it out."
        known = {
            "zone": self.zones,
            "robot": self.robots,
            "part": self.parts,
            "gripper": {p for p in self.parts if p.endswith("/gripper")},
            "sensor": self.sensors,
            "object": self.objects,
            "target": self.objects | self.robots | self.parts,
            "entity": self.objects | self.robots,
            "surface": self.parts | self.zones,
            "region": self.parts | self.zones | {f"{name}.last_spot" for name in self.objects},
            "pose_ref": self.zones | {"{pose}"},
        }.get(kind)
        return None if known is None or arg in known else f"{arg} is not a known {_SAID.get(kind, kind)}. {_NAMES}"

    def _margin(self, margin: str) -> float | tuple[float, float] | None:
        """The value of a margin. None when the signed list has none of that name."""
        try:
            value = self.margins.resolve(margin)
        except KeyError:
            return None
        return None if isinstance(value, str) else value  # a text that is no M-id comes back as it is


_MARGIN = "Take the margin that the example of this sort of task has there."
_NAMES = "Take a name from the facts."
_SAID = {"pose_ref": "place", "region": "place", "entity": "thing", "target": "thing"}


def phrase(words: str) -> list[str]:
    """What is wrong with the words for an object. The limits are those of the filter that looks for them."""
    found = []
    if len(words.split()) > OBJECT_WORDS:
        found.append(f'"{words}" has more than {OBJECT_WORDS} words.')
    if len(words) > OBJECT_CHARS:
        found.append(f'"{words}" has more than {OBJECT_CHARS} characters.')
    if not _WORDS.fullmatch(words):
        found.append(f'"{words}" may hold only lower-case words, no digits.')
    return found
