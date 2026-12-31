"""A 127 mm box ahead stops the rover in time, and it can still back away. Distances come from the rover's own LiDAR."""

import numpy as np
import pytest
from geometry_msgs.msg import TwistStamped
from hive_sim_rover.rover import WHEELS
from nav2_msgs.msg import CollisionMonitorState
from rclpy.qos import qos_profile_sensor_data
from rclpy.time import Time
from sensor_msgs.msg import PointCloud2
from sensor_msgs_py.point_cloud2 import read_points_numpy
from test_sensors import fixed_frames_of, in_base_link

DOMAIN = 92
START = (-1.2, -0.46)  # looks at the box, right of the block
FRONT_M, HALF_WIDTH_M = 0.217, 0.325  # outline, as in driving.yaml
STOP_ZONE_M = 0.317
MIN_POINTS = 4


class Watch:
    """Distance to the box ahead by the LiDAR, and the commands that reach the wheels."""

    def __init__(self, rover):
        self.rover, self.frames = rover, fixed_frames_of(rover)
        self.gaps, self.commands, self.states = [], [], []
        self.in_zone_since_s = None
        self.listeners = [
            rover.create_subscription(PointCloud2, "unilidar/cloud_filtered", self.on_cloud, qos_profile_sensor_data),
            rover.create_subscription(TwistStamped, "diff_drive_controller/cmd_vel", self.on_command, 50),
            rover.create_subscription(CollisionMonitorState, "collision_monitor_state", self.states.append, 10),
        ]

    def on_cloud(self, cloud):
        points = read_points_numpy(cloud, ("x", "y", "z"), skip_nans=True)
        x, y, z = in_base_link(points[np.isfinite(points).all(axis=1)], cloud.header.frame_id, self.frames).T
        ahead = np.sort(x[(x > FRONT_M) & (x < 1.5) & (abs(y) < HALF_WIDTH_M) & (z > 0.05) & (z < 0.48)])
        if len(ahead) >= MIN_POINTS:
            self.gaps.append(np.median(ahead) - FRONT_M)
            if ahead[MIN_POINTS - 1] < STOP_ZONE_M and self.in_zone_since_s is None:
                self.in_zone_since_s = Time.from_msg(cloud.header.stamp).nanoseconds / 1e9

    def on_command(self, command):
        self.commands.append((self.rover.now_s(), command.twist.linear.x, command.twist.angular.z))

    def end(self):
        for listener in self.listeners:
            self.rover.destroy_subscription(listener)


def stands(rover):
    return all(abs(rover.velocity[wheel]) < 0.02 for wheel in WHEELS)


def test_box_ahead_stops_the_rover_and_it_backs_away(rover, record_property):
    watch = Watch(rover)
    rover.drive(0.3, 0, 8)  # goes on asking for full speed all the time
    print(f"sees the box first {watch.gaps[0]:.3f} m ahead, {len(watch.gaps)} clouds")
    assert watch.gaps[0] > 0.5
    fastest = max(forward for _, forward, _ in watch.commands)
    stopped_at_s = next((at for at, forward, _ in watch.commands if at > watch.in_zone_since_s and forward == 0), None)
    assert stopped_at_s, "no zero command although the box is in the stop zone"
    took_s = stopped_at_s - watch.in_zone_since_s
    print(f"fastest command {fastest:.2f} m/s, zero command {took_s:.3f} s after the box is in the zone")
    print(f"stands {np.median(watch.gaps[-5:]):.3f} m before the box, nearest {min(watch.gaps):.3f} m")
    print("states", [(s.action_type, s.polygon_name) for s in watch.states])
    record_property("zero_command_after_s", round(took_s, 3))
    record_property("stands_before_the_box_m", round(float(np.median(watch.gaps[-5:])), 3))
    record_property("nearest_to_the_box_m", round(float(min(watch.gaps)), 3))
    assert fastest == pytest.approx(0.3)
    assert stands(rover)
    assert min(watch.gaps) >= 0.05
    assert took_s <= 0.2
    assert {s.polygon_name for s in watch.states if s.action_type == CollisionMonitorState.STOP} == {"stop_zone"}

    before = rover.odom.pose.pose.position.x
    rover.drive(-0.1, 0, 2.5)
    moved_m = rover.odom.pose.pose.position.x - before
    print(f"backed away {-moved_m:.3f} m by its wheels")
    assert moved_m < -0.15
    watch.end()
