"""A driven square gives one smooth path on odometry/filtered, and its heading comes from the motion sensor alone.
Everything here is what the rover itself measures. How far that is from its true place is not compared."""

import math

import numpy as np
import pytest
from hive_sim_rover.rover import NAME
from nav_msgs.msg import Odometry
from rclpy.qos import QoSProfile, ReliabilityPolicy, qos_profile_sensor_data
from rclpy.time import Time
from sensor_msgs.msg import Imu
from tf2_msgs.msg import TFMessage

DOMAIN = 80
START = (-3.0, -3.0)
SIDE_M = 0.6
EVERY_ONE = QoSProfile(depth=50, reliability=ReliabilityPolicy.BEST_EFFORT)
FORWARD_MPS, TURN_RADPS = 0.3, 0.75


def heading(turn):
    return math.atan2(2 * (turn.w * turn.z + turn.x * turn.y), 1 - 2 * (turn.y**2 + turn.z**2))


def stamp_s(header):
    return Time.from_msg(header.stamp).nanoseconds / 1e9


def row(message):
    pose, speed = message.pose.pose, message.twist.twist.linear.x
    return stamp_s(message.header), pose.position.x, pose.position.y, heading(pose.orientation), speed


def test_square_gives_one_smooth_path(rover):
    path, wheels, gyro, frames = [], [], [], []
    keep = [
        rover.create_subscription(Odometry, "odometry/filtered", lambda m: path.append(row(m)), EVERY_ONE),
        rover.create_subscription(Odometry, "diff_drive_controller/odom", lambda m: wheels.append(row(m)), EVERY_ONE),
        rover.create_subscription(
            Imu, "imu/data", lambda m: gyro.append((stamp_s(m.header), m.angular_velocity.z)), qos_profile_sensor_data
        ),
        rover.create_subscription(TFMessage, "tf", lambda m: frames.extend(m.transforms), 100),
    ]
    assert rover.wait(lambda: len(path) > 50 and len(wheels) > 50 and len(gyro) > 50, 20)
    assert (rover.odom.header.frame_id, rover.odom.child_frame_id) == (f"{NAME}/odom", f"{NAME}/base_link")
    start_s = path[-1][0]

    def turned_rad():
        return np.unwrap([at[3] for at in path])[-1]

    for side in range(4):
        x, y = path[-1][1:3]
        rover.drive_until(lambda: math.hypot(path[-1][1] - x, path[-1][2] - y) > SIDE_M, FORWARD_MPS, 0, 6)
        assert math.hypot(path[-1][1] - x, path[-1][2] - y) > SIDE_M, "the filter does not see the wheels' speed"
        before_rad = turned_rad()
        rover.drive_until(lambda: turned_rad() - before_rad > math.pi / 2, 0, TURN_RADPS, 6)
        assert turned_rad() - before_rad > math.pi / 2
    rover.drive(0, 0, 1.0)
    end_s = path[-1][0]
    for listener in keep:
        rover.destroy_subscription(listener)

    t, x, y, yaw, _ = np.array([at for at in path if start_s <= at[0] <= end_s]).T
    yaw = np.unwrap(yaw)
    gaps, steps, turns = np.diff(t), np.hypot(np.diff(x), np.diff(y)), abs(np.diff(yaw))
    print(f"{len(t)} messages in {end_s - start_s:.1f} s, longest gap {gaps.max():.3f} s")
    print(f"longest step {steps.max() * 1000:.1f} mm, turned {math.degrees(yaw[-1] - yaw[0]):.1f} degrees")
    assert (len(t) - 1) / (t[-1] - t[0]) >= 49 and gaps.min() > 0 and gaps.max() < 0.1
    assert (steps <= 1.5 * FORWARD_MPS * gaps + 0.002).all(), "the path jumps"
    assert (turns <= 2.0 * TURN_RADPS * gaps + 0.005).all(), "the heading jumps"

    gt, rate = np.array([at for at in gyro if start_s <= at[0] <= end_s]).T
    by_gyro = float(np.sum((rate[1:] + rate[:-1]) / 2 * np.diff(gt)))
    wheel_yaw = np.unwrap([at[3] for at in wheels if start_s <= at[0] <= end_s])
    by_wheels = wheel_yaw[-1] - wheel_yaw[0]
    by_filter = yaw[-1] - yaw[0]
    print(f"heading: filter {by_filter:.3f}, motion sensor {by_gyro:.3f}, wheels {by_wheels:.3f} rad")
    assert abs(by_wheels - by_gyro) > 0.3, "the wheels do not skid here, so this test shows nothing"
    assert abs(by_filter - by_gyro) < 0.03

    base = [f for f in frames if f.child_frame_id == f"{NAME}/base_link" and start_s <= stamp_s(f.header) <= end_s]
    assert {f.header.frame_id for f in base} == {f"{NAME}/odom"}
    assert len(base) / (end_s - start_s) >= 49
    assert len({stamp_s(f.header) for f in base}) == len(base), "two programs send this frame"
    _, wheel_x, wheel_y, _, wheel_speed = np.array([at for at in wheels if start_s <= at[0] <= end_s]).T
    by_wheels_m = np.hypot(np.diff(wheel_x), np.diff(wheel_y)).sum()
    print(f"way: filter {steps.sum():.3f} m, wheels {by_wheels_m:.3f} m, their highest speed {wheel_speed.max():.4f} m/s")
    assert steps.sum() == pytest.approx(by_wheels_m, rel=0.01)
    # The controller reports the mean of its last 10 rounds of 10 ms. It takes the way of a round from one reading of the
    # simulator's clock and the time from a second one (controller_manager 4.45.2, controller_manager.cpp:3369 and 3398).
    # When a tick of 2 ms falls between them, one round counts as 8 ms, and one message says 0.3075 at a true 0.3 m/s.
    one_short_round = (9 + 10 / 8) / 10
    highest_mps = one_short_round * FORWARD_MPS + 1e-6
    assert wheel_speed.max() <= highest_mps, "the wheels report more than the highest speed they are allowed"
