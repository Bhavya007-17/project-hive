"""The join record of the made-up tiny robot: what the code settles goes in, what it does not stays out with a gap."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from hive_common import pages

from hive_composer import shapes
from hive_composer.outputs import join_record

SHAPES = Path(__file__).parent / "shapes"
NETWORK = {"host_name": "rover-07.hive.lan", "ip": "10.42.0.17", "ros_domain_id": 17}
LIBRARY = SimpleNamespace(
    roles={
        "base.velocity_command": {"id": "base.velocity_command", "direction": "robot_takes"},
        "base.odometry": {"id": "base.odometry", "direction": "robot_gives"},
    }
)


def made():
    facts = json.loads((SHAPES / "facts.json").read_text(encoding="utf-8"))
    matches = json.loads((SHAPES / "matches.json").read_text(encoding="utf-8"))
    matches["facts_hash"] = shapes.content_hash(facts)
    described = {
        "facts": [
            {
                "id": "base.velocity_command.topic",
                "kind": "topic",
                "value": "cmd_vel",
                "status": "confirmed",
                "sources": [],
            },
            {
                "id": "base.command_timeout",
                "kind": "command_timeout",
                "value": 0.5,
                "status": "confirmed",
                "sources": [],
            },
        ]
    }
    return facts, described, matches


def build(facts, described, matches, network=NETWORK, body="wheeled_base"):
    return join_record.build("rover-07", body, network, facts, described, matches, LIBRARY)


def test_the_command_goes_under_the_robots_namespace_with_the_codes_timeout():
    record, gaps = build(*made())
    pages.check(record)
    [wheels] = record["command_inputs"]
    assert (wheels["target"], wheels["channel"], wheels["timeout_s"]) == ("/rover_07/cmd_vel", "ros_topic", 0.5)
    assert wheels["message_type"] == "geometry_msgs/msg/Twist" and wheels["part"] == "rover-07/base"
    assert record["ip"] == "10.42.0.17" and record["namespace"] == "/rover_07"


def test_without_a_stop_hive_only_reads():
    record, gaps = build(*made())
    assert record["may_command"] is False and "stop" not in record
    assert "join.no_stop" in {gap["id"] for gap in gaps}


@pytest.mark.parametrize("name", ["{ns}/cmd_vel", "~/cmd_vel"])
def test_a_name_that_nobody_could_read_is_no_command_input(name):
    facts, described, matches = made()
    described["facts"][0]["value"] = name
    record, gaps = build(facts, described, matches)
    assert record["command_inputs"] == [] and record["may_command"] is False
    assert {"join.input.base.velocity_command", "join.no_command_input"} <= {gap["id"] for gap in gaps}


def test_an_unsettled_name_and_a_missing_timeout_are_gaps():
    facts, described, matches = made()
    described["facts"][0]["status"] = "conflict"
    record, gaps = build(facts, described, matches)
    assert record["command_inputs"] == []
    facts, described, matches = made()
    del described["facts"][1]
    record, gaps = build(facts, described, matches)
    assert "timeout_s" not in record["command_inputs"][0]
    assert any(gap["id"].startswith("join.timeout") for gap in gaps)


def test_another_commander_is_listed_and_not_declared():
    facts, described, matches = made()
    facts["gaps"].append(
        {
            "id": "commander1",
            "kind": "command_source",
            "about": "other_command_source",
            "text": "teleop_twist_joy can command the robot beside Hive.",
            "blocks": "nothing",
            "closed_by": "person",
        }
    )
    matches["facts_hash"] = shapes.content_hash(facts)
    record, _ = build(facts, described, matches)
    assert record["other_command_sources"] == [
        {"what": "teleop_twist_joy can command the robot beside Hive.", "declared": False}
    ]


def test_no_address_is_ever_made_up():
    with pytest.raises(join_record.NoRecord, match="ip"):
        build(*made(), network={"host_name": "x", "ros_domain_id": 1})
