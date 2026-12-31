"""A box in the jaws falls when the rover drives, and stays when it stands. This is a rule that Bhavya set for the simulation,
not a measurement of a real grip. The judge is Gazebo's true place of the box."""

import math

import pytest
from conftest import empty_jaws, pause, set_box, set_place
from hive_sim_rover.bench import DECK_HEIGHT_M
from hive_sim_rover.loader import Loader
from hive_sim_rover.picker import BOX_M, FREE_POSE_M, Box
from hive_sim_rover.route import in_odometry

DOMAIN = 74
NODE = Loader
AHEAD_M = 0.521  # from the middle of the rover, in reach of its arm
BEHIND = (0.42, 0.38, math.pi - 0.1)  # reach, height and joint_1: the box hangs over the floor behind the rover


def lifted(box):
    return box.z_m == pytest.approx(FREE_POSE_M[1], abs=0.01)


def on_the_floor(box):
    return box.z_m == pytest.approx(BOX_M / 2, abs=0.002) and box.tilt_rad < 0.01


@pytest.fixture
def held(rover, truth):
    """The rover stands somewhere and holds the box up."""
    set_place("block", 0.0, 3.0, DECK_HEIGHT_M / 2)
    pause(rover, 0.1)
    empty_jaws(rover)
    stands = truth.of("rover_01")
    x_m, y_m, yaw_rad = in_odometry((stands.x_m, stands.y_m, stands.yaw_rad), (AHEAD_M, 0.0, 0.0))
    set_box(Box(x_m, y_m, yaw_rad))
    pause(rover, 0.5)
    rover.pick(Box(AHEAD_M, 0.0))
    pause(rover, 0.2)
    assert lifted(truth.of("red_box")) and rover.holds()


def test_a_rover_that_stands_keeps_the_box(rover, truth, held):
    pause(rover, 5.0)
    assert lifted(truth.of("red_box")) and rover.holds()


@pytest.mark.parametrize("forward_mps, turn_radps", [(0.1, 0.0), (-0.1, 0.0), (0.0, 0.3)], ids=["ahead", "back", "turn"])
def test_the_box_falls_when_the_rover_drives(rover, truth, held, forward_mps, turn_radps):
    """The obstacle stop sees the arm and the box when they reach out in front, and lets the rover only drive backward. So
    for the other two the arm first turns the box to behind the rover."""
    if forward_mps >= 0:
        rover.swing(BEHIND[2])
        rover.move_arm(rover.geometry.joints_at(*BEHIND))
        assert rover.holds()
    before = truth.of("rover_01")
    rover.drive(forward_mps, turn_radps, 1.0)
    rover.stop()
    pause(rover, 1.0)
    now, box = truth.of("rover_01"), truth.of("red_box")
    way_m, turned_rad = math.dist(now[:2], before[:2]), math.remainder(now.yaw_rad - before.yaw_rad, math.tau)
    print(f"rover {way_m:.3f} m and {turned_rad:+.3f} rad, box {tuple(box)}, gap {rover.position['gripper_joint']:.4f} m")
    assert way_m > 0.02 or abs(turned_rad) > 0.05, "the rover has not driven"
    assert on_the_floor(box)
    assert not rover.holds()


def test_a_dropped_box_lies_where_it_fell_and_can_be_picked_up_again(rover, truth, held):
    rover.drive(-0.1, 0.0, 4.0)
    rover.stop()
    assert on_the_floor(truth.of("red_box"))
    rover.open_jaws()
    rover.forget_box()
    rover.fold_arm()
    rover.pick(rover.drive_up_to_box())
    pause(rover, 0.2)
    assert lifted(truth.of("red_box")) and rover.holds()
