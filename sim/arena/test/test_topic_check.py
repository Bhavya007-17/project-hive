"""The topic checker itself, against a pretend robot. It has to find a wrong name, type and rate."""

import json
import threading

import pytest
import rclpy
from geometry_msgs.msg import TransformStamped, TwistStamped
from hive_sim_arena.topic_check import check_topics, rate_hz
from rclpy.executors import ExternalShutdownException, SingleThreadedExecutor
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import Imu, JointState
from std_msgs.msg import Bool
from std_srvs.srv import Trigger
from tf2_msgs.msg import TFMessage

DOMAIN = 83
FRAMES = ["base_link", "wheel"]


def row(name, kind="topic", type_="sensor_msgs/msg/JointState", **more):
    return {"name": name, "kind": kind, "type": type_, "bus": "12 > 42", "direction": "robot to desktop", **more}


ROWS = [
    row("/mule_01/joint_states", rate_hz=50),
    row("/mule_01/imu/data", type_="sensor_msgs/msg/Imu", rate_hz=50),
    row("/mule_01/tf", type_="tf2_msgs/msg/TFMessage", rate_hz=50),
    row("/mule_01/hardware/e_stop", type_="std_msgs/msg/Bool", rate_hz=50),
    row("/mule_01/falls_silent", rate_hz=50),
    row("/mule_01/pressure", type_="sensor_msgs/msg/FluidPressure", rate_hz=1),
    row("/mule_01/scan", type_="sensor_msgs/msg/LaserScan", rate_hz=10),
    row("/mule_01/autonomous/cmd_vel", type_="geometry_msgs/msg/TwistStamped", rate_hz=20)
    | {"bus": "12", "direction": "desktop to robot"},
    row("/mule_01/reset", "service", "std_srvs/srv/Trigger") | {"bus": "12", "direction": "desktop to robot"},
    row("/mule_01/<node>/get_parameters", "service", "rcl_interfaces/srv/GetParameters") | {"bus": "12"},
    row("/mule_01/made_by_us") | {"bus": "42", "direction": "desktop only"},
    row("/rover_01/joint_states", rate_hz=50),
]


def pretend_robot(node):
    """Its clock ticks every 10 ms. imu/data comes at 25 Hz instead of 50, falls_silent stops
    after 1.5 s, scan has the wrong type, pressure is missing."""
    clock = node.create_publisher(Clock, "/clock", 10)
    joints = node.create_publisher(JointState, "joint_states", 10)
    imu = node.create_publisher(Imu, "imu/data", 10)
    tf = node.create_publisher(TFMessage, "tf", 10)
    stop = node.create_publisher(Bool, "hardware/e_stop", 10)
    node.create_publisher(JointState, "scan", 10)
    node.create_subscription(TwistStamped, "autonomous/cmd_vel", lambda _: None, 10)
    node.create_service(Trigger, "reset", lambda _, answer: answer)
    silent = node.create_publisher(JointState, "falls_silent", 10)
    ticks = sent = 0

    def tick():
        nonlocal ticks, sent
        ticks += 1
        now = Clock()
        now.clock.sec, now.clock.nanosec = divmod(ticks * 10_000_000, 1_000_000_000)
        clock.publish(now)
        if ticks % 2 == 0:
            message = JointState()
            message.header.stamp = now.clock
            joints.publish(message)
            if sent < 75 and silent.get_subscription_count():
                silent.publish(message)
                sent += 1
            stop.publish(Bool())
            for frame in ("base_link", "wheel"):  # two programs, one message each
                transform = TransformStamped(child_frame_id=frame)
                transform.header.stamp = now.clock
                tf.publish(TFMessage(transforms=[transform]))
        if ticks % 4 == 0:
            message = Imu()
            message.header.stamp = now.clock
            imu.publish(message)

    node.create_timer(0.01, tick)


@pytest.fixture
def robot():
    context = rclpy.Context()
    rclpy.init(context=context, domain_id=DOMAIN)
    node = rclpy.create_node("pretend_robot", namespace="mule_01", context=context)
    pretend_robot(node)
    executor = SingleThreadedExecutor(context=context)
    executor.add_node(node)

    def run():
        try:
            executor.spin()
        except ExternalShutdownException:
            pass

    thread = threading.Thread(target=run)
    thread.start()
    yield
    rclpy.shutdown(context=context)
    thread.join()


@pytest.fixture
def topics_file(tmp_path):
    file = tmp_path / "topics.json"
    file.write_text(json.dumps(ROWS))
    return file


def test_finds_what_is_wrong(robot, topics_file, capsys):
    skip = {"hardware/e_stop": "no wheel board"}
    results = check_topics(topics_file, "mule_01", DOMAIN, FRAMES, skip=skip, measure_s=3)
    found = {name.removeprefix("/mule_01/"): (state, text) for name, state, text in results}
    assert {name: state for name, (state, _) in found.items()} == {
        "joint_states": "ok",
        "imu/data": "wrong",
        "tf": "ok",
        "hardware/e_stop": "skipped",
        "falls_silent": "wrong",
        "pressure": "wrong",
        "scan": "wrong",
        "autonomous/cmd_vel": "ok",
        "reset": "ok",
        "<node>/get_parameters": "skipped",
        "made_by_us": "skipped",
    }
    assert "25.0 Hz" in found["imu/data"][1]
    assert "silent" in found["falls_silent"][1]
    assert found["pressure"][1] == "not there"
    assert "JointState instead of sensor_msgs/msg/LaserScan" in found["scan"][1]
    printed = capsys.readouterr().out
    assert "skipped /mule_01/hardware/e_stop: no wheel board" in printed


def test_measures_messages_without_a_time_stamp(robot, topics_file):
    results = {name: state for name, state, _ in check_topics(topics_file, "mule_01", DOMAIN, FRAMES, measure_s=3)}
    assert results["/mule_01/hardware/e_stop"] == "ok"


def test_misses_a_frame_that_nobody_sends(robot, topics_file):
    frames = [*FRAMES, "laser"]
    results = {name: rest for name, *rest in check_topics(topics_file, "mule_01", DOMAIN, frames, measure_s=1)}
    assert results["/mule_01/tf"] == ["wrong", "missing: laser"]


def test_refuses_names_that_are_not_in_the_list(topics_file):
    with pytest.raises(ValueError, match="presure"):
        check_topics(topics_file, "mule_01", DOMAIN, FRAMES, skip={"presure": "typing error"})
    with pytest.raises(ValueError, match="no row for truck_01"):
        check_topics(topics_file, "truck_01", DOMAIN, FRAMES)


def test_rate():
    assert rate_hz([0.0, 0.02, 0.04, 0.06]) == pytest.approx(50)
    assert rate_hz([1.0, 1.0]) == 0
    assert rate_hz([]) == 0
