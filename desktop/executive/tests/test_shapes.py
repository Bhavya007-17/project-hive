import sys
from pathlib import Path

import pytest

from hive_exec import shapes
from hive_exec.shapes import SHAPES, shape_of, targets_of
from hive_exec.testing import build
from hive_exec.types import AttemptRec, MissionView, TaskRec

sys.path.append(str(Path(__file__).parent))  # pytest's import mode "importlib" does not add it
from test_cards import _plans, case_plan, cases, plan_1, script

TASK_12, TASK_14 = (next(task for task in plan_1()["tasks"] if task["task_id"] == name) for name in ("t12", "t14"))
EXPECTED = {
    "t1": "map", "t2": None, "t3": "search", "t4": "look_bound", "t5": "look_bound", "t6": "look_point", "t7": "look_confirm",
    "t8": "land", "t9": None, "t10": None, "t11": "look_robot", "t12": "drive", "t13": "dock", "t14": "pick", "t15": "place",
    "t16": "carry", "t17": None, "t18": "look_home", "t19": "land",
}


def _goals(node) -> list[dict]:
    if isinstance(node, dict):
        if node.get("schema") == "hive.goal/v1" and "attempt_id" in node:
            return [node]
        return [goal for value in node.values() for goal in _goals(value)]
    return [goal for value in node for goal in _goals(value)] if isinstance(node, list) else []


def _by_task(node) -> dict[str, dict]:
    return {goal["attempt_id"].split(".")[2]: goal for goal in _goals(node)}


def _name(task: dict) -> str | None:
    shape = shape_of(task)
    return shape.name if shape else None


def _state(*plans: dict, target: str | None = None) -> MissionView:
    tasks = {task["task_id"]: TaskRec(task) for plan in plans for task in plan["tasks"]}
    return MissionView(mission_id="m12", plan=plans[-1], goal_pins=plans[0]["goal_checks"], tasks=tasks, target=target)


def _check_goal(goal: dict, state: MissionView) -> None:
    task = state.tasks[goal["attempt_id"].split(".")[2]].task
    shape = shape_of(task)
    assert targets_of(shape, task, state) == goal["targets"]
    assert [s for s in goal["skills_allowed"] if s != "take_off" or shape.name == "search"] == list(shape.skills_allowed)
    assert goal["slow_after_s"] == shape.slow_after_s


def test_every_task_of_the_script_has_the_right_shape():
    assert {task["task_id"]: _name(task) for task in plan_1()["tasks"]} == EXPECTED


def test_a_draft_has_the_same_shapes_as_its_plan():
    draft = build.derive_draft(plan_1())
    assert {task["task_id"]: _name(task) for task in draft["tasks"]} == EXPECTED


def test_every_robot_task_of_every_case_has_a_shape():
    for case in cases().values():
        for plan in _plans(case["lines"]):
            assert all(shape_of(task) for task in plan["tasks"] if task["kind"] != "person"), case["id"]


def test_the_look_at_the_deck_and_the_repeated_search_look():
    assert _name(case_plan("box-not-on-deck")["tasks"][1]) == "look_deck"
    assert _name(case_plan("grip-fails")["tasks"][1]) == "look_bound"


def test_a_task_that_proves_nothing_known_has_no_shape():
    task = plan_1()["tasks"][0]
    task["success"] = [shapes.check("saved", "m12", after="ending", max_age="M-age-relation")]
    assert shape_of(task) is None
    assert shape_of({**task, "kind": "observe"}) is None


def test_the_twelve_goals_of_the_script():
    goals = _by_task(script())
    assert len(goals) == 12
    for task_id, goal in goals.items():
        _check_goal(goal, _state(plan_1(), target=None if task_id in ("t1", "t3", "t4") else "box_17"))


@pytest.mark.parametrize("case_id", ["stop-all", "wifi-gap", "agent-restart", "executive-restart", "grip-fails",
                                     "pilot-takes-over", "model-silent", "box-not-on-deck", "battery-low"])
def test_the_goals_of_the_cases(case_id):
    goals = _by_task(cases()[case_id]["lines"])
    assert goals
    for goal in goals.values():
        target = next(iter(goal["targets"].get("objects", [])), None)
        _check_goal(goal, _state(plan_1(), case_plan(case_id), target=target))


def test_the_look_that_confirms_takes_the_box_that_the_rover_was_sent_to():
    goals = _by_task(cases()["two-boxes-fit"]["lines"])
    state = _state(plan_1())
    state.attempts["m12.r1.t6.a1"] = AttemptRec("m12.r1.t6.a1", "t6", "rover-01", 1, "observe", goals["t6"], 0.0)
    _check_goal(goals["t7"], state)


def test_before_the_box_has_an_id_the_look_that_points_says_what_to_look_for():
    state = _state(plan_1())
    task = state.tasks["t6"].task
    assert targets_of(SHAPES["look_point"], task, state) == {"find": {"class": "box", "color": "red"}}


def test_a_box_that_the_plan_names_itself_is_the_target():
    state = _state(plan_1())
    task = state.tasks["t12"].task
    task["success"][1]["args"][0] = "box_23"
    assert targets_of(SHAPES["drive"], task, state) == {"objects": ["box_23"]}


def test_the_mule_carries_the_box_that_its_before_check_names():
    state = _state(plan_1(), target="box_17")
    task = state.tasks["t16"].task
    task["pre"][0]["args"][0] = "box_23"
    assert targets_of(SHAPES["carry"], task, state)["objects"] == ["box_23"]


def test_targets_fit_the_page_of_a_goal():
    state = _state(plan_1(), target="box_17")
    for rec in state.tasks.values():
        if shape := shape_of(rec.task):
            goal = build.goal(targets=targets_of(shape, rec.task, state), skills_allowed=list(shape.skills_allowed))
            build.pages.check(goal)


def test_the_margins_and_words_of_the_conditions():
    links = shapes.Links("mule-01", deck="mule-01/deck", partner="rover-01")
    assert [c["args"] for c in SHAPES["dock"].hold(links)] == [["rover-01"]]
    # Without the task that sets the event, the evidence must at least be newer than the goal.
    assert SHAPES["carry"].pre(links)[0]["fresh"] == {"after": "goal_sent", "max_age": "M-age-relation"}


def test_an_argument_that_a_check_leaves_out_is_none():
    task = plan_1()["tasks"][0]
    assert shapes.arg(task, "mapped", 1) == "M-coverage"
    assert shapes.arg(task, "mapped", 2) is None
    assert shapes.arg(task, "landed", 0) is None


def test_a_place_without_a_check_of_the_gripper_names_the_gripper_of_its_robot():
    state = _state(plan_1(), target="box_17")
    task = state.tasks["t15"].task
    task["success"] = task["success"][:1]
    assert targets_of(SHAPES["place"], task, state) == {"objects": ["box_17"], "parts": ["rover-01/gripper", "mule-01/deck"]}


def test_the_goal_of_a_grip_names_no_deck_while_no_mule_is_there():
    state = _state(plan_1(), target="box_17")
    pick = {k: v for k, v in state.tasks["t14"].task.items() if k != "hold"}  # the plan docks the mule after the grip
    assert targets_of(SHAPES["pick"], pick, state) == {"objects": ["box_17"], "parts": ["rover-01/gripper"]}


def test_a_robot_that_brings_the_box_names_the_box_its_gripper_and_the_zone():
    at, held = TASK_12["success"][0], TASK_14["success"][0]
    task = {"task_id": "t50", "kind": "task", "words": "Drive home with the box.", "robot_id": "rover-01",
            "success": [{**at, "args": ["rover-01", "home_base", "M-at-tol"]}, held]}
    assert _name(task) == "bring"
    assert targets_of(SHAPES["bring"], task, _state(plan_1(), target="box_17")) == {
        "objects": ["box_17"], "parts": ["rover-01/gripper"], "zones": ["home_base"]}


def test_what_to_look_for_comes_from_the_task_then_the_pins_then_the_plan():
    plan = plan_1()
    search = next(task for task in plan["tasks"] if task["task_id"] == "t3")
    look = next(task for task in plan["tasks"] if task["task_id"] == "t4")
    assert targets_of(SHAPES["look_bound"], look, _state(plan))["find"] == {"class": "box", "color": "red"}
    for check in (*plan["goal_checks"], *search["success"]):
        if check["pred"] in ("color", "class"):
            check["args"][1] = {"color": "blue", "class": "unknown_thing"}[check["pred"]]
    assert targets_of(SHAPES["look_bound"], look, _state(plan))["find"] == {"class": "unknown_thing", "color": "blue"}
    pinned = MissionView(mission_id="m12", plan=None, goal_pins=plan["goal_checks"], tasks={})
    assert targets_of(SHAPES["look_bound"], look, pinned)["find"] == {"class": "box", "color": "blue"}
    unpinned = MissionView(mission_id="m12", plan=plan, goal_pins=None, tasks={})
    assert targets_of(SHAPES["look_bound"], look, unpinned)["find"] == {"class": "box", "color": "blue"}
    assert targets_of(SHAPES["look_bound"], look, MissionView(mission_id="m12"))["find"] == {"class": "box"}


def test_the_pick_names_the_deck_of_its_own_handoff():
    state = _state(plan_1(), target="box_17")
    pick = state.tasks["t14"].task
    assert targets_of(SHAPES["pick"], pick, state)["parts"] == ["rover-01/gripper", "mule-01/deck"]
    other = {**state.tasks["t13"].task, "task_id": "t33", "handoff_id": "h2"}
    other["success"] = [{**other["success"][0], "args": ["mule-02/deck", "rover-01", "M-deck-gap"]}, *other["success"][1:]]
    state.tasks["t33"] = TaskRec(other)  # the docking for another box, newer than the one of this handoff
    assert targets_of(SHAPES["pick"], pick, state)["parts"] == ["rover-01/gripper", "mule-01/deck"]
    del state.tasks["t13"], state.tasks["t33"]  # without the docking, the robot that must stand still has the deck
    assert targets_of(SHAPES["pick"], pick, state)["parts"] == ["rover-01/gripper", "mule-01/deck"]
    pick["hold"].append(shapes.check("empty", "rover-01/gripper", after="goal_sent", max_age="M-age-relation"))
    assert targets_of(SHAPES["pick"], pick, state)["parts"] == ["rover-01/gripper", "mule-01/deck"]
