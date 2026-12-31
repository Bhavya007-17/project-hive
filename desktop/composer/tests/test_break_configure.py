"""Robots that nearly get a skill, written by somebody else than the owner of composer.configure. All are made up."""

import copy

import pytest

from .test_configure import GROUND, Arm, Rover, card, fact, granted, of, stopping, with_camera

ARM = ["arm_step", "move_arm"]


@pytest.mark.parametrize("name", ["base.velocity_command.topic", "base.odometry.topic"])
def test_a_name_that_is_only_a_guess_grants_nothing(name):
    robot = Rover()
    robot.facts[name] = fact(name, "/cmd_vel", status="unconfirmed", hint="The README says so.")
    assert granted(robot.made()) == []


@pytest.mark.parametrize("other", ["before", "after"])
def test_an_endless_joint_of_another_model_excuses_no_missing_range(other):
    robot = Arm()
    del robot.facts["arm.elbow.position_limit"]
    twin = next(one for one in robot.raw["facts"] if one["id"] == "elbow.joint") | {
        "id": "elbow.joint.2", "joint_type": "continuous"}
    robot.raw["facts"].insert(0 if other == "before" else len(robot.raw["facts"]), twin)
    done = robot.made()
    assert not set(ARM) & set(granted(done))
    assert any("arm.elbow.position_limit" in ident for ident in stopping(done, "move_arm"))


def test_a_joint_that_every_model_calls_endless_needs_no_range():
    robot = Arm()
    del robot.facts["arm.elbow.position_limit"]
    joint = next(one for one in robot.raw["facts"] if one["id"] == "elbow.joint")
    joint["joint_type"] = "continuous"
    robot.raw["facts"].append(joint | {"id": "elbow.joint.2"})
    assert "move_arm" in granted(robot.made())


def test_an_arm_whose_joints_nobody_knows_moves_nothing():
    robot = Arm()
    robot.facts = {name: one for name, one in robot.facts.items() if one["kind"] != "joint"}
    assert not set(ARM) & set(granted(robot.made()))


def test_the_joints_of_another_part_lend_no_limit():
    robot = Arm()
    robot.facts = {name.replace("arm.", "left_arm."): one | {"id": name.replace("arm.", "left_arm.")}
                   for name, one in robot.facts.items()}
    assert not set(ARM) & set(granted(robot.made()))


def test_the_values_of_another_part_lend_no_limit():
    robot = Rover()
    robot.facts = {name.replace("base.", "second_base."): one | {"id": name.replace("base.", "second_base.")}
                   for name, one in robot.facts.items()}
    assert granted(robot.made()) == []


@pytest.mark.parametrize("status", ["unconfirmed", "set_by_rule"])
def test_a_time_out_that_is_only_a_hint_is_said_in_a_gap(status):
    robot = Rover()
    robot.facts["base.command_timeout"] |= {"status": status} | (
        {"hint": "The README says so."} if status == "unconfirmed" else {"derived_from": {"rule": "x", "facts": []}})
    done = robot.made()
    row = [one for one in done["limits"] if one["id"] == "base.speed"]
    assert row and "navigate_to" in granted(done)  # its own test stops the base and looks


@pytest.mark.parametrize("value", [[0.0, 0.4], "0.4", True, None, float("nan"), float("inf"), 10**400],
                         ids=lambda one: str(one)[:12])
def test_a_speed_limit_that_is_no_plain_number_grants_nothing(value):
    robot = Rover()
    robot.facts["base.speed_limit"]["value"] = value
    done = robot.made()
    assert not {"navigate_to", "drive_step"} & set(granted(done))
    assert of(done, "limits", "base.speed") is None


@pytest.mark.parametrize("value", [[2.0, -1.0], [1.0, 1.0], [1.0], [], [float("-inf"), 1.0], [None, 1.0], 3.0])
def test_a_range_that_is_none_moves_no_arm(value):
    robot = Arm()
    robot.facts["arm.elbow.position_limit"]["value"] = value
    assert not set(ARM) & set(granted(robot.made()))


def test_a_gray_camera_does_not_become_color_by_a_second_stream():
    robot = with_camera()
    robot.cards[-1]["field_status"][0]["status"] = "conflict"
    robot.cards.append(card("color_camera", id="second"))
    assert "give_view" not in granted(robot.made())


def test_a_camera_that_belongs_to_no_match_does_not_stand_in_for_the_bound_one():
    robot = with_camera()
    del robot.matches["sensor.color_image"]
    assert "give_view" not in granted(robot.made())


def test_a_gap_that_stops_everything_leaves_no_skill_that_moves():
    robot = Rover()
    robot.gaps = [{"id": "unsafe.base.command_timeout", "kind": "unsafe_setting", "about": "base.command_timeout",
                   "blocks": "all_motion", "closed_by": "robot_owner", "text": "It is off."}]
    done = robot.made()
    assert granted(done) == ["hold"]  # it only sends zero, and contracts/ counts it as no motion
    assert of(done, "gaps", "unsafe.base.command_timeout") == robot.gaps[0]  # nothing made it weaker


def test_a_gap_of_an_earlier_step_is_never_opened_again():
    robot = Rover()
    robot.gaps = [{"id": "g", "kind": "conflict", "about": "something.else", "blocks": "skills", "text": "Not settled.",
                   "skills": ["navigate_to"], "closed_by": "person"}]
    done = robot.made()
    assert "navigate_to" not in granted(done) and "drive_step" in granted(done)


@pytest.mark.parametrize("margins", [
    [("creep.speed", 0.05), ("creep.speed", 0.09)], [("creep.speed", 0.09), ("creep.speed", 0.05)]])
def test_of_two_margins_on_one_limit_the_lower_wins(margins):
    robot = Rover()
    robot.margins = tuple({"limit_id": name, "value": value, "unit": "m/s", "by": "Tester", "at": 1.0, "says": "Slower."}
                          for name, value in margins)
    done = robot.made()
    assert of(done, "limits", "creep.speed")["max"] == 0.05
    assert of(done, "skills", "drive_step")["params"]["properties"]["speed_mps"]["maximum"] == 0.05


def test_a_margin_on_the_robots_own_limit_reaches_every_card():
    robot = Rover()
    robot.margins = ({"limit_id": "base.speed", "value": 0.06, "unit": "m/s", "by": "Tester", "at": 1.0,
                      "says": "Slower."},)
    speed = of(robot.made(), "skills", "drive_step")["params"]["properties"]["speed_mps"]
    assert (speed["minimum"], speed["maximum"]) == (-0.06, 0.06)


def test_a_very_high_limit_of_the_robot_never_lifts_the_margin():
    robot = Rover()
    robot.facts["base.speed_limit"]["value"] = 1e17
    done = robot.made()
    assert of(done, "skills", "drive_step")["params"]["properties"]["speed_mps"]["maximum"] == 0.1


def test_two_robots_that_are_made_after_each_other_share_nothing():
    first = Rover().made()
    kept = copy.deepcopy(first)
    slow = Rover()
    slow.facts["base.speed_limit"]["value"] = 0.02
    slow.made()
    assert first == kept and Rover().made() == kept


def test_every_skill_of_the_body_has_its_card():
    robot = Rover()
    robot.matches, robot.cards, robot.facts = {}, [], {}
    done = robot.made()
    assert set(GROUND) <= {one["skill"] for one in done["skills"]} and granted(done) == []
