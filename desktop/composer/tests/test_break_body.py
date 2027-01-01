"""Attacks on the kind of body: words that only sound like legs or wings, a wheel that is no wheel, and a robot of which the
files show nothing but a speed command. A wrong kind is worse than none, and a good robot should not be turned away by a
word about something else."""

import pytest
from hive_composer.describe import body

from .test_describe_body import ARM, DRIVES, MOVES, WHEELS, fact, joints, kind


@pytest.mark.parametrize("other", [
    fact("parameter", "convex_hull", name="collision_shape"), fact("topic", "/drone/pose"), fact("topic", "/table_legs"),
    fact("parameter", ["left_hip", "right_hip"], name="person_keypoints"), fact("parameter", "gait_recognition", name="model"),
    fact("topic", "/uav_landing_pad"),
], ids=["the hull of points", "a drone it follows", "the legs of a table", "the hips of a person", "how a person walks", "a landing pad"])
def test_a_word_about_something_else_does_not_turn_a_robot_with_wheels_away(other):
    assert kind(joints(*WHEELS) + [other], DRIVES) == ("wheeled_base", None)


@pytest.mark.parametrize("facts", [
    joints("a1 a2", "b1 b2", "c1 c2", "d1 d2") + [fact("parameter", 3, name="mouse_wheel_step")],
    joints("a1 a2", "b1 b2", "c1 c2", "d1 d2") + [fact("topic", "/joy/wheel_button")],
    joints("a1 a2 steering_wheel"),
    [fact("topic", "/encoder_wheel_lidar")],
], ids=["the wheel of a mouse", "the wheel of a joystick", "a wheel to steer by hand", "a wheel in a laser"])
def test_a_wheel_that_does_not_carry_the_robot_makes_no_sure_base(facts):
    named, _ = kind(facts, DRIVES, MOVES) if len(facts) > 4 else kind(facts, DRIVES)
    assert named is None or body.not_seen({"facts": facts}, named)


def test_nothing_but_a_speed_command_is_said_to_a_person():
    assert body.not_seen({"facts": []}, "wheeled_base") and body.not_seen({"facts": []}, "fixed_arm")
    assert not body.not_seen({"facts": joints(*WHEELS, ARM)}, "wheeled_base_with_arm")
