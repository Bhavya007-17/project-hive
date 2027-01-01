"""The plan and the graph of the example robots of contracts/."""

import json
import math
from pathlib import Path

import pytest
from hive_common import pages
from hive_composer import shapes
from hive_composer.outputs import test_plan

EXAMPLES = Path(__file__).parents[3] / "contracts/package/examples"
ROBOTS = ("rover-01", "mule-01", "drone-01")
NOTHING = {"facts": [], "launch_nodes": []}


def package(robot):
    return json.loads((EXAMPLES / f"package--{robot}.json").read_text("utf-8"))


def moves(plan):
    return [step for test in plan["tests"] for step in test["steps"] if step["kind"] == "move"]


@pytest.mark.parametrize("robot", ROBOTS)
def test_every_pending_skill_and_every_unconfirmed_fact_has_a_test(robot):
    given = package(robot)
    plan, graph, _ = test_plan.build("c1", given, NOTHING, skill_cap_s=120)
    tested = {test["test_id"] for test in plan["tests"] if test["kind"] == "skill"}
    assert tested == {card["skill"] for card in given["skills"] if card["state"] == "granted_pending_test"}
    about = {ident for test in plan["tests"] for ident in test["about"]}
    assert {fact["id"] for fact in given["facts"] if fact["status"] != "confirmed"} <= about
    assert pages.errors(plan, "hive.test_plan/v1") == [] == pages.errors(graph, "hive.expected_graph/v1")
    assert plan["plan_hash"] == shapes.content_hash({k: v for k, v in plan.items() if k != "plan_hash"})
    ids = [test["test_id"] for test in plan["tests"]]
    assert all(ids.index(need) < number for number, test in enumerate(plan["tests"]) for need in test["needs"])


def test_the_numbers_of_a_motion_come_from_the_limits_and_the_notes():
    plan, _, _ = test_plan.build("c1", package("rover-01"), NOTHING, skill_cap_s=120)
    (drive,) = [step for step in moves(plan) if step["motion"] == "drive"]
    assert (drive["distance_m"], drive["speed_mps"], drive["max_distance_m"], drive["max_time_s"]) == (0.2, 0.1, 0.3, 2)
    assert all(step.get("angle_rad", 0) <= math.radians(5) + 1e-4 for step in moves(plan))


def test_no_limit_means_no_motion_and_no_time_limit_means_no_skill_test():
    given = package("rover-01")
    given["limits"] = [one for one in given["limits"] if not (one["quantity"] == "speed" and "skills" in one)]
    plan, _, missing = test_plan.build("c1", given, NOTHING)
    assert not moves(plan) and any("speed margin" in one for one, _ in missing)
    assert not [test for test in plan["tests"] if test["kind"] == "skill"]  # no skill is tried before a small motion
    assert any("the small first motion" in one for one, _ in missing)


def test_the_outline_is_taken_before_every_test_that_moves_the_base():
    for robot in ("rover-01", "mule-01"):
        given = package(robot)
        given["facts"] = [one for one in given["facts"] if one["kind"] != "footprint"]
        plan, _, _ = test_plan.build("c1", given, NOTHING, skill_cap_s=120)
        ids = [test["test_id"] for test in plan["tests"]]
        base = {
            card["skill"] for card in given["skills"] if card["motion_class"] == "base" and card["needs_motion_grant"]
        }
        needs = {test["test_id"]: set(test["needs"]) for test in plan["tests"]}
        for test in plan["tests"]:
            if test["kind"] == "ground_motion":
                assert "footprint" in needs[test["test_id"]] and ids.index("footprint") < ids.index(test["test_id"])
            if test["test_id"] in base:
                assert "base_motion" in needs[test["test_id"]]


def test_every_flying_test_has_a_safety_pilot():
    plan, _, _ = test_plan.build("c1", package("drone-01"), NOTHING, skill_cap_s=120)
    assert all(test.get("pilot") for test in plan["tests"] if test["tier"] > 1)


def test_the_graph_takes_only_what_the_code_gives():
    given = package("rover-01")
    node = {"what": "node", "package": "unilidar", "source": {"input": "code1", "file": "robot.launch.py"}}
    facts = {
        "facts": [
            {"id": "scan.topic", "kind": "topic", "value": "unilidar/cloud", "sources": []},
            {"id": "scan_qos.qos", "kind": "qos", "value": "best_effort", "of": "scan.topic"},
        ],
        "launch_nodes": [
            node | {"name": "lidar", "namespace": ""},
            node | {"name": "{n}"},
            node | {"name": "odom", "hangs_on": ["x.parameter"]},
        ],
        "packages": [],
    }
    _, graph, missing = test_plan.build("c1", given, facts, skill_cap_s=120)
    assert [(one["name"], one["reliability"]) for one in graph["topics"]] == [("/unilidar/cloud", "best_effort")]
    assert [one["name"] for one in graph["nodes"]] == ["/lidar"]
    assert any("delivery setting" in one for one, _ in missing)


def test_the_graph_has_the_names_that_the_robot_itself_shows():
    given = package("rover-01")
    lidar = next(one for one in given["streams"] if one["topic"].endswith("unilidar/cloud"))
    source = {"kind": "code_line", "input": "code1", "file": "src/lidar.py", "lines": [1, 1], "quote": "x"}
    node = {"what": "node", "package": "lidar", "program": "lidar.py", "name": "lidar", "namespace": "rover_01",
            "arguments": [], "renames": [], "settings": [], "source": source}
    facts = {
        "facts": [
            {"id": "scan.topic", "kind": "topic", "value": "unilidar/cloud", "package": "lidar", "sources": [source]},
            {"id": "scan_qos.qos", "kind": "qos", "value": "best_effort", "of": "scan.topic"},
        ],
        "launch_nodes": [node],
        "packages": [{"name": "lidar", "programs": [{"name": "lidar.py", "files": ["src/lidar.py"]}]}],
    }
    _, graph, _ = test_plan.build("c1", given, facts, skill_cap_s=120)
    assert lidar["topic"] == "/rover_01/unilidar/cloud"
    assert [one["name"] for one in graph["topics"]] == ["/rover_01/unilidar/cloud"]
    assert [one["name"] for one in graph["nodes"]] == ["/rover_01/lidar"]


def test_the_rows_are_found_by_what_they_bound_not_by_their_names():
    given = package("rover-01")
    for number, row in enumerate(given["limits"]):
        row["id"] = f"row{number}.{row['quantity']}"
    plan, _, _ = test_plan.build("c1", given, NOTHING, skill_cap_s=120)
    assert {step["motion"] for step in moves(plan)} == {"drive"}  # the arm skills of this robot are blocked


def test_an_arm_that_may_be_tested_turns_one_joint_slowly_and_closes_the_empty_gripper():
    given = package("rover-01")
    for card in given["skills"]:
        if card["skill"] == "move_arm":
            card["state"] = "granted_pending_test"
    given["facts"].append(
        {
            "id": "arm.elbow.velocity_limit",
            "kind": "velocity_limit",
            "value": 2.0,
            "unit": "rad/s",
            "status": "confirmed",
            "sources": [
                {
                    "kind": "urdf_element",
                    "input": "code1",
                    "file": "arm.urdf",
                    "lines": [3, 3],
                    "ref": "//joint[@name='elbow']",
                    "quote": '<limit velocity="2.0"/>',
                }
            ],
        }
    )
    plan, _, missing = test_plan.build("c1", given, NOTHING, skill_cap_s=120)
    (joint,) = [step for step in moves(plan) if step["motion"] == "joint"]
    assert (joint["part"], joint["speed_radps"], joint["angle_rad"]) == ("elbow", 0.2, round(math.radians(5), 4)), (
        missing
    )
    assert [step["gap_m"] for step in moves(plan) if step["motion"] == "gripper"] == [0.141, 0.056]  # open, then close


def test_a_wheel_is_never_taken_for_the_joint_of_the_arm():
    given = package("rover-01")
    for card in given["skills"]:
        if card["skill"] == "move_arm":
            card["state"] = "granted_pending_test"
    given["facts"].append(
        {
            "id": "base.left_wheel.velocity_limit",
            "kind": "velocity_limit",
            "value": 20.0,
            "unit": "rad/s",
            "status": "confirmed",
            "sources": [
                {
                    "kind": "urdf_element",
                    "input": "code1",
                    "file": "base.urdf",
                    "lines": [3, 3],
                    "ref": "//joint[@name='left_wheel']",
                    "quote": '<limit velocity="20"/>',
                }
            ],
        }
    )
    plan, _, missing = test_plan.build("c1", given, NOTHING, skill_cap_s=120)
    assert not [step for step in moves(plan) if step["motion"] == "joint"]
    assert "No arm test is written: no joint of the arm has a velocity limit." in dict(missing)


def test_a_robot_with_nothing_granted_and_no_stream_still_has_the_graph_to_compare():
    given = package("rover-01")
    given |= {"skills": [dict(card, state="blocked") for card in given["skills"]], "streams": [], "facts": []}
    plan, _, _ = test_plan.build("c1", given, NOTHING)
    assert [test["test_id"] for test in plan["tests"]] == ["graph_match"]


def moved(robot):
    """Every skill that the example grants waits for its test, and what keeps the robot safe is not yet seen."""
    given = package(robot)
    for card in given["skills"]:
        if card["state"] != "blocked":
            card["state"] = "granted_pending_test"
    for fact in given["facts"]:
        if fact["kind"] in ("stop_interface", "command_timeout", "loss_action", "other_command_source"):
            fact["status"] = "unconfirmed"
    return given


def waits_for(plan):
    """Every test that each test waits for, directly or through another one."""
    found = {}
    for test in plan["tests"]:
        found[test["test_id"]] = set(test["needs"]).union(*(found[need] for need in test["needs"]))
    return found


@pytest.mark.parametrize("robot", ROBOTS)
def test_nothing_moves_before_the_stop_the_time_out_and_the_other_senders_are_looked_at(robot):
    plan, _, _ = test_plan.build("c1", moved(robot), NOTHING, skill_cap_s=60)
    still = {test["test_id"] for test in plan["tests"] if test["tier"] == 1} & {
        "streams_live", "graph_match", "live_parameters"
    }  # fmt: skip
    assert {"graph_match", "live_parameters"} <= still or robot == "drone-01"
    needs = waits_for(plan)
    for test in plan["tests"]:
        if test["tier"] > 1:
            assert still <= needs[test["test_id"]], test["test_id"]


@pytest.mark.parametrize("robot", ROBOTS)
def test_the_stop_is_tried_before_every_other_skill_that_moves_the_same_part(robot):
    given = moved(robot)
    plan, _, _ = test_plan.build("c1", given, NOTHING, skill_cap_s=60)
    needs = waits_for(plan)
    stops = [one for one in ("land", "hold") if one in needs]
    assert "hold" in stops
    if "land" in stops:
        assert "land" in needs["hold"]
    base = [card["skill"] for card in given["skills"]
            if card["skill"] in needs and card["needs_motion_grant"] and card["motion_class"] != "arm"]  # fmt: skip
    for skill in set(base) - set(stops):
        assert set(stops) <= needs[skill], skill


@pytest.mark.parametrize("robot", ROBOTS)
def test_without_a_test_of_the_stop_no_skill_that_moves_the_part_is_tested(robot):
    given = moved(robot)
    for card in given["skills"]:
        card.pop("timeout_s", None)
        if card["skill"] != "hold":
            card["timeout_s"] = 5
    plan, _, missing = test_plan.build("c1", given, NOTHING)
    tested = {test["test_id"] for test in plan["tests"] if test["kind"] == "skill"}
    moving = {card["skill"] for card in given["skills"] if card["needs_motion_grant"] and card["motion_class"] != "arm"}
    assert not tested & (moving - {"land"})
    named = {skill for _, skills in missing for skill in skills}
    pending = {card["skill"] for card in given["skills"] if card["state"] == "granted_pending_test"}
    assert pending - tested <= named


@pytest.mark.parametrize(("robot", "stop"), [("drone-01", "land"), ("rover-01", "hold"), ("mule-01", "hold")])
def test_a_stop_that_the_robot_does_not_have_keeps_every_other_move_back(robot, stop):
    given = moved(robot)
    for card in given["skills"]:
        card["state"] = "blocked" if card["skill"] == stop else "granted_pending_test"
    plan, _, missing = test_plan.build("c1", given, NOTHING, skill_cap_s=60)
    tested = {test["test_id"] for test in plan["tests"] if test["kind"] == "skill"}
    moving = {card["skill"] for card in given["skills"] if card["needs_motion_grant"] and card["motion_class"] != "arm"}
    assert not tested & (moving - {stop})
    named = {skill for _, skills in missing for skill in skills}
    assert moving - {stop} <= named
    assert stop == "hold" or "hold" in tested  # the other stop can still be tried alone


def test_a_stop_that_has_passed_its_test_holds_nothing_back():
    given = moved("rover-01")
    for card in given["skills"]:
        if card["skill"] == "hold":
            card["state"] = "tested"
    plan, _, _ = test_plan.build("c1", given, NOTHING, skill_cap_s=60)
    assert {"navigate_to", "drive_step"} <= {test["test_id"] for test in plan["tests"]}
