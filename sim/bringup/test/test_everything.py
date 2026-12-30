"""everything.launch.py in Gazebo without a window: the three robots stand, each in its own ROS domain. Needs PX4."""

import math
import os
import time
from typing import NamedTuple

import pytest
import rclpy
from hive_sim_arena.rooms import DRONE_START, MULE_START, ROVER_START
from hive_sim_arena.simulation import Simulation
from hive_sim_arena.true_places import TruePlaces
from hive_sim_drone.drone import HEIGHT_ON_GROUND_M
from rclpy.executors import SingleThreadedExecutor
from rclpy.qos import qos_profile_sensor_data
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import CameraInfo, JointState
from tf2_msgs.msg import TFMessage

pytestmark = pytest.mark.skipif("PX4_DIR" not in os.environ, reason="PX4_DIR is not set, so nothing was started")

DOMAINS = {"rover_01": 86, "mule_01": 87, "drone_01": 85}
STARTS = {"rover_01": (*ROVER_START, 0), "mule_01": (*MULE_START, 0), "drone_01": (*DRONE_START, HEIGHT_ON_GROUND_M)}
SIGNS_OF_LIFE = {
    "rover_01": (JointState, "joint_states"),
    "mule_01": (JointState, "joint_states"),
    "drone_01": (CameraInfo, "down/camera_info"),
}
# Gazebo's server runs the controllers of the mule, too, and it is in the rover's domain
MULE_CONTROLLERS = ("controller_manager/", "diff_drive_controller/", "joint_state_broadcaster/")
MULE_CONTROLLER_TOPICS = {"joint_states", "dynamic_joint_states", "robot_description"}
START_LIMIT_S = 180
WATCH_S = 5  # simulation time


class Heard(NamedTuple):
    clock: list
    robot: list
    clocks: list  # programs that send /clock
    topics: list
    nodes: list
    bare_tf: list  # frames on /tf without a robot's name, and who could send there


def seconds(stamp):
    return stamp.sec + stamp.nanosec * 1e-9


class Listener:
    """One ROS domain, as a robot's program there sees it."""

    def __init__(self, robot):
        self.robot = robot
        self.context = rclpy.Context()
        rclpy.init(context=self.context, domain_id=DOMAINS[robot])
        self.node = rclpy.create_node("listener", context=self.context, enable_rosout=False)
        self.executor = SingleThreadedExecutor(context=self.context)
        self.executor.add_node(self.node)
        self.clock, self.alive, self.bare_tf = [], [], []
        kind, topic = SIGNS_OF_LIFE[robot]
        self.node.create_subscription(Clock, "/clock", lambda m: self.clock.append(seconds(m.clock)), 100)
        self.node.create_subscription(
            kind, f"/{robot}/{topic}", lambda m: self.alive.append(seconds(m.header.stamp)), qos_profile_sensor_data
        )

        self.node.create_subscription(
            TFMessage, "/tf", lambda m: self.bare_tf.extend(t.child_frame_id for t in m.transforms), 100
        )

    def close(self):
        self.executor.shutdown()
        self.node.destroy_node()
        rclpy.shutdown(context=self.context)

    def senders(self, topic):
        return [f"{p.node_namespace}/{p.node_name}" for p in self.node.get_publishers_info_by_topic(topic)]

    def heard(self):
        return Heard(
            self.clock,
            self.alive,
            self.senders("/clock"),
            sorted(name for name, _ in self.node.get_topic_names_and_types()),
            sorted(name for name in self.node.get_node_names() if name != "listener"),
            self.bare_tf,
        )


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    """(what was heard per robot, true places while everything stood)"""
    places = []
    with Simulation(DOMAINS["rover_01"], tmp_path_factory.mktemp("everything")) as sim:
        domains = [f"{robot.removesuffix('_01')}_domain:={domain}" for robot, domain in DOMAINS.items()]
        sim.start("ros2", "launch", "hive_sim_bringup", "everything.launch.py", "seed:=7", "gui:=false", *domains)
        listeners = [Listener(robot) for robot in DOMAINS]

        def listen(until, limit_s):
            end = time.monotonic() + limit_s
            while not until():
                if time.monotonic() > end:
                    silent = [one.robot for one in listeners if not one.alive]
                    pytest.fail(f"not there after {limit_s} s, silent: {silent}\n{sim.logs()}")
                for one in listeners:
                    one.executor.spin_once(timeout_sec=0.002)

        try:
            with TruePlaces(env=sim.env, on_places=lambda *place: places.append(place)):
                began = time.monotonic()
                listen(lambda: all(one.alive for one in listeners), START_LIMIT_S)
                print(f"\nall three robots speak after {time.monotonic() - began:.0f} s")
                settled = listeners[0].clock[-1] + 10  # MoveIt and the grip helper need a moment longer
                listen(lambda: listeners[0].clock[-1] > settled, START_LIMIT_S)
                for one in listeners:
                    one.clock.clear()
                    one.alive.clear()
                places.clear()
                began = time.monotonic()
                listen(lambda: places and places[-1][0] - places[0][0] > WATCH_S, START_LIMIT_S)
                print(f"real-time factor {WATCH_S / (time.monotonic() - began):.2f}")
            heard = {one.robot: one.heard() for one in listeners}
            print("could send on a bare /tf:", {one.robot: one.senders("/tf") for one in listeners})
        finally:
            for one in listeners:
                one.close()
    return heard, places


@pytest.mark.parametrize("robot", DOMAINS)
def test_robot_stands_at_its_start(run, robot):
    _, places = run
    track = [now[robot] for _, now in places]
    first, last = track[0], track[-1]
    moved = max(math.dist(first[:3], place[:3]) for place in track)
    print(f"{robot}: {', '.join(f'{value:.4f}' for value in last)}, moved {moved * 1000:.2f} mm")
    x, y, yaw, z = STARTS[robot]
    assert last[:3] == pytest.approx((x, y, z), abs=0.02)
    assert abs(math.remainder(last.yaw_rad - yaw, math.tau)) < 0.02
    assert last.tilt_rad < 0.01
    assert moved < 0.002


@pytest.mark.parametrize("robot", DOMAINS)
def test_every_domain_has_one_clock(run, robot):
    heard = run[0][robot]
    assert len(heard.clocks) == 1, heard.clocks
    assert len(heard.clock) > 100 and heard.clock == sorted(heard.clock)
    assert heard.robot


@pytest.mark.parametrize("robot", DOMAINS)
def test_every_robot_has_its_topics_in_its_own_domain(run, robot):
    heard = run[0][robot]
    foreign = {name for name in heard.topics for other in DOMAINS if other != robot and name.startswith(f"/{other}/")}
    if robot == "rover_01":
        controllers = {
            name for name in foreign if name.startswith(tuple(f"/mule_01/{part}" for part in MULE_CONTROLLERS))
        }
        foreign -= controllers | {f"/mule_01/{name}" for name in MULE_CONTROLLER_TOPICS}
    assert not foreign
    assert not heard.bare_tf, "frames without the name of a robot"


def test_the_grip_helper_runs_beside_the_rover(run):
    assert "grip_helper" in run[0]["rover_01"].nodes
