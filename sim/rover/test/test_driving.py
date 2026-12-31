"""When the commands end, the wheels stop in time and the arm holds. Times are on the simulation's clock."""

import numpy as np
import pytest
from hive_sim_rover.arm_geometry import FARTHEST_M
from hive_sim_rover.picker import FREE_POSE_M, folded_arm
from hive_sim_rover.planned_arm import PlannedArm
from hive_sim_rover.rover import ARM, WHEELS
from nav_msgs.msg import Odometry
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Imu

DOMAIN = 78
NODE = PlannedArm
START = (-3.0, -3.0)  # free on all sides
STANDS_STILL_RADPS = 0.02  # 1 mm/s at the edge of a wheel
BRAKES_BELOW = 0.95  # share of the speed before
BRAKING_STARTS_S = (0.4, 0.6)  # after the last command, controllers.yaml: 0.5
WATCH_S = 3.0
ARM_HOLDS_RAD = 0.01
WHEEL_RADIUS_M = 0.0508
HALF_TRACK_M = 0.61 * 1.34 / 2  # with the turning factor


def test_starts_with_the_folded_arm_and_open_jaws(rover):
    """Has to be the first test here. A kick when the rover is placed has turned the arm by 0.17 rad."""
    assert {joint: rover.position[joint] for joint in ARM} == pytest.approx(folded_arm(), abs=0.005)
    assert rover.position["gripper_joint"] == pytest.approx(0.141, abs=0.001)


def wheel_speeds(forward_mps, turn_radps):
    """What each wheel has to do. Turning left (plus) runs the left wheels backward."""
    left, right = (forward_mps + side * turn_radps * HALF_TRACK_M for side in (-1, 1))
    return {wheel: (left if wheel[1] == "l" else right) / WHEEL_RADIUS_M for wheel in WHEELS}


def drive_and_stop(rover, forward_mps, turn_radps):
    """Drives for 2 s. Returns the speeds at the end of it, and how long after the last command the last wheel began to
    brake and all wheels stood still for good, and the largest arm motion."""
    assert rover.wait(lambda: all(abs(rover.velocity[w]) < STANDS_STILL_RADPS for w in WHEELS), 5)
    arm = {joint: rover.position[joint] for joint in ARM}
    gyro_radps, odom = [], []
    listeners = [
        rover.create_subscription(Imu, "imu/data", lambda m: gyro_radps.append(m.angular_velocity.z), qos_profile_sensor_data),
        rover.create_subscription(
            Odometry, "diff_drive_controller/odom", lambda m: odom.append((m.twist.twist.linear.x, m.twist.twist.angular.z)), 50
        ),
    ]
    last_command_s = rover.drive(forward_mps, turn_radps, 2.0)
    for listener in listeners:
        rover.destroy_subscription(listener)
    wheels = {wheel: rover.velocity[wheel] for wheel in WHEELS}
    # single messages jitter, so odometry and gyro count as the mean of the last half second
    assert len(gyro_radps) > 50 and len(odom) > 50
    print("odometry from", np.min(odom[-25:], axis=0), "to", np.max(odom[-25:], axis=0))
    speeds = {"wheels": wheels, "odom": tuple(np.mean(odom[-25:], axis=0)), "gyro": np.mean(gyro_radps[-25:])}
    moved_at_s, slip, brakes_at_s = last_command_s, 0.0, {}

    def watch():
        nonlocal moved_at_s, slip
        slip = max(slip, *(abs(rover.position[j] - arm[j]) for j in ARM))
        for wheel, before in wheels.items():
            if abs(rover.velocity[wheel]) < BRAKES_BELOW * abs(before):
                brakes_at_s.setdefault(wheel, rover.joints_at_s)
        if any(abs(rover.velocity[w]) >= STANDS_STILL_RADPS for w in WHEELS):
            moved_at_s = rover.joints_at_s
        return rover.joints_at_s > last_command_s + WATCH_S

    assert rover.wait(watch, WATCH_S + 5)
    assert brakes_at_s.keys() == set(WHEELS), "a wheel never slowed down"
    return speeds, max(brakes_at_s.values()) - last_command_s, moved_at_s - last_command_s, slip


@pytest.mark.parametrize(
    "forward_mps, turn_radps, limit_s", [(0.3, 0, 1.0), (-0.1, 0, 1.0), (0, 0.75, 1.3), (0, -0.75, 1.3)]
)
def test_drives_as_told_and_stops_after_the_last_command(rover, record_property, forward_mps, turn_radps, limit_s):
    speeds, brakes_after_s, stopped_after_s, slip = drive_and_stop(rover, forward_mps, turn_radps)
    print(f"brakes after {brakes_after_s:.2f} s, stands after {stopped_after_s:.2f} s, arm moved {slip:.4f} rad, {speeds}")
    record_property("brakes_after_s", round(brakes_after_s, 3))
    record_property("stands_after_s", round(stopped_after_s, 3))
    assert speeds["wheels"] == pytest.approx(wheel_speeds(forward_mps, turn_radps), rel=0.05)
    assert speeds["odom"] == pytest.approx((forward_mps, turn_radps), abs=0.02)
    # How far the tires slip in a turn is a guess of the simulation, so only the direction of the true turn counts.
    if turn_radps:
        assert speeds["gyro"] * turn_radps > 0 and abs(speeds["gyro"]) > 0.1
    else:
        assert abs(speeds["gyro"]) < 0.05
    assert BRAKING_STARTS_S[0] < brakes_after_s <= BRAKING_STARTS_S[1]
    assert brakes_after_s < stopped_after_s <= limit_s
    assert slip < ARM_HOLDS_RAD


def test_one_clock_only(rover):
    """A second bridge in the same domain makes the time jump back."""
    assert rover.count_publishers("/clock") == 1


def test_arm_holds_after_its_last_command(rover):
    """The arm goes to a stretched pose, where gravity pulls most, and must stay there."""
    rover.wait_until_ready()
    goal = rover.geometry.joints_at(FARTHEST_M, 0.25, 0.0)
    for place in (rover.geometry.joints_at(*FREE_POSE_M, joint_1) for joint_1 in (rover.position["joint_1"], 0.0)):
        rover.move_arm(place)
    rover.move_arm(goal)
    assert rover.wait(lambda: all(abs(rover.position[j] - goal[j]) < ARM_HOLDS_RAD for j in ARM), 8)
    worst = 0.0
    end_s = rover.now_s() + 5.0

    def watch():
        nonlocal worst
        worst = max(worst, *(abs(rover.position[j] - goal[j]) for j in ARM))
        return rover.now_s() > end_s

    assert rover.wait(watch, 8)
    print(f"arm at most {worst:.4f} rad away from its goal in 5 s without a command")
    assert worst < ARM_HOLDS_RAD


@pytest.mark.parametrize("gap_m", [0.110, 0.141])
def test_empty_gripper_reaches_its_gap(rover, gap_m):
    result = rover.move_gripper(gap_m)
    print(f"gap {result.state.position[0]:.4f} m, reached {result.reached_goal}, stalled {result.stalled}")
    assert result.reached_goal and not result.stalled
    assert result.state.position[0] == pytest.approx(gap_m, abs=0.0015)
    # one servo moves both jaws, so the left one has to stand at half of the gap
    assert rover.wait(lambda: abs(rover.position["left_jaw_joint"] - rover.position["gripper_joint"] / 2) < 0.0005, 2), (
        rover.position["left_jaw_joint"]
    )
