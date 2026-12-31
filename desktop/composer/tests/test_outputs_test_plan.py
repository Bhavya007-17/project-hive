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
    given["limits"] = [one for one in given["limits"] if one["id"] != "creep.speed"]
    plan, _, missing = test_plan.build("c1", given, NOTHING)
    assert not moves(plan) and any("creep.speed" in one for one in missing)
    assert [test["test_id"] for test in plan["tests"] if test["kind"] == "skill"] == ["drive_step"]  # it has 2 s
    assert any("no time limit" in one for one in missing)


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
