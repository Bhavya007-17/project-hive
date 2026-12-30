"""Does a changed plan stay inside what the operator allowed? Code compares the two plans and trusts no class written in them."""

from dataclasses import dataclass

from .fold import BUDGET_OF
from .project import step_of
from .shapes import preds
from .types import LIVE_ATTEMPT_STATES, MissionView


@dataclass(frozen=True)
class Past:
    """What happened under the approved plan."""

    ran: frozenset[str]  # tasks whose newest attempt is over
    begun: frozenset[str]  # tasks that have an attempt
    left: frozenset[str]  # tasks that are not over: neither done nor skipped


def ran_before(state: MissionView) -> Past:
    """A refused goal did not run, and neither did a repeat that an earlier plan allowed and that has not begun yet."""
    newest = {task_id: state.attempts.get(rec.attempt_id or "") for task_id, rec in state.tasks.items()}
    return Past(frozenset(t for t, a in newest.items() if a and (a.lost or a.state not in (*LIVE_ATTEMPT_STATES, "rejected"))),
                frozenset(t for t, rec in state.tasks.items() if rec.attempt_id),
                frozenset(t for t, rec in state.tasks.items() if rec.state not in ("done", "skipped")))


def classify_change(old: dict, new: dict, past: Past | None = None) -> str:
    """The class of a change: a word of the list executive:envelope_class, or "none", which only the lead may allow.

    `past`: `ran_before` of the mission. Two plans alone do not always show whether a task repeats or runs for the first
    time. Without `past` the doubtful case counts as a repeat, the class that the operator must have chosen.
    """
    if _goal(old) != _goal(new) or set(new["cannot_prove"]) - set(old["cannot_prove"]):
        return "none"
    before = {task["task_id"]: task for task in old["tasks"]}
    gone = [task for task in old["tasks"] if task["task_id"] not in {t["task_id"] for t in new["tasks"]}]
    if past is not None and _leaves_out(gone, new["tasks"], before, past):
        return "none"
    robots = {entry["robot_id"] for entry in old["versions"]["packages"]} | {t["robot_id"] for t in old["tasks"] if "robot_id" in t}
    things = {arg for task in old["tasks"] for arg in _args(task)}
    found: set[str] = set()
    for task in new["tasks"]:
        if task.get("robot_id", "") not in robots | {""}:
            return "none"
        task_id, twin = task["task_id"], before.get(task["task_id"])
        if twin is not None and _work(twin) != _work(task):
            return "none"
        if twin is None and _is_work(task):
            twin = next((t for t in old["tasks"] if _work(t) == _work(task)), None)
            if twin is None:
                return "none"  # a kind of work that nobody approved
            found.add("repeat")
        elif twin is None and _args(task) - things:
            return "none"  # another object, place or limit
        elif twin is None and task["kind"] == "person":
            if step_of(task) not in ("pilot_ready", "swap_battery"):
                return "none"
            found.add("repeat" if step_of(task) == "swap_battery" else "look")
        elif twin is None:
            twin = next((t for t in gone if t["kind"] == "observe" and _work(t) == _work(task)), None)
            found.add("look")
        elif past is not None and task_id in past.ran and task["kind"] != "person":
            found.add("repeat" if _is_work(task) else "look")
        elif past is None and _is_work(task) and _seems_to_repeat(twin, task, old, new):
            found.add("repeat")
        if twin is not None and twin.get("robot_id") != task.get("robot_id"):
            found.add("other_worker" if _is_work(task) else "other_looker")
    return _class_of(found) or _same_tasks(old, new, past)


def fits(change_class: str, allow: tuple[str, ...], budgets: dict[str, int]) -> bool:
    """True when code may approve a change of this class: the operator allowed it, and its budget is not spent."""
    if change_class == "next_stage":
        return change_class in allow
    budget = BUDGET_OF.get(change_class)
    return budget is not None and (change_class == "reorder" or change_class in allow) and budgets.get(budget, 0) > 0


def _leaves_out(gone: list[dict], tasks: list[dict], before: dict[str, dict], past: Past) -> bool:
    """True when the new plan drops work that is still to do. A new task may do the same work instead, and a new look may
    settle what a failed task left open."""
    added = [_work(task) for task in tasks if task["task_id"] not in before]
    settled = {check["fresh"].get("after_task") for task in tasks for check in task["success"]}
    for task in gone:
        if task["task_id"] not in past.left or (task["task_id"] in past.ran and task["task_id"] in settled):
            continue
        if _work(task) not in added:
            return True
        added.remove(_work(task))
    return False


def _class_of(found: set[str]) -> str | None:
    if len(found & {"other_worker", "other_looker"}) == 2 or found >= {"other_worker", "look"} or found >= {"other_looker", "repeat"}:
        return "none"  # two kinds of change at once: no single class allows them
    order = (("other_worker", "reorder"), ("repeat", "repeat_after_look"), ("other_looker", "other_robot_looks"), ("look", "extra_look"))
    return next((word for mark, word in order if mark in found), None)


def _same_tasks(old: dict, new: dict, past: Past | None) -> str:
    """The class of a plan that holds only approved tasks, each on its own robot."""
    ids = [task["task_id"] for task in new["tasks"]]
    if ids != [task["task_id"] for task in old["tasks"] if task["task_id"] in ids]:
        return "reorder"
    first = min(task["stage"] for task in new["tasks"])
    begun = past is not None and not past.begun.isdisjoint(ids)
    if not begun and any(stage["stage"] == first and stage["preview"] for stage in old["stages"]):
        return "next_stage"
    return "repeat_after_look" if past is None else "reorder"  # the goal was refused, so only the time changes


def _seems_to_repeat(twin: dict, task: dict, old: dict, new: dict) -> bool:
    """True when the task now waits for something new, and what it waited for before is not what the new look settles."""
    known = {t["task_id"]: t for t in old["tasks"]}
    if not set(task.get("after", [])) - known.keys():
        return False
    looks = [t for t in new["tasks"] if t["task_id"] not in known and t["kind"] == "observe"]
    settled = {c["fresh"].get("after_task") for look in looks for c in look["success"]}
    settled |= {name for name, t in known.items() if t["kind"] == "observe" and any(_work(t) == _work(look) for look in looks)}
    settled |= {name for name, t in known.items() if preds(t) == {"landed"} and set(t.get("after", [])) & settled}
    return not set(twin.get("after", [])) & settled


def _is_work(task: dict) -> bool:
    """Everything but a look, a person's step and a flight that only takes off, goes somewhere or lands."""
    return task["kind"] == "task" and not preds(task) & {"landed", "airborne"}


def _goal(plan: dict) -> list[tuple]:
    return sorted(_claim(check, "") for check in plan["goal_checks"])


def _work(task: dict) -> tuple:
    """What a task does, whoever does it: its kind and what proves it. The number of the task that it follows may differ."""
    return task["kind"], step_of(task), sorted(_claim(check, task.get("robot_id", "")) for check in task["success"])


def _claim(check: dict, robot_id: str) -> tuple:
    fresh = check["fresh"]
    return (check["pred"], bool(check.get("negate")), check["prover"], fresh["after"], fresh["max_age"],
            *(_mine(arg, robot_id) for arg in check["args"]))


def _args(task: dict) -> set[str]:
    return {_mine(arg, task.get("robot_id", "")) for check in task["success"] for arg in check["args"]}


def _mine(arg: str, robot_id: str) -> str:
    """The robot's own name and parts read the same for every robot, so that work can be compared across robots."""
    return "{robot}" + arg[len(robot_id):] if robot_id and arg.split("/")[0] == robot_id else arg
