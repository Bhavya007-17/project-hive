"""The way of a command through twist_mux and collision_monitor, with a pretend clock and pretend clouds.

Only these programs run, started as the rover's launch file does it for the simulation. No Gazebo, no wheels: the test reads
what comes out of the collision monitor. Made like the mule's test of the same name."""

import os
import signal
import subprocess
import sys
import time

import numpy as np
import pytest
import rclpy
import yaml
from geometry_msgs.msg import TransformStamped, TwistStamped
from launch import LaunchDescription, LaunchService
from rclpy.executors import SingleThreadedExecutor
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import PointCloud2
from sensor_msgs_py.point_cloud2 import create_cloud_xyz32
from std_msgs.msg import Header
from test_launch import LAUNCH, programs
from tf2_msgs.msg import TFMessage

DOMAIN = 94
PROGRAMS = "twist_mux", "cloud_filter", "collision_monitor", "collision_monitor_starter"
STEP_S = 0.01
SPEED_MPS = 0.3
FAR_M, NEAR_M, BEHIND_M = 3.0, 0.30, -0.225  # places of a 127 mm box. The stop zones end at 0.317 and -0.246
OWN_ARM = [(0.10, y, z) for y in (-0.02, 0.0, 0.02) for z in (0.30, 0.35, 0.40)]


class Pretend:
    """Clock, position, LiDAR and sender of commands. Time goes on only while run() runs."""

    def __init__(self, node, executor):
        self.executor, self.now_s, self.steps, self.to_wheels = executor, 100.0, 0, []
        self.clock = node.create_publisher(Clock, "/clock", 10)
        self.tf = node.create_publisher(TFMessage, "tf", 10)
        self.cloud = node.create_publisher(PointCloud2, "unilidar/cloud", 10)
        self.command = node.create_publisher(TwistStamped, "autonomous/cmd_vel", 10)
        node.create_subscription(TwistStamped, "cmd_vel_checked", self.hear, 10)

    def hear(self, message):
        self.to_wheels.append((self.now_s, message.twist.linear.x))

    def run(self, seconds, speed_mps=None, box_m=None):
        """None: no commands, or no clouds. Returns what went to the wheels, as (seconds since the start, speed)."""
        start_s, self.to_wheels = self.now_s, []
        for _ in range(round(seconds / STEP_S)):
            self.now_s += STEP_S
            self.steps += 1
            stamp = rclpy.time.Time(seconds=self.now_s).to_msg()
            self.clock.publish(Clock(clock=stamp))
            if self.steps % 2 == 0:
                place = TransformStamped(child_frame_id="rover_01/base_link")
                place.header.stamp, place.header.frame_id = stamp, "rover_01/odom"
                self.tf.publish(TFMessage(transforms=[place]))
            if self.steps % 5 == 0 and speed_mps is not None:
                command = TwistStamped()
                command.header.stamp, command.twist.linear.x = stamp, speed_mps
                self.command.publish(command)
            if self.steps % 8 == 0 and box_m is not None:
                box = [(box_m, y, z) for y in np.linspace(-0.06, 0.06, 5) for z in (0.06, 0.09, 0.12)]
                header = Header(stamp=stamp, frame_id="rover_01/base_link")
                self.cloud.publish(create_cloud_xyz32(header, box + OWN_ARM))
            until = time.monotonic() + STEP_S
            while (left := until - time.monotonic()) > 0:
                self.executor.spin_once(timeout_sec=left)
        return [(at_s - start_s, speed) for at_s, speed in self.to_wheels]


@pytest.fixture(scope="module")
def pretend(tmp_path_factory):
    folder = tmp_path_factory.mktemp("command_way")
    with open(folder / "programs.txt", "w") as log:
        running = subprocess.Popen(
            [sys.executable, __file__],
            env=os.environ | {"ROS_HOME": str(folder)},
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    context = rclpy.Context()
    rclpy.init(context=context, domain_id=DOMAIN)
    node = rclpy.create_node("pretend_rover", namespace="rover_01", context=context)
    executor = SingleThreadedExecutor(context=context)
    executor.add_node(node)
    try:
        pretend, end = Pretend(node, executor), time.monotonic() + 40
        while not pretend.run(0.5, SPEED_MPS, FAR_M):
            assert running.poll() is None and time.monotonic() < end, (folder / "programs.txt").read_text()[-3000:]
        yield pretend
    finally:
        # the node goes first: after the programs, rclpy would clean it up at any later line and may hang there
        executor.shutdown()
        node.destroy_node()
        rclpy.shutdown(context=context)
        if running.poll() is None:
            os.killpg(running.pid, signal.SIGINT)
        try:
            running.wait(15)
        except subprocess.TimeoutExpired:
            os.killpg(running.pid, signal.SIGKILL)
            running.wait()


def drives(pretend, speed_mps):
    """Commands go through at full speed, although the LiDAR sees the rover's own arm."""
    pretend.run(1.0, speed_mps, FAR_M)
    speeds = [speed for _, speed in pretend.run(1.0, speed_mps, FAR_M)]
    assert len(speeds) >= 15
    assert speeds == pytest.approx([speed_mps] * len(speeds))


def last_moving_s(sent):
    return max((at_s for at_s, speed in sent if speed != 0), default=0.0)


@pytest.mark.parametrize("speed_mps, box_m", [(SPEED_MPS, NEAR_M), (-0.1, BEHIND_M)])
def test_a_box_in_the_way_stops_the_rover(pretend, record_property, speed_mps, box_m):
    drives(pretend, speed_mps)
    sent = pretend.run(2.0, speed_mps, box_m)
    print(f"box at {box_m} m: last moving command after {last_moving_s(sent):.2f} s")
    record_property("last_moving_command_after_s", round(last_moving_s(sent), 3))
    assert last_moving_s(sent) <= 0.2
    assert sent[-1][1] == 0


def test_it_can_back_away_from_a_box(pretend):
    drives(pretend, -0.1)
    assert pretend.run(1.0, -0.1, NEAR_M)[-1][1] == pytest.approx(-0.1)


def test_a_silent_lidar_stops_the_rover(pretend, record_property):
    drives(pretend, SPEED_MPS)
    sent = pretend.run(2.0, SPEED_MPS, None)
    print(f"LiDAR silent: last moving command after {last_moving_s(sent):.2f} s")
    record_property("last_moving_command_after_s", round(last_moving_s(sent), 3))
    assert last_moving_s(sent) <= 0.6  # source_timeout 0.5
    assert sent[-1][1] == 0


def test_nothing_moves_the_rover_after_the_last_command(pretend, record_property):
    """The wheel controller brakes when it has heard nothing for its own timeout. The task allows 0.6 s in all."""
    drives(pretend, SPEED_MPS)
    sent = pretend.run(2.0, None, FAR_M)
    print(f"commands end: last moving command after {last_moving_s(sent):.2f} s")
    record_property("last_moving_command_after_s", round(last_moving_s(sent), 3))
    settings = yaml.safe_load((LAUNCH.parent / "config" / "controllers.yaml").read_text())
    timeout_s = settings["/rover_01/diff_drive_controller"]["ros__parameters"]["cmd_vel_timeout"]
    assert last_moving_s(sent) + timeout_s <= 0.6


if __name__ == "__main__":
    _, found = programs(sim="true", domain=str(DOMAIN))
    service = LaunchService(noninteractive=True)
    service.include_launch_description(LaunchDescription([p for p in found if p._Node__node_name in PROGRAMS]))
    sys.exit(service.run())
