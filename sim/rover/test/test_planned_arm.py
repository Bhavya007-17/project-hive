"""MoveIt moves the arm between the poses of a pick, over a free floor, at a tenth of the speed that its maker allows."""

import math

import numpy as np
import pytest
from hive_sim_rover.picker import DOWN_TO_BOX_M, FREE_POSE_M
from hive_sim_rover.planned_arm import PlannedArm
from hive_sim_rover.rover import ARM

DOMAIN = 91
NODE = PlannedArm
START = (-3.0, -3.0)  # free on all sides
RIGHT_RAD = math.radians(52)
REACH_M = 0.385
FASTEST_RADPS = {"joint_1": 0.4712, "joint_2": 0.7854, "joint_3": 0.7854, "joint_4": 0.4712, "joint_5": 0.9425}


def grip_point(arm, joints):
    """Reach and height of the grip point and how far the jaws point up, from the joint angles."""
    upper = joints["joint_2"] + math.pi / 2
    forearm = joints["joint_2"] + joints["joint_3"]
    hand = forearm - joints["joint_4"]
    line = forearm + arm.forearm_rise_rad
    reach = arm.shoulder_ahead_m + arm.upper_arm_m * math.cos(upper) + arm.forearm_m * math.cos(line) + arm.hand_m * math.cos(hand)
    height = arm.shoulder_z_m + arm.upper_arm_m * math.sin(upper) + arm.forearm_m * math.sin(line) + arm.hand_m * math.sin(hand)
    return reach, height, hand


def test_the_jaws_come_straight_down_around_a_box_and_slowly(rover):
    """The box has 6.5 mm free on each side and nothing ahead. A sway would push it, a tilt would press on its edge."""
    rover.wait_until_ready()
    arm, seen, speeds = rover.geometry, [], []
    rover.move_arm(arm.joints_at(*FREE_POSE_M, rover.position["joint_1"]))
    rover.move_arm(arm.joints_at(*FREE_POSE_M, RIGHT_RAD))
    rover.move_arm(arm.joints_at(REACH_M, DOWN_TO_BOX_M[0], RIGHT_RAD))

    def look():
        seen.append(grip_point(arm, rover.position))
        speeds.append([abs(rover.velocity[joint]) for joint in ARM])

    watch = rover.create_timer(0.02, look)
    for z_m in [*DOWN_TO_BOX_M[1:], *reversed(DOWN_TO_BOX_M[:-1])]:
        rover.move_arm(arm.joints_at(REACH_M, z_m, RIGHT_RAD))
    rover.destroy_timer(watch)
    reach, height, tilt = np.array(seen).T
    print(f"{len(seen)} looks, reach {reach.min():.4f} to {reach.max():.4f} m, height {height.min():.4f} to {height.max():.4f} m, "
          f"tilt {tilt.min():+.4f} to {tilt.max():+.4f} rad, fastest {np.round(np.max(speeds, axis=0), 2)} rad/s")
    assert len(seen) > 100
    assert abs(reach - REACH_M).max() < 0.005 and abs(tilt).max() < 0.02
    assert height.min() == pytest.approx(DOWN_TO_BOX_M[-1], abs=0.002)
    assert all(np.max(speeds, axis=0) <= np.array([FASTEST_RADPS[joint] for joint in ARM]))


def test_the_jaws_close_no_further_than_they_can(rover):
    """The simulated model does not have this limit. MoveIt then takes the limit as the goal."""
    rover.wait_until_ready()
    path = rover.plan("gripper", {"gripper_joint": 0.03}).joint_trajectory
    assert path.points[-1].positions[path.joint_names.index("gripper_joint")] == pytest.approx(0.056, abs=2e-4)


def test_a_goal_outside_the_limits_does_not_move_the_arm(rover):
    rover.wait_until_ready()
    before = {joint: rover.position[joint] for joint in ARM}
    with pytest.raises(RuntimeError, match="MoveIt error"):
        rover.move_arm(before | {"joint_4": -1.8})
    end_s = rover.now_s() + 1.0
    rover.wait(lambda: rover.now_s() > end_s, 5)
    assert all(abs(rover.position[joint] - before[joint]) < 0.002 for joint in ARM)
