"""What code may approve alone. Most plans here are the plan of the mission script with one thing changed."""

import copy
import json
import sys
from pathlib import Path

import pytest

from hive_exec import envelope
from hive_exec.shapes import check

sys.path.append(str(Path(__file__).parent))  # pytest's import mode "importlib" does not add it
from test_cards import case_plan, plan_1
from test_repair import at_plan, failed_state

LEFT = {"M-budget-look-again": 1, "M-budget-look-repeat": 2, "M-budget-reorder": 3}
NONE_LEFT = dict.fromkeys(LEFT, 0)
ALL = ("next_stage", "extra_look", "repeat_after_look", "other_robot_looks", "reorder")


def later(first: str, plan: dict | None = None) -> dict:
    """The plan without the tasks before `first`."""
    plan = copy.deepcopy(plan or plan_1())
    ids = [t["task_id"] for t in plan["tasks"]]
    plan["tasks"] = plan["tasks"][ids.index(first):]
    return plan


def task(plan: dict, task_id: str) -> dict:
    return next(t for t in plan["tasks"] if t["task_id"] == task_id)


def give_to(plan: dict, task_id: str, robot_id: str) -> None:
    """Moves a task to another robot, with its checks about the robot itself."""
    old = task(plan, task_id)
    moved = json.loads(json.dumps(old).replace(old["robot_id"], robot_id))
    plan["tasks"] = [moved if t["task_id"] == task_id else t for t in plan["tasks"]]


def with_a_look(plan: dict, **over) -> dict:
    """The plan with a new flight for one look in front."""
    flight = [copy.deepcopy(task(plan_1(), t)) for t in ("t17", "t4", "t8")]
    for i, new in enumerate(flight):
        new.pop("only_if_unproven", None)
        new |= {"task_id": f"t{20 + i}", "stage": plan["tasks"][0]["stage"], "after": [f"t{19 + i}"] if i else []}
    flight[1] |= over
    plan["tasks"] = flight + plan["tasks"]
    return plan


def test_the_next_stage_when_only_the_preview_ends():
    new = later("t2")
    assert envelope.classify_change(plan_1(), new) == "next_stage"
    state = failed_state("t1", "TIMEOUT")
    assert envelope.classify_change(plan_1(), new, envelope.ran_before(state)) == "none"  # it drops t1, which failed
    state.tasks["t1"].state = "done"
    assert envelope.classify_change(plan_1(), new, envelope.ran_before(state)) == "next_stage"


def test_a_new_flight_for_a_look_is_an_extra_look():
    assert envelope.classify_change(plan_1(), with_a_look(later("t12"))) == "extra_look"


@pytest.mark.parametrize("name", ["grip-fails", "battery-low", "box-not-on-deck"])
@pytest.mark.parametrize("known", [True, False])
def test_the_script_names_the_same_class(name, known):
    state, wanted = at_plan(name)
    assert envelope.classify_change(state.plan, wanted, envelope.ran_before(state) if known else None) == wanted["change"]["class"]


def test_the_class_written_in_the_plan_does_not_count():
    state, wanted = at_plan("grip-fails")
    wanted["change"]["class"] = "next_stage"
    assert envelope.classify_change(state.plan, wanted, envelope.ran_before(state)) == "repeat_after_look"


def test_a_look_that_moves_to_another_robot():
    new = later("t18")
    task(new, "t18")["robot_id"] = "rover-01"
    assert envelope.classify_change(plan_1(), new) == "other_robot_looks"


def test_the_same_tasks_in_another_order_or_on_another_robot():
    new = later("t12")
    new["tasks"][1], new["tasks"][2] = new["tasks"][2], new["tasks"][1]
    assert envelope.classify_change(plan_1(), new) == "reorder"
    new = later("t16")
    give_to(new, "t16", "rover-01")
    assert envelope.classify_change(plan_1(), new) == "reorder"


def test_work_that_ran_and_is_in_the_new_plan_repeats():
    state = failed_state("t12", "PATH_BLOCKED")
    assert envelope.classify_change(state.plan, later("t12"), envelope.ran_before(state)) == "repeat_after_look"
    state.attempts[state.tasks["t12"].attempt_id].state = "rejected"  # the robot was busy: nothing ran, so nothing repeats
    assert envelope.classify_change(state.plan, later("t12"), envelope.ran_before(state)) == "reorder"


def test_a_plan_that_leaves_out_work_that_is_still_to_do_is_for_the_lead():
    state = failed_state("t12", "PATH_BLOCKED")
    past, new = envelope.ran_before(state), later("t12")
    new["tasks"].remove(task(new, "t18"))
    assert envelope.classify_change(state.plan, new, past) == "none"
    assert envelope.classify_change(state.plan, later("t13"), past) == "none"  # the failed task itself, and no look settles it


def test_a_new_task_may_do_the_work_of_an_open_one():
    state, new = failed_state("t12", "PATH_BLOCKED"), later("t12")
    task(new, "t19")["after"] = ["t20"]
    task(new, "t18")["task_id"] = "t20"
    assert envelope.classify_change(state.plan, new, envelope.ran_before(state)) == "repeat_after_look"


def test_one_new_landing_does_not_stand_for_two_open_ones():
    state = failed_state("t3", "TIMEOUT")
    new = later("t3", state.plan)
    kept = [t for t in new["tasks"] if t["task_id"] not in ("t8", "t19")]
    landing = task(new, "t19") | {"task_id": "t20"}
    new["tasks"] = [*kept, landing]
    assert envelope.classify_change(state.plan, new, envelope.ran_before(state)) == "none"
    new["tasks"] = [*kept, landing, landing | {"task_id": "t21"}]
    assert envelope.classify_change(state.plan, new, envelope.ran_before(state)) != "none"


def _other_goal(new):
    new["goal_checks"][0]["args"][0] = "box_18"


def _less_proof(new):
    new["cannot_prove"].append("Whether the box is still red.")


def _other_success(new):
    task(new, "t12")["success"][0]["fresh"]["max_age"] = "M-age-box"


def _more_success(new):
    task(new, "t16")["success"].append(check("still", "mule-01", after="move_end", max_age="M-age-telemetry", prover="self"))


def _new_object(new):
    with_a_look(new, success=[check("on", "box_18", "mule-01/deck", after="release_end", max_age="M-age-relation")])


def _new_kind(new):
    new["tasks"].append({**task(new, "t12"), "task_id": "t20", "success": [check("clear", "home_base", after="move_end", max_age="M-age-box")]})


def _new_robot(new):
    task(new, "t12")["robot_id"] = "rover-02"


def _new_person_step(new):
    new["tasks"].append({**task(new, "t17"), "task_id": "t20", "person": {"step": "fix_layout"}})


def _two_changes(new):
    with_a_look(new)
    give_to(new, "t16", "rover-01")


@pytest.mark.parametrize("change", [_other_goal, _less_proof, _other_success, _more_success, _new_object, _new_kind, _new_robot,
                                    _new_person_step, _two_changes])
def test_everything_else_is_for_the_lead(change):
    new = later("t12")
    change(new)
    klass = envelope.classify_change(plan_1(), new)
    assert klass == "none"
    assert not envelope.fits(klass, ALL, LEFT)


def test_other_words_and_stages_change_nothing():
    new = case_plan("box-not-on-deck")
    task(new, "t16")["words"] = "Drive home."
    assert envelope.classify_change(plan_1(), new) == "extra_look"


@pytest.mark.parametrize("klass", ["extra_look", "repeat_after_look", "other_robot_looks"])
def test_a_class_fits_when_it_is_allowed_and_has_budget(klass):
    assert envelope.fits(klass, (klass,), LEFT)
    assert not envelope.fits(klass, (klass,), NONE_LEFT)  # the budget is spent
    assert not envelope.fits(klass, ("reorder",), LEFT)  # the operator did not allow it
    assert not envelope.fits(klass, (klass,), {})


def test_reorder_needs_no_permission_and_the_next_stage_no_budget():
    assert envelope.fits("reorder", (), LEFT)
    assert not envelope.fits("reorder", ALL, NONE_LEFT)
    assert envelope.fits("next_stage", ("next_stage",), NONE_LEFT)
    assert not envelope.fits("next_stage", (), LEFT)
