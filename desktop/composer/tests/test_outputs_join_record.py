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
DIRECTIONS = {"base.velocity_command": "robot_takes", "base.odometry": "robot_gives", "base.stop_state": "robot_gives"}
LIBRARY = SimpleNamespace(roles={name: {"id": name, "direction": way} for name, way in DIRECTIONS.items()})


def made():
    facts = json.loads((SHAPES / "facts.json").read_text(encoding="utf-8"))
    matches = json.loads((SHAPES / "matches.json").read_text(encoding="utf-8"))
    matches["facts_hash"] = shapes.content_hash(facts)
    described = {
        "gaps": [],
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
        ],
    }
    return facts, described, matches


def intake(**changed):
    """A person who answered all three join fields; None takes one away."""
    message = {
        "schema": "hive.intake/v1",
        "robot_id": "rover-07",
        "not_provided": [],
        "by": "Tester",
        "inputs": [{"kind": "code", "path": ".", "repo": "https://example.org/x", "commit": "7" * 40}],
        "command_entry": "/cmd_vel",
        "security": "none",
        "other_command_sources": [],
    } | changed
    return {key: value for key, value in message.items() if value is not None}


def build(facts, described, matches, network=NETWORK, body="wheeled_base", message=None):
    return join_record.build(message or intake(), body, network, facts, described, matches, LIBRARY)


def with_stop(described, matches):
    matches["matches"].append(
        matches["matches"][0]
        | {
            "role": "base.stop_state",
            "brick": "base.stop",
            "tried": [{"how": "structure", "brick": "base.stop", "fits": True, "why": "It fits."}],
        }
    )
    described["facts"].append(
        {"id": "base.stop_command.service", "kind": "service", "value": "estop", "status": "confirmed", "sources": []}
    )


def complete(message=None, facts_change=None):
    facts, described, matches = made()
    with_stop(described, matches)
    if facts_change:
        facts_change(facts)
        matches["facts_hash"] = shapes.content_hash(facts)
    return build(facts, described, matches, message=message)


def joystick(facts):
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


def test_with_all_three_answers_hive_may_command():
    record, gaps = complete()
    assert record["may_command"] is True and record["security_mode"] == "none"


@pytest.mark.parametrize(
    "unanswered, gap",
    [
        ("security", "join.security"),
        ("other_command_sources", "join.other_command_sources"),
        ("command_entry", "join.command_entry"),
    ],
)
def test_silence_is_no_answer(unanswered, gap):
    record, gaps = complete(intake(**{unanswered: None}))
    assert record["may_command"] is False and gap in {one["id"] for one in gaps}
    assert record["security_mode"] == ("unknown" if unanswered == "security" else "none")


def test_a_command_entry_that_the_code_does_not_show_is_a_conflict():
    record, gaps = complete(intake(command_entry="/other/cmd_vel"))
    assert record["may_command"] is False
    assert ("join.command_entry", "conflict") in {(one["id"], one["kind"]) for one in gaps}


def test_what_the_person_names_is_declared_and_what_only_the_code_shows_stops_commanding():
    record, _ = complete(intake(other_command_sources=["radio of the safety pilot"]), joystick)
    assert {(one["what"].split()[0], one["declared"]) for one in record["other_command_sources"]} == {
        ("radio", True),
        ("teleop_twist_joy", False),
    }
    assert record["may_command"] is False
    record, _ = complete(intake(other_command_sources=["teleop_twist_joy on the desk"]), joystick)
    assert record["other_command_sources"] == [{"what": "teleop_twist_joy on the desk", "declared": True}]
    assert record["may_command"] is True


def test_two_parts_with_one_role_get_no_command_input():
    facts, described, matches = made()
    with_stop(described, matches)
    matches["matches"].append(matches["matches"][0] | {"part": "base2"})
    record, gaps = build(facts, described, matches)
    assert record["command_inputs"] == [] and record["may_command"] is False
    assert "join.two_parts.base.velocity_command" in {one["id"] for one in gaps}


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


def test_no_address_is_ever_made_up():
    with pytest.raises(join_record.NoRecord, match="ip"):
        build(*made(), network={"host_name": "x", "ros_domain_id": 1})


def test_a_sender_of_the_robots_own_counts_as_declared_by_its_package():
    def second(facts):
        command = next(one for one in facts["facts"] if one["kind"] == "topic" and one["direction"] == "subscribes")
        facts["facts"].append(command | {"id": "teleop.topic", "direction": "publishes", "package": "tiny_teleop"})

    record, _ = complete(intake(other_command_sources=["tiny_teleop on the desk"]), second)
    assert record["may_command"] is True
    assert record["other_command_sources"] == [{"what": "tiny_teleop on the desk", "declared": True}]


def test_a_time_out_that_the_description_calls_unsafe_is_to_be_changed():
    facts, described, matches = made()
    described["gaps"].append(
        {"id": "base.command_timeout", "kind": "unsafe_setting", "about": "base", "text": "The base has no time-out.",
         "blocks": "all_motion", "closed_by": "robot_owner"}
    )  # fmt: skip
    record, _ = build(facts, described, matches)
    assert "The base has no time-out." in record["settings_to_change"]


def test_the_action_of_a_released_arm_controller_is_a_command_input():
    """Its match holds the parameter that loads the controller, and the action stands only in the released package."""
    facts, described, matches = made()
    loaded = facts["facts"][0] | {"id": "arm_controller.type", "kind": "parameter", "value": "arm_controller/type"}
    facts["facts"].append(loaded)
    matches["facts_hash"] = shapes.content_hash(facts)
    action = {
        "kind": "action",
        "name": "/arm_controller/follow_joint_trajectory",
        "direction": "serves",
        "message_type": "control_msgs/action/FollowJointTrajectory",
    }
    matches["matches"] = [
        matches["matches"][0]
        | {"role": "arm.trajectory_action", "part": "arm", "interface": ["arm_controller.type"], "endpoint": action}
    ]
    described["facts"] = [
        {
            "id": "arm.trajectory_action.action",
            "kind": "action",
            "value": action["name"],
            "status": "set_by_rule",
            "sources": [],
        }
    ]
    library = SimpleNamespace(
        roles={"arm.trajectory_action": {"id": "arm.trajectory_action", "direction": "robot_takes"}}
    )
    record, _ = join_record.build(intake(), "fixed_arm", NETWORK, facts, described, matches, library)
    [arm] = record["command_inputs"]
    assert (arm["channel"], arm["target"]) == ("ros_action", "/rover_07/arm_controller/follow_joint_trajectory")
    assert arm["message_type"] == action["message_type"]
