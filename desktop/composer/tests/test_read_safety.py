"""A switched-off command timeout stops motion; a joystick node is named."""

import pytest

from hive_common import pages
from hive_composer.read import safety

SOURCE = {"kind": "code_line", "input": "code1", "file": "a.py", "lines": [1, 1], "quote": "x"}


def fact(name, value):
    return {"id": "a.parameter", "kind": "parameter", "name": name, "value": value, "sources": [SOURCE]}


def test_a_switched_off_timeout_blocks_all_motion_and_only_the_owner_closes_it():
    gap, = safety.gaps([fact("velocity_timeout", 0.0), fact("velocity_timeout", 2.0), fact("rate", 0)], [])
    assert (gap["kind"], gap["blocks"], gap["closed_by"]) == ("unsafe_setting", "all_motion", "robot_owner")
    assert pages.errors(gap, "hive.gap/v1") == []


def test_another_source_of_commands_is_named():
    gap, = safety.gaps([], [{"package": "teleop_twist_joy", "source": SOURCE}, {"package": "rclcpp", "source": SOURCE}])
    assert gap["kind"] == "command_source" and pages.errors(gap, "hive.gap/v1") == []


@pytest.mark.parametrize("name", ["cmd_vel_timeout", "command_timeout", "cmd_timeout", "velocity_timeout"])
@pytest.mark.parametrize("value, blocks", [(0, True), (0.0, True), (-1, True), (False, True), (0.5, False), (True, False), ("", False), (None, False)])
def test_each_timeout_of_commands_is_watched_and_only_zero_or_less_switches_it_off(name, value, blocks):
    assert len(safety.gaps([fact(f"base.{name}", value)], [])) == blocks


@pytest.mark.parametrize("name", ["timeout", "scan_timeout", "cmd_vel_timeout_s", "cmd_vel_timeout.enabled"])
def test_the_timeout_of_something_else_stops_no_motion(name):
    assert safety.gaps([fact(name, 0)], []) == []


def test_a_fact_that_is_no_parameter_switches_nothing_off():
    assert safety.gaps([fact("cmd_vel_timeout", 0) | {"kind": "topic"}], []) == []


@pytest.mark.parametrize("package", ["joy", "joy_linux", "teleop_twist_joy", "teleop_twist_keyboard", "joy_teleop", "teleop_tools"])
def test_each_known_sender_is_named_in_a_launch_file_and_in_a_command(package):
    gap, = safety.gaps([], [{"package": package, "source": SOURCE}])
    assert package in gap["text"] and gap["source"] == SOURCE
    assert safety.sender([f"/opt/ros/jazzy/lib/{package}/{package}"]) == package
    assert safety.sender(["bash", "-c", f"ros2 run '{package}' node"]) == package


@pytest.mark.parametrize("package", ["joystick_drivers", "joy_tester", "my_teleop_twist_joy", "teleop"])
def test_a_package_that_only_sounds_like_a_sender_is_not_named(package):
    assert safety.gaps([], [{"package": package, "source": SOURCE}, {"source": SOURCE}]) == []
    assert safety.sender(["ros2", "run", package, "node"]) == ""
