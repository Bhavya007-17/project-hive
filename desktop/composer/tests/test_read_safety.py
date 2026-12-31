"""A switched-off command timeout stops motion; a joystick node is named."""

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
