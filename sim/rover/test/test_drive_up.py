"""The rover drives up to a box that stands before it and picks it. The judge is Gazebo's true place of the box."""

import math

import pytest
from conftest import pause, set_box, set_place
from hive_sim_rover.bench import DECK_HEIGHT_M
from hive_sim_rover.loader import Loader
from hive_sim_rover.picker import FREE_POSE_M, Box
from hive_sim_rover.route import in_odometry

DOMAIN = 88
NODE = Loader


# meters ahead and to the left of the rover, and how the box is turned
@pytest.mark.parametrize("ahead_m, left_m, turned_deg", [(0.90, 0.0, 0), (0.75, 0.30, 40), (0.80, -0.35, -15)])
def test_drives_up_to_a_box_and_picks_it(rover, truth, ahead_m, left_m, turned_deg):
    set_place("block", 0.0, 3.0, DECK_HEIGHT_M / 2)
    pause(rover, 0.1)
    rover.open_jaws()
    rover.show_box_in_jaws()  # MoveIt refuses to forget a box that it does not know
    rover.forget_box()
    rover.fold_arm()
    stands = truth.of("rover_01")
    set_box(Box(*in_odometry((stands.x_m, stands.y_m, stands.yaw_rad), (ahead_m, left_m, math.radians(turned_deg)))))
    pause(rover, 0.5)
    box = rover.drive_up_to_box()
    print(f"the box is {box.x_m:.3f} m ahead and {1000 * box.y_m:+.0f} mm to the left")
    rover.pick(box)
    pause(rover, 0.2)
    assert truth.of("red_box").z_m == pytest.approx(FREE_POSE_M[1], abs=0.01)
    assert rover.holds()
