import sys
from dataclasses import replace
from pathlib import Path

import pytest

from hive_exec.project import in_order, project, stages_of, state_now

sys.path.append(str(Path(__file__).parent))  # pytest's import mode "importlib" does not add it
from test_cards import case_plan, facts, first, flight, plan_1

TASKS = {task["task_id"]: task for task in plan_1()["tasks"]}
NOT_BESIDE = "sets the box on mule-01/deck, but that deck does not stand beside rover-01."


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
    (_some("t14"), {"target_known": True}, "t14 grips the box before rover-01 stands at it."),
    (_some("t13", "t14"), {"target_known": True}, "t14 grips the box before rover-01 stands at it."),
    (_some("t12", "t14", "t15"), {"target_known": True}, f"t15 {NOT_BESIDE}"),
    (_some("t15"), {"box_place": "gripper"}, f"t15 {NOT_BESIDE}"),
    (_some("t14"), {"done": _done("t12", "t13"), "box_place": "deck"}, "t14 grips the box, but the box is on the deck."),
    (_some("t15"), {"done": _done("t12", "t13")}, "t15 sets the box on the deck, but the box is on the floor."),
    (_some("t16", "t15"), {"box_place": "gripper"}, "t16 carries the box, but the box is in the gripper."),
    (_some("t1", "t3", "t8"), {}, "t3 flies before the safety pilot has said ready."),
    (_some("t18", "t19"), {"done": _done("t2", "t3", "t8")}, "t18 flies before the safety pilot has said ready."),
    (_some("t17", "t18"), {}, "The plan ends with the drone in the air: after t18 a task must land it."),
    (_some("t2", "t3", "t6"), {"done": _done("t1")}, "The plan ends with the drone in the air: after t3 a task must land it."),
    (_some("t12"), {"target_known": True, "drone_flying": True}, "t12 moves a robot on the floor while the drone is in the air."),
])
def test_what_cannot_work_is_named(tasks, known, finding):
    assert finding in first(project(tasks, facts(**known)))


def test_a_flight_of_its_own_fits_between_the_pilot_and_the_landing():
    done = _done("t1", "t2")
    land = {**TASKS["t8"], "after": ["t51"]}
    assert project([flight("take_off", "t50"), flight("fly", "t51", "t50"), land], facts(done=done)) == []
    search = [{**TASKS["t3"], "after": ["t50"]}, _some("t3", "t8")[1]]
    assert project([flight("take_off", "t50"), *search], facts(done=done)) == []


@pytest.mark.parametrize(("tasks", "known", "finding"), [
    ([flight("take_off", "t50"), {**TASKS["t8"], "after": ["t50"]}], {},
     "t50 flies before the safety pilot has said ready. Each flight needs its own pilot_ready step before it."),
    ([flight("take_off", "t50"), flight("take_off", "t51", "t50"), {**TASKS["t8"], "after": ["t51"]}], {"done": _done("t2")},
     "t51 takes off, but the drone is in the air already. Leave t51 out."),
    ([flight("fly", "t50")], {"done": _done("t2")},
     "The plan ends with the drone in the air: after t50 a task must land it."),
    ([flight("take_off", "t50"), {**TASKS["t10"], "after": ["t50"]}, {**TASKS["t8"], "after": ["t10"]}], {"done": _done("t2")},
     "t10 sends a person onto the floor while the drone is in the air. Land the drone before t10."),
])
def test_a_flight_of_its_own_keeps_the_rules_of_every_flight(tasks, known, finding):
    [found] = project(tasks, facts(**known))
    assert found.startswith(finding)


def test_a_flight_that_only_goes_somewhere_has_the_stage_of_the_task_it_makes_possible():
    look = [flight("take_off", "t50", "t17"), {**TASKS["t18"], "after": ["t50"]}, TASKS["t19"]]
    assert stages_of([_some("t17")[0], *look]) == {"t17": 4, "t50": 4, "t18": 4, "t19": 4}


def test_a_flight_that_a_person_ended_needs_the_pilot_again():
    done = _done("t1", "t2", "t3")
    assert project(_some("t4", "t8"), facts(done=done, drone_flying=True)) == []
    assert first(project(_some("t4", "t8"), facts(done=done))) == ["t4 flies before the safety pilot has said ready."]


def test_a_task_under_way_is_not_asked_whether_it_may_begin():
    rest = _some("t14", "t15", "t16", "t17", "t18", "t19")
    done = _done("t1", "t2", "t3", "t8", "t9", "t10", "t11", "t12", "t13")
    now = facts(done=done, target_known=True, box_place="gripper")
    assert first(project(rest, now)) == ["t14 grips the box, but the box is in the gripper."]
    assert project(rest, replace(now, running=frozenset(("t14",)))) == []


def test_a_grip_that_no_look_has_proved_may_be_finished_or_counted_on():
    done = _done("t1", "t2", "t3", "t8", "t9", "t10", "t11", "t12", "t13")
    now = facts(done=done, target_known=True, box_place="gripper", closed_on="rover-01")
    assert project(_some("t14", "t15", "t16", "t17", "t18", "t19"), now) == []
    assert project(_some("t15", "t16", "t17", "t18", "t19"), now) == []
    twice = [*_some("t14"), {**TASKS["t14"], "task_id": "t24", "after": ["t14"]}]
    assert first(project(twice, now)) == ["t24 grips the box, but the box is in the gripper."]


def test_a_plan_may_go_either_way_while_nobody_knows_whether_the_jaws_have_the_box():
    done = _done("t1", "t2", "t3", "t8", "t9", "t10", "t11", "t12", "t13")
    now = facts(done=done, target_known=True, box_place="unknown")
    assert project(_some("t14", "t15", "t16", "t17", "t18", "t19"), now) == []
    assert project(_some("t15", "t16", "t17", "t18", "t19"), now) == []
    assert first(project(_some("t16"), now)) == ["t16 carries the box, but the box is in the gripper or on the floor."]


def test_the_word_of_the_pilot_counts_for_one_flight():
    flight = _some("t18", "t19")
    assert project(flight, facts(done=_done("t17"))) == []
    assert first(project(flight, facts(done=_done("t17"), pilot_used=True))) == ["t18 flies before the safety pilot has said ready."]
    assert project(_some("t17", "t18", "t19"), facts(pilot_used=True)) == []
    assert project(flight, facts(done=_done("t17"), pilot_used=True, drone_flying=True)) == []  # the same flight goes on


def test_only_the_look_that_points_may_drive_under_the_drone():
    done = _done("t1", "t2", "t3")
    flying = {"done": done, "drone_flying": True}
    assert project(_some("t6", "t8"), facts(**flying)) == []
    assert first(project(_some("t11", "t8"), facts(**flying))) == ["t11 moves a robot on the floor while the drone is in the air."]


def _bring(task_id="t50", zone="home_base", **over):
    """The rover drives with the box in its jaws."""
    at, held = TASKS["t12"]["success"][0], TASKS["t14"]["success"][0]
    return {"task_id": task_id, "kind": "task", "words": "Drive home with the box.", "robot_id": "rover-01",
            "success": [{**at, "args": ["rover-01", zone, "M-at-tol"]}, {**held, "fresh": at["fresh"]}]} | over


@pytest.mark.parametrize("order", [
    ("t12", "t13", "t14", "t15", "t16"),  # the mule comes, then the rover grips
    ("t12", "t14", "t13", "t15", "t16"),  # the rover grips and stands still, then the mule comes
])
def test_every_order_that_can_work_passes(order):
    assert project(_some(*order), facts(target_known=True)) == []


def test_the_mule_may_come_to_a_rover_that_holds_the_box_already():
    assert project(_some("t13", "t15", "t16"), facts(target_known=True, box_place="gripper")) == []
    assert project(_some("t13", "t15"), facts(done=_done("t12", "t14"), target_known=True, box_place="gripper")) == []


def test_a_docking_is_over_when_one_of_the_two_robots_drives_off():
    now = facts(done=_done("t12", "t13", "t14"), target_known=True, box_place="gripper")
    assert project(_some("t15"), now) == []
    home = [_bring(), {**TASKS["t15"], "after": ["t50"]}]
    assert first(project(home, now)) == [f"t15 {NOT_BESIDE}"]
    second = {**TASKS["t13"], "task_id": "t51", "after": ["t50"]}
    assert project([_bring(), second, {**TASKS["t15"], "after": ["t51"]}], now) == []
    early = _some("t13", "t12", "t14", "t15")  # the rover drives to the box after the mule has come to it
    assert first(project(early, facts(target_known=True))) == [f"t15 {NOT_BESIDE}"]


def test_a_robot_can_only_bring_what_it_holds():
    empty = "t50 drives with the box in the gripper, but the box is on the floor."
    assert first(project([_bring()], facts(target_known=True))) == [empty]
    assert project([_bring()], facts(target_known=True, box_place="gripper")) == []
    assert first(project([_bring()], facts(target_known=True, box_place="gripper", drone_flying=True)))[0] == (
        "t50 moves a robot on the floor while the drone is in the air.")


def test_nobody_drives_to_a_box_that_is_in_the_jaws():
    assert first(project(_some("t12"), facts(target_known=True, box_place="gripper"))) == [
        "t12 drives to the box, but the box is in the gripper."]


def test_a_finished_drive_counts_until_the_robot_moved_or_the_box_was_lost():
    now = facts(done=_done("t12", "t13"), target_known=True)
    assert project(_some("t14", "t15"), now) == []
    assert first(project(_some("t14", "t15"), replace(now, outdated=frozenset(("t12", "t13"))))) == [
        "t14 grips the box before rover-01 stands at it.", f"t15 {NOT_BESIDE}"]
    assert project(_some("t12", "t14"), replace(now, outdated=frozenset(("t12", "t13")))) == []


def test_a_new_plan_starts_from_what_the_finished_tasks_left_behind():
    assert state_now(facts()) == []
    assert state_now(facts(done=_done("t1", "t2"))) == ["The floor is mapped.", "The safety pilot is ready for the next flight."]
    there = facts(done=_done("t1", "t12", "t13"), target_known=True)
    beside = ["The floor is mapped.", "rover-01 stands at the box.", "mule-01/deck is docked at rover-01."]
    assert state_now(there) == beside
    assert state_now(replace(there, box_place="gripper")) == [beside[0], beside[2]]
    assert state_now(replace(there, outdated=frozenset(("t12", "t13")))) == beside[:1]


def test_a_second_box_needs_its_own_drive_and_its_own_docking():
    again = [{**task, "task_id": f"t{i + 30}"} for i, task in enumerate(_some("t14", "t15"))]
    again[0]["after"], again[1]["after"] = ["t16"], ["t30"]
    found = first(project([*_some("t12", "t13", "t14", "t15", "t16"), *again], facts(target_known=True)))
    assert found == ["t30 grips the box before rover-01 stands at it.", "t30 grips the box, but the box is at home base already.",
                     f"t31 {NOT_BESIDE}"]


def test_a_search_for_the_next_box_starts_with_a_box_on_the_floor():
    home = {"done": _done("t1"), "box_place": "home"}
    assert project(_some("t2", "t3", "t8", "t12", "t13", "t14"), facts(**home)) == []
    assert first(project(_some("t12", "t13", "t14"), facts(target_known=True, **home))) == [
        "t14 grips the box, but the box is at home base already."]


def test_only_a_search_or_a_look_from_the_air_ties_the_box():
    air = "t12 moves a robot on the floor while the drone is in the air."
    not_tied = "t12 drives to the box before the box is tied to one LiDAR box."
    assert first(project(_some("t2", "t3", "t12", "t8"), facts(done=_done("t1")))) == [air]
    assert first(project(_some("t2", "t8", "t12"), facts(done=_done("t1")))) == [not_tied]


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
