"""The way of a command through twist_mux and collision_monitor, with a pretend clock and pretend scans.

Only these programs run, started as the mule's launch file does it for the simulation. No Gazebo, no wheels: the test reads
what comes out of the collision monitor. That the wheels then stop is not tested here."""

import math
import os
import signal
import subprocess
import sys
import time

import pytest
import rclpy
import yaml
from geometry_msgs.msg import TransformStamped, TwistStamped
from launch import LaunchDescription, LaunchService
from nav2_msgs.msg import CollisionMonitorState
from rclpy.executors import SingleThreadedExecutor
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import LaserScan
from test_bringup import PACKAGE, nodes
from tf2_msgs.msg import TFMessage

DOMAIN = 82
PROGRAMS = "twist_mux", "collision_monitor", "collision_monitor_starter"
STEP_S = 0.01
FREE_M, NEAR_M = 5.0, 0.30  # the wall ahead, measured from the middle of the mule. Its stop zone ends at 0.325
SPEED_MPS = 0.2


class Pretend:
    """Clock, position, LiDAR and sender of commands. Time goes on only while run() runs."""

    def __init__(self, node, executor):
        self.executor, self.now_s, self.steps, self.to_wheels = executor, 100.0, 0, []
        self.clock = node.create_publisher(Clock, "/clock", 10)
        self.tf = node.create_publisher(TFMessage, "tf", 10)
        self.scan = node.create_publisher(LaserScan, "scan", 10)
        self.command = node.create_publisher(TwistStamped, "autonomous/cmd_vel", 10)
        node.create_subscription(TwistStamped, "cmd_vel_checked", self.hear, 10)
        self.said = []  # what the collision monitor says about itself
        node.create_subscription(CollisionMonitorState, "collision_monitor_state", self.said.append, 10)

    def hear(self, message):
        self.to_wheels.append((self.now_s, message.twist.linear.x))

    def run(self, seconds, speed_mps=None, wall_m=None):
        """None: no commands, or no scans. Returns what went to the wheels, as (seconds since the start, speed)."""
        start_s, self.to_wheels = self.now_s, []
        for _ in range(round(seconds / STEP_S)):
            self.now_s += STEP_S
            self.steps += 1
            stamp = rclpy.time.Time(seconds=self.now_s).to_msg()
            self.clock.publish(Clock(clock=stamp))
            if self.steps % 2 == 0:
                place = TransformStamped(child_frame_id="mule_01/base_link")
                place.header.stamp, place.header.frame_id = stamp, "mule_01/odom"
                self.tf.publish(TFMessage(transforms=[place]))
            if self.steps % 5 == 0 and speed_mps is not None:
                command = TwistStamped()
                command.header.stamp, command.twist.linear.x = stamp, speed_mps
                self.command.publish(command)
            if self.steps % 10 == 0 and wall_m is not None:
                self.scan.publish(self.wall_ahead(stamp, wall_m))
            until = time.monotonic() + STEP_S
            while (left := until - time.monotonic()) > 0:
                self.executor.spin_once(timeout_sec=left)
        return [(at_s - start_s, speed) for at_s, speed in self.to_wheels]

    @staticmethod
    def wall_ahead(stamp, wall_m):
        scan = LaserScan(angle_min=-math.pi, angle_max=math.pi, range_min=0.05, range_max=12.0)
        scan.header.stamp, scan.header.frame_id = stamp, "mule_01/base_link"
        scan.angle_increment = math.radians(1)
        angles = [math.radians(degrees) for degrees in range(-180, 181)]
        scan.ranges = [wall_m / math.cos(a) if abs(a) < math.radians(30) else FREE_M for a in angles]
        return scan


@pytest.fixture(scope="module")
def pretend(tmp_path_factory):
    folder = tmp_path_factory.mktemp("command_way")
    with open(folder / "programs.txt", "w") as log:
        programs = subprocess.Popen(
            [sys.executable, __file__],
            env=os.environ | {"ROS_HOME": str(folder)},
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    context = rclpy.Context()
    rclpy.init(context=context, domain_id=DOMAIN)
    node = rclpy.create_node("pretend_mule", namespace="mule_01", context=context)
    executor = SingleThreadedExecutor(context=context)
    executor.add_node(node)
    try:
        pretend, end = Pretend(node, executor), time.monotonic() + 40
        while not pretend.run(0.5, SPEED_MPS, FREE_M):
            assert programs.poll() is None and time.monotonic() < end, (folder / "programs.txt").read_text()[-3000:]
        yield pretend
    finally:
        executor.shutdown()
        node.destroy_node()
        rclpy.shutdown(context=context)
        if programs.poll() is None:
            os.killpg(programs.pid, signal.SIGINT)
        try:
            programs.wait(15)
        except subprocess.TimeoutExpired:
            os.killpg(programs.pid, signal.SIGKILL)
            programs.wait()


@pytest.fixture(autouse=True)
def driving(pretend):
    """Every test starts while commands go through at full speed."""
    pretend.run(1.0, SPEED_MPS, FREE_M)
    speeds = [speed for _, speed in pretend.run(1.0, SPEED_MPS, FREE_M)]
    assert len(speeds) >= 15
    assert speeds == pytest.approx([SPEED_MPS] * len(speeds))


def last_moving_s(sent):
    return max((at_s for at_s, speed in sent if speed != 0), default=0.0)


def test_a_near_wall_stops_the_mule(pretend, record_property):
    sent = pretend.run(2.0, SPEED_MPS, NEAR_M)
    print("wall near: last moving command after", last_moving_s(sent))
    record_property("last_moving_command_after_s", round(last_moving_s(sent), 3))
    assert last_moving_s(sent) <= 0.2  # the LiDAR sends 10 times a second
    assert sent[-1][1] == 0


def test_the_collision_monitor_says_when_it_stops_and_lets_go(pretend):
    """The topic check cannot see this topic at work, because it speaks only on a change."""
    pretend.said.clear()
    pretend.run(1.0, SPEED_MPS, FREE_M)
    assert pretend.said == []
    pretend.run(1.0, SPEED_MPS, NEAR_M)
    pretend.run(1.0, SPEED_MPS, FREE_M)
    said = [(message.action_type, message.polygon_name) for message in pretend.said]
    print("collision monitor says:", said)
    assert (CollisionMonitorState.STOP, "stop_zone") in said
    assert said[-1][0] == CollisionMonitorState.DO_NOTHING


def test_a_silent_scan_stops_the_mule(pretend, record_property):
    sent = pretend.run(2.0, SPEED_MPS, None)
    print("scan silent: last moving command after", last_moving_s(sent))
    record_property("last_moving_command_after_s", round(last_moving_s(sent), 3))
    assert last_moving_s(sent) <= 0.4  # source_timeout 0.3
    assert sent[-1][1] == 0


def test_nothing_moves_the_mule_after_the_last_command(pretend, record_property):
    """The wheel controller brakes when it has heard nothing for its own timeout. Task s9 allows 0.6 s in all."""
    sent = pretend.run(2.0, None, FREE_M)
    print("commands end: last moving command after", last_moving_s(sent))
    record_property("last_moving_command_after_s", round(last_moving_s(sent), 3))
    settings = yaml.safe_load((PACKAGE / "config" / "controllers.yaml").read_text())
    timeout_s = settings["/mule_01/diff_drive_controller"]["ros__parameters"]["cmd_vel_timeout"]
    assert last_moving_s(sent) + timeout_s <= 0.6


if __name__ == "__main__":
    _, found = nodes(sim="true", domain=str(DOMAIN))
    service = LaunchService(noninteractive=True)
    service.include_launch_description(LaunchDescription([found[name] for name in PROGRAMS]))
    sys.exit(service.run())
