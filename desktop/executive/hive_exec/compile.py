"""Turns a checked draft into the plan that a person approves: robots, before-checks, stages, versions and digest."""

import hashlib
from collections.abc import Set
from dataclasses import replace

import rfc8785
from hive_common import pages, plans

from .choose import FLIGHT, pick, why
from .predicates import by_the_executive
from .project import in_order, stages_of, step_of
from .rules import ARENA_RULES, CHECKS_VERSION, ENVELOPE_RULES
from .shapes import DRIVING, FLYING, TO_PLACE, Links, arg, shape_of
from .types import Card, PlanFrame, ValidateFacts
from .validate import check_draft, check_plan, claim

_KEYS = ("task_id", "stage", "kind", "words", "robot_id", "why_robot", "person", "after", "only_if_unproven",
         "handoff_id", "needs", "pre", "hold", "success")
_CHECK_WORDS = {"in_zone": "{0} is in {1}", "on": "{0} is on {1}", "color": "the color of {0} is {1}", "class": "{0} is a {1}",
                "held_by": "{1} holds {0}", "empty": "{0} is empty", "at": "{0} stands at {1}", "still": "{0} stands still"}


def compile_plan(draft: dict, frame: PlanFrame, cards: list[Card], facts: ValidateFacts,
                 change: dict | None = None) -> tuple[dict | None, list[str]]:
    """The plan and no findings, or no plan and what must be put right."""
    if found := check_draft(draft, cards, facts):
        return None, found
    tasks = [_drop_finished(task, facts.done) for task in draft["tasks"]]
    try:
        plan = _page(_fill(tasks, cards, facts.done), draft["goal_checks"], frame, cards, change, facts.done)
    except pages.BadMessage as wrong:  # for example a plan of person's steps while no robot is ready
        return None, [f"The plan does not fit its page. {str(wrong)[:200]}"]
    found = check_plan(plan, cards, facts)
    return (None, found) if found else (plan, [])


def finish(tasks: list[dict], goal_checks: list[dict], frame: PlanFrame, cards: list[Card], change: dict | None) -> dict:
    """The whole page around a list of tasks. A task without a robot gets one. Raises ValueError when no robot can do it."""
    return _page(_fill(tasks, cards, {}), goal_checks, frame, cards, change, {})


def zones_hash(zones: list[dict]) -> str:
    """Only the zones that stay the same for the whole mission: home base and its slots. The others change with the work: the
    outline of the room comes from the mapping lap, and the area around a parked robot goes when that robot drives."""
    return f"sha256:{hashlib.sha256(rfc8785.dumps([zone for zone in zones if zone.get('source') == 'declared'])).hexdigest()}"


# The tasks


def _drop_finished(task: dict, done: dict[str, dict]) -> dict:
    """A task does not wait for a finished one. The task named in `only_if_unproven` stays: it tells what kind of look this is."""
    after = [t for t in task.get("after", []) if t not in done or t == task.get("only_if_unproven")]
    return {k: v for k, v in task.items() if k != "after"} | ({"after": after} if after else {})


def _fill(tasks: list[dict], cards: list[Card], done: dict[str, dict]) -> list[dict]:
    """Adds what code decides: the robot, the rights, the before-checks and the hold checks. Finished work is left as it is."""
    links = Links(robot_id="")
    boxes = 1  # number of the box that is being handed over
    used: dict[str, str] = {}
    for task in done.values():
        links, boxes = _link(task, links, boxes)
        _at_work(task, used)
    made = {}
    for task in in_order(tasks):
        shape = shape_of(task)
        if task["kind"] == "person" or shape is None:
            made[task["task_id"]] = _person(task)
        elif "robot_id" in task:
            made[task["task_id"]] = dict(task)
        else:
            if shape.handoff:
                task = {**task, "handoff_id": f"h{boxes}"}
            card, dropped = pick(shape, task, cards, used)
            if card is None:
                raise ValueError(f"No robot can do {task['task_id']}. {' '.join(f'{r}: {why_not}' for r, why_not in dropped.items())}")
            here = replace(links, robot_id=card.robot_id, partner=arg(task, "docked", 1), thing=_thing(task) or links.thing,
                           deck=arg(task, "on", 1) or links.deck)
            found = {**task, "robot_id": card.robot_id, "needs": list(shape.needs), "pre": shape.pre(here), "hold": shape.hold(here)}
            made[task["task_id"]] = found | ({"why_robot": reason} if (reason := why(shape, task, cards)) else {})
        _at_work(made[task["task_id"]], used)
        links, boxes = _link(made[task["task_id"]], links, boxes)
    return [made[task["task_id"]] for task in tasks]


def _at_work(task: dict, used: dict[str, str]) -> None:
    """Remembers the robot of a task, of a handoff and of the flight. Finished tasks count too: the work goes on."""
    shape, robot_id = shape_of(task), task.get("robot_id")
    if step_of(task) == "pilot_ready" and (drone := arg(task, "pose_known", 0)):
        used[FLIGHT] = drone
    if robot_id and shape:
        used[task["task_id"]] = robot_id
        if shape.name in ("pick", "place") and (handoff := task.get("handoff_id")):
            used[handoff] = robot_id
        if shape.name in FLYING:
            used[FLIGHT] = robot_id


def _person(task: dict) -> dict:
    """The step as an object that also names the robots its checks are about."""
    if isinstance(task.get("person"), dict):
        return dict(task)
    about = list(dict.fromkeys(c["args"][0] for c in task["success"] if c["pred"] in ("pose_known", "still")))
    return {**task, "person": {"step": task["person"]} | ({"about": about} if about else {})}


def _link(task: dict, links: Links, boxes: int) -> tuple[Links, int]:
    """Remembers what later tasks refer to."""
    shape = shape_of(task)
    name = shape.name if shape else None
    if name in DRIVING and links.dock_task and task.get("robot_id") in (links.deck.split("/")[0], links.partner):
        links = replace(links, dock_task=None, partner=None)  # one of the two drives off
    if name == "map":
        links = replace(links, map_task=task["task_id"])
    elif name == "dock":
        links = replace(links, dock_task=task["task_id"], deck=arg(task, "docked", 0), partner=arg(task, "docked", 1))
    elif name == "place":
        links = replace(links, place_task=task["task_id"], deck=arg(task, "on", 1), thing=arg(task, "on", 0) or links.thing)
        boxes += 1
    return links, boxes


def _thing(task: dict) -> str | None:
    """The box that the task's own checks name."""
    return arg(task, "held_by", 0) or arg(task, "on", 0) or arg(task, "refound", 0)


# The page


def _page(tasks: list[dict], goal_checks: list[dict], frame: PlanFrame, cards: list[Card], change: dict | None,
          done: dict[str, dict]) -> dict:
    stages = stages_of(tasks, done.values())
    kinds = {stage: {shape.name for task in tasks if stages[task["task_id"]] == stage and (shape := shape_of(task))} for stage in stages.values()}
    tasks = [{**task, "stage": stages[task["task_id"]]} for task in tasks]
    tasks = [{key: task[key] for key in _KEYS if task.get(key)} for task in tasks]
    plan = {
        "schema": "hive.plan/v1",
        "mission_id": frame.mission_id,
        "plan_version": frame.plan_version,
        "made_at": frame.made_at,
        "words": frame.words,
        "goal_checks": goal_checks,
        "stages": [{"stage": stage, "words": _stage_words(stage, goal_checks, kinds[stage]), "preview": i > 0}
                   for i, stage in enumerate(sorted(set(stages.values())))],
        "tasks": tasks,
        "cannot_prove": _cannot_prove(goal_checks, [*done.values(), *tasks]),
        "versions": {
            "packages": [{"robot_id": card.robot_id, "package_hash": card.package_hash} for card in cards],
            "margins_version": frame.margins_version,
            "checks_version": CHECKS_VERSION,
            "zones_hash": frame.zones_hash,
            "arena_rules": ARENA_RULES,
            "envelope_rules": ENVELOPE_RULES,
            "planner": frame.planner,
            "agent_models": list(frame.agent_models),
        },
    }
    if change:
        plan["change"] = change
    plan["digest"] = plans.digest(plan)
    pages.check(plan)
    return plan


_FLOOR_WORK = (("carry", "Load it on the mule and bring it home."), ("place", "Load it on the mule."),
               ("bring", "Drive with it in the gripper."), ("pick", "Grip it and hold it."))


def _stage_words(stage: int, goal_checks: list[dict], kinds: Set[str]) -> str:
    """What the stage is for. The work with the box is named by what the tasks of the stage do, because plans differ in it."""
    said = {c["pred"]: c["args"][1] for c in goal_checks if c["pred"] in ("color", "class") and not c.get("negate")}
    thing = f"{said.get('color', '')} {said.get('class', 'box')}".strip().replace("_", " ")
    floor_work = next((words for kind, words in _FLOOR_WORK if kind in kinds), "Move the robots into place.")
    find = "Fly and land again." if kinds & TO_PLACE and kinds <= TO_PLACE | {"land"} else f"Find the {thing} and tie it to one LiDAR box."
    return {1: "Map the floor and check the layout.", 2: find, 3: floor_work}.get(stage, "Prove from the air that it is there.")


def _cannot_prove(goal_checks: list[dict], tasks: list[dict]) -> list[str]:
    """What stays open at the end. The proof of an agent about its own work does not count for the goal."""
    checks = [check for task in tasks for check in task["success"]]
    named, counted = {claim(check) for check in checks}, {claim(check) for check in checks if by_the_executive(check)}
    return [f"{'Only the agent of a robot' if claim(check) in named else 'No task'} proves that {_in_words(check)}."
            for check in goal_checks if claim(check) not in counted]


def _in_words(check: dict) -> str:
    words = _CHECK_WORDS.get(check["pred"], check["pred"] + " holds for " + ", ".join(check["args"])).format(*check["args"])
    return f"it is not true that {words}" if check.get("negate") else words


# What changed


def diff(old: dict, new: dict) -> list[str]:
    """What the lead should look at in a changed plan: new, dropped and changed tasks, one sentence each."""
    before = {task["task_id"]: task for task in old["tasks"]}
    after = {task["task_id"]: task for task in new["tasks"]}
    found = [f"New: {name}, {_said(task)}" for name, task in after.items() if name not in before]
    found += [f"Gone: {name}, {_said(task)}" for name, task in before.items() if name not in after]
    for name, task in after.items():
        if name in before and (changed := _changes(before[name], task)):
            found.append(f"Changed: {name}, {', '.join(changed)}.")
    if _checks(old["goal_checks"]) != _checks(new["goal_checks"]):
        found.append("Changed: what proves that the mission is done.")
    return found


def _said(task: dict) -> str:
    return f"{task['robot_id']}: {task['words']}" if "robot_id" in task else task["words"]


def _checks(checks: list[dict]) -> list[str]:
    return sorted(rfc8785.dumps(check).decode() for check in checks)


def _changes(one: dict, other: dict) -> list[str]:
    found = []
    if one["words"] != other["words"]:
        found.append(f'it now says "{other["words"].rstrip(".")}"')
    if one.get("robot_id") != other.get("robot_id"):
        found.append(f"{other.get('robot_id')} does it instead of {one.get('robot_id')}")
    if one.get("after", []) != other.get("after", []):
        waits = other.get("after")
        found.append(f"it now waits for {' and '.join(waits)}" if waits else "it no longer waits for another task")
    if one.get("only_if_unproven") != other.get("only_if_unproven"):
        look = other.get("only_if_unproven")
        found.append(f"it runs only if {look} ends unproven" if look else "it runs in any case")
    for key, words in (("person", "the step for the person is another one"), ("needs", "it needs other rights"),
                       ("pre", "what must be true before it starts"), ("hold", "what must stay true while it runs"),
                       ("success", "what proves it")):
        if one.get(key) != other.get(key):
            found.append(words)
    return found
