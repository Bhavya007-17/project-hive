import sys
from dataclasses import replace
from pathlib import Path

import pytest

from hive_exec import choose
from hive_exec.shapes import SHAPES, shape_of

sys.path.append(str(Path(__file__).parent))  # pytest's import mode "importlib" does not add it
from test_cards import fleet, plan_1

TASKS = {task["task_id"]: task for task in plan_1()["tasks"]}


def _pick(task_id, cards, used=None):
    return choose.pick(shape_of(TASKS[task_id]), TASKS[task_id], cards, used or {})


def _without(card, skill):
    return replace(card, skills=card.skills - {skill})


@pytest.mark.parametrize("task_id", [t for t, task in TASKS.items() if task["kind"] != "person"])
def test_the_only_one_that_can_is_chosen(task_id):
    card, dropped = _pick(task_id, fleet())
    assert card.robot_id == TASKS[task_id]["robot_id"]
    assert set(dropped) == {"rover-01", "mule-01", "drone-01"} - {card.robot_id}
    assert choose.why(shape_of(TASKS[task_id]), TASKS[task_id], fleet()) == TASKS[task_id].get("why_robot")


def test_each_dropped_robot_has_its_reason():
    rover, mule, drone = fleet()
    assert _pick("t3", [rover, mule, drone])[1] == {
        "rover-01": "It has no skill search_area.", "mule-01": "It has no skill search_area."}
    assert _pick("t12", [rover, mule, drone])[1] == {"mule-01": "It has no arm.", "drone-01": "It has no skill navigate_to."}
    assert _pick("t16", [rover, mule, drone])[1]["rover-01"] == "It has no deck."


def test_a_robot_without_a_color_camera_does_not_look_for_color():
    drone = fleet("drone-01")[0]
    blind = replace(drone, streams={k: v | {"can_prove": ["pose"]} for k, v in drone.streams.items()})
    assert _pick("t18", [blind]) == (None, {"drone-01": "It has no color camera."})


def test_a_paused_skill_drops_the_robot():
    card, dropped = _pick("t14", [_without(fleet("rover-01")[0], "pick")])
    assert card is None
    assert dropped == {"rover-01": "Its skill pick is paused."}


def test_a_drone_that_may_not_fly_takes_no_look():
    card, dropped = _pick("t4", [_without(fleet("drone-01")[0], "fly_to")])
    assert (card, dropped) == (None, {"drone-01": "Its skill fly_to is paused."})


def test_a_take_off_needs_no_skill_to_fly_somewhere():
    drone = _without(fleet("drone-01")[0], "fly_to")
    assert choose.cannot(SHAPES["take_off"], drone) is None
    assert choose.cannot(SHAPES["fly"], drone) == "Its skill fly_to is paused."


def test_the_robot_that_the_checks_name_does_it():
    card, dropped = _pick("t12", fleet("rover-02", "rover-01"))
    assert card.robot_id == "rover-01"
    assert dropped == {"rover-02": "The checks of t12 name rover-01."}


def test_a_robot_is_not_the_witness_of_its_own_place():
    card, dropped = _pick("t11", fleet("mule-01", "rover-01"))
    assert card.robot_id == "rover-01"
    assert dropped == {"mule-01": "It cannot be the witness of its own place."}


def test_of_several_that_can_the_lowest_id():
    card, dropped = _pick("t3", fleet("drone-03", "drone-02"))
    assert (card.robot_id, dropped) == ("drone-02", {})
    assert choose.why(SHAPES["search"], TASKS["t3"], fleet("drone-03", "drone-02")) == "Chosen from 2 robots that can."


def test_a_robot_that_no_other_task_uses_goes_first():
    assert _pick("t3", fleet("drone-01", "drone-02"), {"t9": "drone-01"})[0].robot_id == "drone-02"
    assert _pick("t3", fleet("drone-01", "drone-02"), {"t3": "drone-01"})[0].robot_id == "drone-01"


def test_the_robot_of_the_same_handoff_or_flight_goes_before_an_idle_one():
    task = {**TASKS["t15"], "success": TASKS["t15"]["success"][:1]}  # names no gripper
    rovers = fleet("rover-01", "rover-02")
    assert choose.pick(SHAPES["place"], task, rovers, {"h1": "rover-02", "t14": "rover-02"})[0].robot_id == "rover-02"
    drones = fleet("drone-01", "drone-02")
    assert _pick("t4", drones, {choose.FLIGHT: "drone-02", "t3": "drone-02"})[0].robot_id == "drone-02"
