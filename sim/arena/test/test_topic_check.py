"""The topic checker itself, against a pretend robot. It has to find a wrong name, type and rate."""

import gc
import json
import threading
import time
from types import SimpleNamespace

import pytest
import rclpy
from diagnostic_msgs.msg import DiagnosticArray, DiagnosticStatus
from geometry_msgs.msg import TransformStamped, TwistStamped
from hive_sim_arena import topic_check
from hive_sim_arena.topic_check import check_topics, rate_hz, rate_is_right
from rclpy.executors import SingleThreadedExecutor
from rclpy.qos import DurabilityPolicy, QoSProfile, qos_profile_sensor_data
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import Imu, JointState
from std_msgs.msg import Bool, String
from std_srvs.srv import Trigger
from tf2_msgs.msg import TFMessage

DOMAIN = 83
FRAMES = ["base_link", "wheel"]
LAST_ONE = "reliable, transient local, keep last 1"  # as in the list: a late listener still gets the last message
NEWEST = "best effort, keep last 1"


def row(name, kind="topic", type_="sensor_msgs/msg/JointState", **more):
    return {"name": name, "kind": kind, "type": type_, "bus": "12 > 42", "direction": "robot to desktop", **more}


ROWS = [
    row("/mule_01/joint_states", rate_hz=50, qos=NEWEST),
    row("/mule_01/imu/data", type_="sensor_msgs/msg/Imu", rate_hz=50),
    row("/mule_01/tf", type_="tf2_msgs/msg/TFMessage", rate_hz=50),
    row("/mule_01/hardware/e_stop", type_="std_msgs/msg/Bool", rate_hz=50),
    row("/mule_01/falls_silent", rate_hz=50),
    row("/mule_01/in_bursts", rate_hz=50),
    row("/mule_01/never_speaks", rate_hz=50),
    row("/mule_01/tf_static", type_="tf2_msgs/msg/TFMessage", qos=LAST_ONE),
    row("/mule_01/robot_description", type_="std_msgs/msg/String", qos=LAST_ONE),
    row("/mule_01/not_kept", type_="std_msgs/msg/String", qos=LAST_ONE),
    row("/mule_01/changes", type_="std_msgs/msg/String", qos="reliable, keep last 10"),
    row("/mule_01/never_changes", type_="std_msgs/msg/String", qos="reliable, keep last 10"),
    row("/mule_01/two_types", rate_hz=50),
    row("/mule_01/reliable_by_mistake", rate_hz=50, qos=NEWEST),
    row("/mule_01/one_of_two_reliable", rate_hz=100, qos=NEWEST),
    row("/mule_01/best_effort_by_mistake", type_="std_msgs/msg/String", qos="reliable, keep last 10"),
    row("/mule_01/kept_by_mistake", type_="std_msgs/msg/String", qos="reliable, keep last 10"),
    row("/mule_01/pressure", type_="sensor_msgs/msg/FluidPressure", rate_hz=1),
    row("/mule_01/scan", type_="sensor_msgs/msg/LaserScan", rate_hz=10),
    row("/mule_01/autonomous/cmd_vel", type_="geometry_msgs/msg/TwistStamped", rate_hz=20)
    | {"bus": "12", "direction": "desktop to robot"},
    row("/mule_01/reset", "service", "std_srvs/srv/Trigger") | {"bus": "12", "direction": "desktop to robot"},
    row("/mule_01/<node>/get_parameters", "service", "rcl_interfaces/srv/GetParameters") | {"bus": "12"},
    row("/mule_01/made_by_us") | {"bus": "42", "direction": "desktop only"},
    row("/rover_01/joint_states", rate_hz=50),
]


# Ticks from one health report to the next. The list says 5 a second. At half speed that is every 20 ticks by the
# computer's clock and every 40 by the simulation's.
HEALTH_EVERY = {
    ("health", "by the computer's clock"): 20,
    ("health", "by the simulation's clock"): 40,
    ("health_too_often", "driver"): 5,
    ("health_too_seldom", "driver"): 80,
}
HEALTH_TOPICS = sorted({name for name, _ in HEALTH_EVERY})


def pretend_robot(node, while_measuring, speed):
    """Its clock ticks every 10 ms, by 10 ms times speed. What is odd about its topics:

    imu/data comes at 25 Hz instead of 50. falls_silent stops after 3 s. scan has the wrong type. pressure is missing.
    in_bursts comes 25 messages at a time, as after a hiccup of the computer.
    never_speaks, robot_description and never_changes have a sender that says nothing.
    not_kept is sent all the time, but not kept for late listeners.
    The names with by_mistake and one_of_two_reliable have a sender with another delivery setting than the list.
    The names with health carry health reports, see HEALTH_EVERY.

    while_measuring: functions that are called 2.5 s after somebody listens. The check listens for 2 s before it measures."""
    clock = node.create_publisher(Clock, "/clock", 10)
    joints = node.create_publisher(JointState, "joint_states", qos_profile_sensor_data)
    mistakes = [node.create_publisher(JointState, "reliable_by_mistake", 10)]
    mistakes += [node.create_publisher(JointState, "one_of_two_reliable", how) for how in (qos_profile_sensor_data, 10)]
    node.create_publisher(String, "best_effort_by_mistake", qos_profile_sensor_data)
    imu = node.create_publisher(Imu, "imu/data", 10)
    tf = node.create_publisher(TFMessage, "tf", 10)
    stop = node.create_publisher(Bool, "hardware/e_stop", 10)
    node.create_publisher(JointState, "scan", 10)
    kept = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
    node.create_publisher(TFMessage, "tf_static", kept).publish(
        TFMessage(transforms=[TransformStamped(child_frame_id="laser")])
    )
    node.create_publisher(String, "robot_description", kept)
    node.create_publisher(String, "kept_by_mistake", kept)
    node.create_publisher(JointState, "never_speaks", 10)
    node.create_publisher(String, "never_changes", 10)
    not_kept, changes = (node.create_publisher(String, name, 10) for name in ("not_kept", "changes"))
    two_types = node.create_publisher(JointState, "two_types", 10)
    node.create_subscription(TwistStamped, "autonomous/cmd_vel", lambda _: None, 10)
    node.create_service(Trigger, "reset", lambda _, answer: answer)
    silent = node.create_publisher(JointState, "falls_silent", 10)
    bursts, waiting = node.create_publisher(JointState, "in_bursts", 100), []
    health = {name: node.create_publisher(DiagnosticArray, name, 10) for name in HEALTH_TOPICS}
    ticks = sent = 0

    def tick():
        nonlocal ticks, sent
        ticks += 1
        now = Clock()
        now.clock.sec, now.clock.nanosec = divmod(int(ticks * 10_000_000 * speed), 1_000_000_000)
        clock.publish(now)
        if ticks % 2 == 0:
            message = JointState()
            message.header.stamp = now.clock
            joints.publish(message)
            for sender in mistakes:
                sender.publish(message)
            two_types.publish(message)
            waiting.append(message)
            if len(waiting) == 25:
                for late in waiting:
                    bursts.publish(late)
                waiting.clear()
            not_kept.publish(String())
            if sent < 150 and silent.get_subscription_count():
                silent.publish(message)
                sent += 1
                if sent == 125:
                    for change in while_measuring:
                        change()
            stop.publish(Bool())
            for frame in ("base_link", "wheel"):  # two programs, one message each
                transform = TransformStamped(child_frame_id=frame)
                transform.header.stamp = now.clock
                tf.publish(TFMessage(transforms=[transform]))
        if ticks % 4 == 0:
            message = Imu()
            message.header.stamp = now.clock
            imu.publish(message)
        if ticks % 100 == 0:
            changes.publish(String())
        for (name, driver), every in HEALTH_EVERY.items():
            if ticks % every == 0:
                report = DiagnosticArray(status=[DiagnosticStatus(name=driver)])
                report.header.stamp = now.clock
                health[name].publish(report)

    node.create_timer(0.01, tick)


@pytest.fixture
def robot(request):
    """Its parameter: how fast the simulation runs, as a share of real time. Without one it is 1."""
    context = rclpy.Context()
    rclpy.init(context=context, domain_id=DOMAIN)
    node = rclpy.create_node("pretend_robot", namespace="mule_01", context=context)
    other = rclpy.Context()  # one program cannot send two types on one topic
    rclpy.init(context=other, domain_id=DOMAIN)
    other_node = rclpy.create_node("other_program", namespace="mule_01", context=other)
    while_measuring = [lambda: other_node.create_publisher(Imu, "two_types", 10)]
    pretend_robot(node, while_measuring, getattr(request, "param", 1))
    executor = SingleThreadedExecutor(context=context)
    executor.add_node(node)

    ending = threading.Event()

    def run():
        while not ending.is_set():
            executor.spin_once(timeout_sec=0.1)

    thread = threading.Thread(target=run)
    thread.start()
    yield SimpleNamespace(other_node=other_node, while_measuring=while_measuring)
    ending.set()
    thread.join()  # first, because executor.shutdown() does not wait for another thread
    executor.shutdown()
    for one in (node, other_node):  # else their clocks are still counted in the next test
        one.destroy_node()
    for one in (context, other):
        rclpy.shutdown(context=one)


@pytest.fixture
def topics_file(tmp_path):
    file = tmp_path / "topics.json"
    file.write_text(json.dumps(ROWS))
    return file


@pytest.fixture
def quick_file(tmp_path):
    """Without the topic that never comes, because the check looks for it as long as it may."""
    file = tmp_path / "quick.json"
    file.write_text(json.dumps([row for row in ROWS if row["name"] != "/mule_01/pressure"]))
    return file


def test_finds_what_is_wrong(robot, topics_file, capsys, monkeypatch):
    monkeypatch.setattr(topic_check, "LOOKING_S", 5)  # pressure never comes, and the whole time is spent on it
    skip = {"hardware/e_stop": "no wheel board"}
    results = check_topics(topics_file, "mule_01", DOMAIN, FRAMES, skip=skip, measure_s=3)
    found = {name.removeprefix("/mule_01/"): (state, text) for name, state, text in results}
    assert {name: state for name, (state, _) in found.items()} == {
        "joint_states": "ok",
        "imu/data": "wrong",
        "tf": "ok",
        "hardware/e_stop": "skipped",
        "falls_silent": "wrong",
        "in_bursts": "ok",
        "never_speaks": "wrong",
        "tf_static": "ok",
        "robot_description": "wrong",
        "not_kept": "wrong",
        "changes": "ok",
        "never_changes": "silent",
        "two_types": "wrong",
        "reliable_by_mistake": "delivery",
        "one_of_two_reliable": "delivery",
        "best_effort_by_mistake": "delivery",
        "kept_by_mistake": "delivery",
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
    assert "Imu, sensor_msgs/msg/JointState instead of sensor_msgs/msg/JointState" in found["two_types"][1]
    assert {name: text.partition("; ")[0] for name, (state, text) in found.items() if state == "delivery"} == {
        "reliable_by_mistake": "pretend_robot sends reliable, the list says best effort",
        "one_of_two_reliable": "pretend_robot sends reliable, the list says best effort",
        "best_effort_by_mistake": "pretend_robot sends best effort, the list says reliable",
        "kept_by_mistake": "pretend_robot sends reliable, transient local, the list says reliable",
    }
    assert "50.0 Hz" in found["reliable_by_mistake"][1]
    assert found["never_speaks"][1] == "no message came"
    assert "no message was kept for a late listener" in found["robot_description"][1]
    assert "no message was kept for a late listener" in found["not_kept"][1]
    assert "nothing came, so only its name and type are checked" in found["never_changes"][1]
    printed = capsys.readouterr().out
    assert "skipped  /mule_01/hardware/e_stop: no wheel board" in printed


def test_measures_messages_without_a_time_stamp(robot, quick_file):
    results = {name: state for name, state, _ in check_topics(quick_file, "mule_01", DOMAIN, FRAMES, measure_s=3)}
    assert results["/mule_01/hardware/e_stop"] == "ok"


@pytest.mark.parametrize("robot", [0.5], indirect=True)
def test_health_may_keep_its_rate_by_the_computers_clock(robot, tmp_path):
    """twist_mux does so, and a slow computer simulates slower than real time. All other topics have no such choice."""
    file = tmp_path / "health.json"
    kind = "diagnostic_msgs/msg/DiagnosticArray"
    health = [row(f"/mule_01/{name}", type_=kind, rate_hz=5) for name in HEALTH_TOPICS]
    file.write_text(json.dumps([*health, row("/mule_01/joint_states", rate_hz=50)]))
    results = {name: state for name, state, _ in check_topics(file, "mule_01", DOMAIN, FRAMES, measure_s=3)}
    assert results == {
        "/mule_01/health": "ok",
        "/mule_01/health_too_often": "wrong",
        "/mule_01/health_too_seldom": "wrong",
        "/mule_01/joint_states": "wrong",  # 50 a second by the computer's clock, 100 by the simulation's
    }


def test_misses_a_frame_that_nobody_sends(robot, quick_file):
    frames = [*FRAMES, "laser"]
    results = {name: rest for name, *rest in check_topics(quick_file, "mule_01", DOMAIN, frames, measure_s=1)}
    assert results["/mule_01/tf"] == ["wrong", "missing: laser"]


def test_leaves_no_node_behind(robot, quick_file):
    """A node that waits for Python's garbage collector goes at any later moment, maybe after the simulation."""

    def is_there():
        return "topic_check" in robot.other_node.get_node_names()

    gc.disable()
    try:
        seen = []
        robot.while_measuring.append(lambda: seen.append(is_there()))
        check_topics(quick_file, "mule_01", DOMAIN, FRAMES, measure_s=2)
        assert seen == [True]
        end = time.monotonic() + 5
        while is_there() and time.monotonic() < end:
            time.sleep(0.1)
        assert not is_there()
    finally:
        gc.enable()


def test_refuses_names_that_are_not_in_the_list(topics_file):
    with pytest.raises(ValueError, match="presure"):
        check_topics(topics_file, "mule_01", DOMAIN, FRAMES, skip={"presure": "typing error"})
    with pytest.raises(ValueError, match="no row for truck_01"):
        check_topics(topics_file, "truck_01", DOMAIN, FRAMES)


def second_clock(robot):
    robot.other_node.create_publisher(Clock, "/clock", 10)


# With two clocks the time jumps. Then a healthy robot looks wrong, or the measurement never ends (1000 s here).
TWO_CLOCKS = f"2 programs send /clock in ROS domain {DOMAIN}: /mule_01/other_program, /mule_01/pretend_robot"


def test_two_clocks_are_an_error_before_the_measurement(robot, quick_file):
    second_clock(robot)
    begin = time.monotonic()
    with pytest.raises(RuntimeError, match=TWO_CLOCKS):
        check_topics(quick_file, "mule_01", DOMAIN, FRAMES, measure_s=1000, limit_s=30)
    assert time.monotonic() - begin < 15


@pytest.mark.parametrize("measure_s", [3, 1000])
def test_a_second_clock_during_the_measurement_is_an_error(robot, quick_file, measure_s):
    robot.while_measuring.append(lambda: second_clock(robot))
    with pytest.raises(RuntimeError, match=TWO_CLOCKS):
        check_topics(quick_file, "mule_01", DOMAIN, FRAMES, measure_s=measure_s, limit_s=6)


def test_no_clock_is_an_error(quick_file):
    with pytest.raises(RuntimeError, match=f"no program sends /clock in ROS domain {DOMAIN}"):
        check_topics(quick_file, "mule_01", DOMAIN, FRAMES, measure_s=1, limit_s=3)


def test_a_rate_may_be_a_tenth_off():
    # site/notes/software/onboard.md: "Stream rate may differ from its card by 10 %"
    assert [rate_is_right(measured, 50) for measured in (44.9, 45.1, 50, 54.9, 55.1)] == [
        False,
        True,
        True,
        True,
        False,
    ]


def test_rate():
    assert rate_hz([0.0, 0.02, 0.04, 0.06]) == pytest.approx(50)
    assert rate_hz([1.0, 1.0]) == 0
    assert rate_hz([]) == 0
