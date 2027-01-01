"""Buttons only for matched commands, never over a limit, none while a command timeout is off."""

import json
from pathlib import Path

import pytest
from hive_common import pages

from hive_composer.outputs import remote_list

from . import test_configure as robots

EXAMPLES = Path(__file__).parents[3] / "contracts/package/examples"
DESCRIPTION = {
    "facts": [
        one
        for number in (1, 2)
        for one in (
            {"id": f"arm.joint_{number}.joint", "kind": "joint", "value": f"joint_{number}", "status": "confirmed"},
            {
                "id": f"arm.joint_{number}.velocity_limit",
                "kind": "velocity_limit",
                "unit": "rad/s",
                "status": "confirmed",
            },
        )
    ]
}


def rover():
    join = json.loads((EXAMPLES / "join_record--rover.json").read_text(encoding="utf-8"))
    for entry, role in zip(join["command_inputs"], ("base.velocity_command", "arm.trajectory_action",
                                                    "gripper.command"), strict=True):  # fmt: skip
        entry["id"] = role
    limits = json.loads((EXAMPLES / "package--rover-01.json").read_text(encoding="utf-8"))["limits"]
    by_name = {"base.speed": "speed", "base.turn_rate": "turn_rate", "arm.speed_share": "joint_speed"}
    for row in limits:
        if row["id"] in by_name:
            row["quantity"] = by_name[row["id"]]
    for row in limits:
        if row["id"] == "arm.speed_share":
            row["unit"] = "rad/s"
    return join, limits


def build(join, limits, gaps=()):
    return remote_list.build(join, DESCRIPTION, limits, list(gaps), 1.0)


def test_every_matched_command_has_a_button_with_source_limit_and_release():
    join, limits = rover()
    card, gaps = build(join, limits)
    pages.check(card, "hive.remote_control/v1")
    assert {one["input"] for one in card["controls"]} == {entry["id"] for entry in join["command_inputs"]}
    assert all(one["source"] and one["limits"] and one["on_release"] and not one["passed"] for one in card["controls"])
    assert {"joint_1_plus", "joint_2_minus", "gripper_open", "drive_forward"} <= {one["id"] for one in card["controls"]}


def test_a_button_never_sends_more_than_its_row_allows():
    join, limits = rover()
    for row in limits:
        if row["quantity"] == "speed" and "skills" not in row:
            row["max"] = 0.05
    card, _ = build(join, limits)
    forward = next(one for one in card["controls"] if one["id"] == "drive_forward")
    assert forward["values"][0]["value"] == 0.05


def test_without_a_row_there_is_no_button_and_a_gap():
    join, limits = rover()
    card, gaps = build(join, [row for row in limits if row["quantity"] != "turn_rate"])
    assert not any(one["input"] == "base.velocity_command" for one in card["controls"])
    assert "remote.base.turn_rate" in {gap["id"] for gap in gaps}


def test_no_motion_button_while_a_command_timeout_is_off():
    join, limits = rover()
    off = {"kind": "unsafe_setting", "text": "The command timeout of the base is off."}
    card, gaps = build(join, limits, [off])
    assert card["controls"] == [] and len(gaps) == 3


# With the limit rows and the facts that the configure step really makes


def made(robot, wish=None, **changed):
    """(the list, its gaps) of a made-up robot of test_configure, with the join record of the example."""
    join, _ = rover()
    bound = {one["role"] for one in robot.matches.values()}
    join["command_inputs"] = [one for one in join["command_inputs"] if one["id"] in bound]
    rows = [row | (wish or {}).get(row["id"], {}) for row in robot.made()["limits"]]
    return remote_list.build(join | changed, {"facts": list(robot.facts.values())}, rows, [], 1.0)


def buttons(card):
    return {one["id"]: one for one in card["controls"]}


def test_the_rows_of_configure_give_every_part_its_buttons():
    card, gaps = made(robots.Rover())
    assert set(buttons(card)) == {"drive_forward", "drive_back", "turn_left", "turn_right"} and not gaps
    card, gaps = made(robots.with_gripper())
    assert {"shoulder_plus", "elbow_minus", "gripper_open", "gripper_close"} <= set(buttons(card)) and not gaps
    assert buttons(card)["shoulder_plus"]["limits"] == ["arm.joint_speed"]


def renamed(name):
    robot = robots.Arm()
    robot.facts["arm.elbow.joint"]["value"] = name
    return robot


@pytest.mark.parametrize("name", ["Elbow-Pitch", "left_shoulder_pitch_joint_of_the_upper_arm"])
def test_a_jog_sends_the_name_that_the_robot_knows_and_the_label_fits(name):
    card, _ = made(renamed(name))
    plus, minus = buttons(card)["elbow_plus"], buttons(card)["elbow_minus"]
    assert [one["values"][0]["field"] for one in (plus, minus)] == [name, name]
    assert plus["label"] != minus["label"] and len(plus["label"]) <= 24


def test_a_sliding_joint_gets_no_jog_in_radians():
    robot = robots.Arm()
    robot.facts["arm.elbow.velocity_limit"]["unit"] = "m/s"
    description = {"facts": list(robot.facts.values())}
    join, _ = rover()
    join["command_inputs"] = [one for one in join["command_inputs"] if one["id"] == "arm.trajectory_action"]
    card, gaps = remote_list.build(join, description, robots.Arm().made()["limits"], [], 1.0)
    assert set(buttons(card)) == {"shoulder_plus", "shoulder_minus"}
    assert "remote.arm.elbow" in {gap["id"] for gap in gaps}


def test_a_limit_of_zero_makes_no_button_that_does_nothing():
    card, gaps = made(robots.Rover(), {"base.speed": {"max": 0.0}})
    assert set(buttons(card)) == {"turn_left", "turn_right"}
    assert "remote.base.drive_forward" in {gap["id"] for gap in gaps}


def test_a_robot_that_hive_may_only_read_gets_no_button():
    card, gaps = made(robots.Rover(), may_command=False)
    assert card["controls"] == [] and [gap["about"] for gap in gaps] == ["base.velocity_command"]


class Drone(robots.Rover):
    """A made-up drone with everything that its limits and its commands need."""

    body = "multirotor"

    def __init__(self, *commands):
        super().__init__()
        self.facts = {
            one["id"]: one
            for one in (
                robots.fact("base.speed_limit", 5.0, "m/s"),
                robots.fact("base.vertical.speed_limit", 1.5, "m/s"),
                robots.fact("base.altitude_limit", 30.0, "m"),
            )
        }
        roles = ("base.flight_arm", "base.flight_mode", "base.flight_odometry", *commands)
        self.matches = {role: robots.match(role) for role in roles}
        self.cards, self.commands = [], commands

    def buttons(self, **take_off):
        join = json.loads((EXAMPLES / "join_record--drone.json").read_text(encoding="utf-8"))
        first = join["command_inputs"][0]
        join["command_inputs"] = [first | {"id": role, "part": "rover-01/base"} | (take_off if role == "base.takeoff_command" else {})
                                  for role in self.commands]
        description = {"facts": list(self.facts.values())}
        return remote_list.build(join, description, self.made()["limits"], [], 1.0)


def test_a_drone_takes_off_with_its_position_target_when_it_has_no_command_for_it():
    card, gaps = Drone("base.position_setpoint", "base.land_command").buttons()
    assert len(card["controls"]) == 8 and not gaps  # take off, six ways to fly, land
    up = buttons(card)["take_off"]
    assert (up["input"], up["values"][0]["value"]) == ("base.position_setpoint", 0.5)


def test_a_drone_with_its_own_take_off_command_gets_one_button_for_it():
    card, _ = Drone("base.takeoff_command", "base.position_setpoint", "base.land_command").buttons()
    ups = [one for one in card["controls"] if one["id"].startswith("take_off")]
    assert [one["input"] for one in ups] == ["base.takeoff_command"]


# A person sees only the label. Two buttons that look the same would move the wrong arm.


def labels(card):
    return {one["id"]: one["label"] for one in card["controls"]}


def test_two_long_joint_names_that_differ_only_in_the_middle_get_the_words_of_hive():
    robot = robots.Arm()
    robot.facts["arm.shoulder.joint"]["value"] = "robot_arm_left_joint_elbow_pitch"
    robot.facts["arm.elbow.joint"]["value"] = "robot_arm_right_joint_elbow_pitch"
    card, gaps = made(robot)
    assert labels(card) == {"shoulder_plus": "shoulder +", "shoulder_minus": "shoulder -",
                            "elbow_plus": "elbow +", "elbow_minus": "elbow -"} and not gaps  # fmt: skip


def two_grippers(second):
    join, limits = rover()
    grip = next(one for one in join["command_inputs"] if one["id"] == "gripper.command")
    join["command_inputs"] = [grip, grip | {"part": second}]
    limits += [row | {"id": f"second.{row['id']}", "applies_to": second} for row in limits
               if row.get("applies_to") == grip["part"]]  # fmt: skip
    return build(join, limits)


def test_two_grippers_say_which_one_they_open():
    card, gaps = two_grippers("rover-01/left_gripper")
    assert sorted(labels(card).values()) == ["Close gripper", "Close left_gripper", "Open gripper", "Open left_gripper"]
    assert not gaps


def test_two_buttons_that_cannot_be_told_apart_are_no_buttons():
    card, gaps = two_grippers("rover-01/the_gripper_of_the_left_arm")
    assert sorted(labels(card).values()) == ["Close gripper", "Open gripper"]
    assert {gap["about"] for gap in gaps} == {"gripper_open.the_gripper_of_the_left_arm",
                                              "gripper_close.the_gripper_of_the_left_arm"}  # fmt: skip


def test_a_join_record_that_names_one_command_of_a_part_twice_is_refused():
    with pytest.raises(ValueError, match="gripper.command"):
        two_grippers("rover-01/gripper")


def test_a_take_off_that_takes_no_height_gets_no_button_that_promises_one():
    """A brick for drones that take off on a call without a height made a button that named a height."""
    card, gaps = Drone("base.takeoff_command", "base.position_setpoint").buttons(
        channel="ros_service", target="/drone/takeoff", message_type="std_srvs/srv/Trigger")
    assert not [one for one in card["controls"] if one["id"].startswith("take_off")]
    assert any("a height of its own" in gap["text"] for gap in gaps)
