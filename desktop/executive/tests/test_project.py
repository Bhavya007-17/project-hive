import sys
from dataclasses import replace
from pathlib import Path

import pytest

from hive_exec.project import in_order, project, stages_of

sys.path.append(str(Path(__file__).parent))  # pytest's import mode "importlib" does not add it
from test_cards import case_plan, facts, plan_1

TASKS = {task["task_id"]: task for task in plan_1()["tasks"]}


def _some(*task_ids):
    """Tasks of plan 1 in the given order, each waiting for the one before."""
    return [{**{k: v for k, v in TASKS[t].items() if k != "after"}, **({"after": [task_ids[i - 1]]} if i else {})}
            for i, t in enumerate(task_ids)]


def _done(*task_ids):
    return {t: TASKS[t] for t in task_ids}


def test_the_plan_of_the_script_fits_together():
    assert project(plan_1()["tasks"], facts()) == []


@pytest.mark.parametrize(("case_id", "over"), [
    ("stop-all", {"box_place": "floor"}), ("agent-restart", {"box_place": "floor"}), ("model-silent", {"box_place": "floor"}),
    ("wifi-gap", {"box_place": "gripper"}), ("executive-restart", {"box_place": "deck"}), ("pilot-takes-over", {"box_place": "home"}),
    ("grip-fails", {"box_place": "floor", "target_known": False}), ("box-not-on-deck", {"box_place": "gripper"}),
    ("battery-low", {"target_known": False}),
])
def test_the_plans_of_the_cases_fit_together(case_id, over):
    tasks = case_plan(case_id)["tasks"]
    left = {task["task_id"] for task in tasks}
    done = {t: task for t, task in TASKS.items() if t not in left}
    assert project(tasks, facts(**{"done": done, "target_known": True} | over)) == []


@pytest.mark.parametrize(("tasks", "known", "finding"), [
    (_some("t2", "t3", "t8"), {}, "t3 searches before the floor is mapped."),
    (_some("t12"), {}, "t12 drives to the box before the box is tied to one LiDAR box."),
    (_some("t13"), {"target_known": True}, "t13 docks the mule before the rover stands at the box."),
    (_some("t12", "t14"), {"target_known": True}, "t14 grips the box before the mule has docked."),
    (_some("t14"), {"target_known": True}, "t14 grips the box before the mule has docked."),
    (_some("t14"), {"done": _done("t12", "t13"), "box_place": "deck"}, "t14 grips the box, but the box is on the deck."),
    (_some("t15"), {"done": _done("t12", "t13")}, "t15 sets the box on the deck, but the box is still on the floor."),
    (_some("t16", "t15"), {"box_place": "gripper"}, "t16 carries the box, but the box is in the gripper."),
    (_some("t1", "t3", "t8"), {}, "t3 flies before the safety pilot has said ready."),
    (_some("t18", "t19"), {"done": _done("t2", "t3", "t8")}, "t18 flies before the safety pilot has said ready."),
    (_some("t17", "t18"), {}, "The plan ends with the drone in the air: after t18 a task must land it."),
    (_some("t2", "t3", "t6"), {"done": _done("t1")}, "The plan ends with the drone in the air: after t3 a task must land it."),
    (_some("t12"), {"target_known": True, "drone_flying": True}, "t12 moves a robot on the floor while the drone is in the air."),
])
def test_what_cannot_work_is_named(tasks, known, finding):
    assert finding in project(tasks, facts(**known))


def test_a_flight_that_a_person_ended_needs_the_pilot_again():
    done = _done("t1", "t2", "t3")
    assert project(_some("t4", "t8"), facts(done=done, drone_flying=True)) == []
    assert project(_some("t4", "t8"), facts(done=done)) == ["t4 flies before the safety pilot has said ready."]


def test_a_task_under_way_is_not_asked_whether_it_may_begin():
    rest = _some("t14", "t15", "t16", "t17", "t18", "t19")
    done = _done("t1", "t2", "t3", "t8", "t9", "t10", "t11", "t12", "t13")
    now = facts(done=done, target_known=True, box_place="gripper")
    assert project(rest, now) == ["t14 grips the box, but the box is in the gripper."]
    assert project(rest, replace(now, running=frozenset(("t14",)))) == []


def test_the_word_of_the_pilot_counts_for_one_flight():
    flight = _some("t18", "t19")
    assert project(flight, facts(done=_done("t17"))) == []
    assert project(flight, facts(done=_done("t17"), pilot_used=True)) == ["t18 flies before the safety pilot has said ready."]
    assert project(_some("t17", "t18", "t19"), facts(pilot_used=True)) == []
    assert project(flight, facts(done=_done("t17"), pilot_used=True, drone_flying=True)) == []  # the same flight goes on


def test_only_the_look_that_points_may_drive_under_the_drone():
    done = _done("t1", "t2", "t3")
    flying = {"done": done, "drone_flying": True}
    assert project(_some("t6", "t8"), facts(**flying)) == []
    assert project(_some("t11", "t8"), facts(**flying)) == ["t11 moves a robot on the floor while the drone is in the air."]


def test_a_second_box_needs_its_own_drive():
    again = [{**task, "task_id": f"t{i + 30}"} for i, task in enumerate(_some("t14", "t15"))]
    again[0]["after"], again[1]["after"] = ["t16"], ["t30"]
    found = project([*_some("t12", "t13", "t14", "t15", "t16"), *again], facts(target_known=True))
    assert found == ["t30 grips the box before the mule has docked.", "t30 grips the box, but the box is at home base already."]
    dock = {**TASKS["t13"], "task_id": "t40", "after": ["t16"]}
    found = project([*_some("t12", "t13", "t14", "t15", "t16"), dock], facts(target_known=True))
    assert found == ["t40 docks the mule before the rover stands at the box."]


def test_a_search_for_the_next_box_starts_with_a_box_on_the_floor():
    home = {"done": _done("t1"), "box_place": "home"}
    assert project(_some("t2", "t3", "t8", "t12", "t13", "t14"), facts(**home)) == []
    assert project(_some("t12", "t13", "t14"), facts(target_known=True, **home)) == [
        "t14 grips the box, but the box is at home base already."]


def test_only_a_search_or_a_look_from_the_air_ties_the_box():
    air = "t12 moves a robot on the floor while the drone is in the air."
    not_tied = "t12 drives to the box before the box is tied to one LiDAR box."
    assert project(_some("t2", "t3", "t12", "t8"), facts(done=_done("t1"))) == [air]
    assert project(_some("t2", "t8", "t12"), facts(done=_done("t1"))) == [not_tied]


def test_the_order_follows_after_and_then_the_plan_card():
    tasks = _some("t1", "t2", "t3")
    assert [t["task_id"] for t in in_order(tasks[::-1])] == ["t1", "t2", "t3"]
    tasks[0]["after"] = ["t3"]
    assert in_order(tasks) == []


def test_a_task_also_waits_for_the_one_whose_proof_decides_it():
    tasks = _some("t1", "t2", "t3")
    tasks[1]["only_if_unproven"] = "t3"  # t3 waits for t2, so neither can ever start
    assert [t["task_id"] for t in in_order(tasks)] == ["t1"]
    look, search = {**TASKS["t4"], "after": []}, {**TASKS["t3"], "after": []}
    assert [t["task_id"] for t in in_order([look, search])] == ["t3", "t4"]


def test_stages_never_go_down_along_after():
    stages = stages_of(_some("t12", "t2", "t3", "t8", "t17", "t18", "t19"))
    assert stages == {"t12": 3, "t2": 3, "t3": 3, "t8": 3, "t17": 4, "t18": 4, "t19": 4}


def test_a_landing_takes_the_stage_of_a_flight_that_is_already_over():
    assert stages_of(_some("t19"), _done("t17", "t18").values()) == {"t19": 4}
    assert stages_of(_some("t8"), _done("t2", "t3", "t12").values()) == {"t8": 2}  # the search, not the drive after it
    assert stages_of(_some("t8")) == {"t8": 2}
    alone = {k: v for k, v in TASKS["t19"].items() if k != "after"}  # it does not say that it waits for the look
    assert stages_of([*_some("t17", "t18"), alone])["t19"] == 4
