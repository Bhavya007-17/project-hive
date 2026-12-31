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
    drive, = [step for step in moves(plan) if step["motion"] == "drive"]
    assert (drive["distance_m"], drive["speed_mps"], drive["max_distance_m"], drive["max_time_s"]) == (0.2, 0.1, 0.3, 2)
    assert all(step.get("angle_rad", 0) <= math.radians(5) + 1e-4 for step in moves(plan))


def test_no_limit_means_no_motion_and_no_time_limit_means_no_skill_test():
    given = package("rover-01")
    given["limits"] = [one for one in given["limits"] if not (one["quantity"] == "speed" and "skills" in one)]
    plan, _, missing = test_plan.build("c1", given, NOTHING)
    assert not moves(plan) and any("speed margin" in one for one in missing)
    assert not [test for test in plan["tests"] if test["kind"] == "skill"]  # no skill is tried before a small motion
    assert any("the small first motion" in one for one in missing)


def test_the_outline_is_taken_before_every_test_that_moves_the_base():
    for robot in ("rover-01", "mule-01"):
        given = package(robot)
        given["facts"] = [one for one in given["facts"] if one["kind"] != "footprint"]
        plan, _, _ = test_plan.build("c1", given, NOTHING, skill_cap_s=120)
        ids = [test["test_id"] for test in plan["tests"]]
        base = {card["skill"] for card in given["skills"] if card["motion_class"] == "base" and card["needs_motion_grant"]}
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
    facts = {"facts": [{"id": "scan.topic", "kind": "topic", "value": "unilidar/cloud"},
                       {"id": "scan_qos.qos", "kind": "qos", "value": "best_effort", "of": "scan.topic"}],
             "launch_nodes": [{"name": "lidar", "namespace": ""}, {"name": "{n}"},
                              {"name": "odom", "hangs_on": ["x.parameter"]}]}
    _, graph, missing = test_plan.build("c1", given, facts, skill_cap_s=120)
    assert [(one["name"], one["reliability"]) for one in graph["topics"]] == [("/unilidar/cloud", "best_effort")]
    assert [one["name"] for one in graph["nodes"]] == ["/lidar"]
    assert any("delivery setting" in one for one in missing)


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
    given["facts"].append({"id": "arm.elbow.velocity_limit", "kind": "velocity_limit", "value": 2.0, "unit": "rad/s",
                           "status": "confirmed",
                           "sources": [{"kind": "urdf_element", "input": "code1", "file": "arm.urdf",
                                        "lines": [3, 3], "ref": "//joint[@name='elbow']", "quote": "<limit velocity=\"2.0\"/>"}]})
    plan, _, missing = test_plan.build("c1", given, NOTHING, skill_cap_s=120)
    joint, = [step for step in moves(plan) if step["motion"] == "joint"]
    assert (joint["part"], joint["speed_radps"], joint["angle_rad"]) == ("elbow", 0.2, round(math.radians(5), 4)), missing
    assert [step["gap_m"] for step in moves(plan) if step["motion"] == "gripper"] == [0.141, 0.056]  # open, then close


def test_a_wheel_is_never_taken_for_the_joint_of_the_arm():
    given = package("rover-01")
    for card in given["skills"]:
        if card["skill"] == "move_arm":
            card["state"] = "granted_pending_test"
    given["facts"].append({"id": "base.left_wheel.velocity_limit", "kind": "velocity_limit", "value": 20.0, "unit": "rad/s",
                           "status": "confirmed",
                           "sources": [{"kind": "urdf_element", "input": "code1", "file": "base.urdf",
                                        "lines": [3, 3], "ref": "//joint[@name='left_wheel']",
                                        "quote": "<limit velocity=\"20\"/>"}]})
    plan, _, missing = test_plan.build("c1", given, NOTHING, skill_cap_s=120)
    assert not [step for step in moves(plan) if step["motion"] == "joint"]
    assert "No arm test is written: no joint of the arm has a velocity limit." in missing


def test_a_robot_with_nothing_granted_and_no_stream_still_has_the_graph_to_compare():
    given = package("rover-01")
    given |= {"skills": [dict(card, state="blocked") for card in given["skills"]], "streams": [], "facts": []}
    plan, _, _ = test_plan.build("c1", given, NOTHING)
    assert [test["test_id"] for test in plan["tests"]] == ["graph_match"]
