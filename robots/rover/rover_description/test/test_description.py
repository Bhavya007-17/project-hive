"""The model against the numbers in sim/TASK.md and docs/notes/rover.md."""

import math
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest
from urdf_parser_py.urdf import URDF

MODEL = Path(__file__).parents[1] / "urdf" / "rover.urdf.xacro"


def expand(sim):
    done = subprocess.run(["xacro", str(MODEL), f"sim:={sim}", "controllers_file:=/none.yaml"], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    return done.stdout


@pytest.fixture(scope="module")
def robot():
    return URDF.from_xml_string(expand("false").encode())


def turn(axis, angle):
    x, y, z = axis
    cross = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + math.sin(angle) * cross + (1 - math.cos(angle)) * cross @ cross


def place(robot, link, joints):
    """Position and rotation of a link in base_link."""
    chain = []
    while link != robot.get_root():
        joint = next(j for j in robot.joints if j.child == link)
        chain.insert(0, joint)
        link = joint.parent
    at, facing = np.zeros(3), np.eye(3)
    for joint in chain:
        roll, pitch, yaw = joint.origin.rpy if joint.origin and joint.origin.rpy else (0, 0, 0)
        at = at + facing @ np.array(joint.origin.xyz if joint.origin and joint.origin.xyz else (0, 0, 0))
        facing = facing @ turn((0, 0, 1), yaw) @ turn((0, 1, 0), pitch) @ turn((1, 0, 0), roll)
        value = joints.get(joint.name, 0.0)
        if joint.mimic:
            value = joints.get(joint.mimic.joint, 0.0) * joint.mimic.multiplier
        if joint.type in ("revolute", "continuous"):
            facing = facing @ turn(joint.axis, value)
        elif joint.type == "prismatic":
            at = at + facing @ (np.array(joint.axis) * value)
    return at, facing


def arm_angles(reach_m, flange_z_m):
    """joint_2 and joint_3 for a wrist flange at this distance from the joint_1 axis, worked out apart from the package."""
    ahead, up = reach_m - 0.020, flange_z_m - 0.240
    far = math.hypot(ahead, up)
    at_shoulder = math.acos((0.175**2 + far**2 - 0.250**2) / (2 * 0.175 * far))
    lift = math.atan2(up, ahead) + at_shoulder
    down = math.asin((0.240 + 0.175 * math.sin(lift) - flange_z_m) / 0.250)
    return {"joint_2": math.pi / 2 - lift, "joint_3": down}


@pytest.mark.parametrize("sim", ["true", "false"])
def test_is_a_valid_urdf(sim, tmp_path):
    file = tmp_path / "rover.urdf"
    file.write_text(expand(sim))
    done = subprocess.run(["check_urdf", str(file)], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr


def test_the_switch_changes_only_plugins_and_simulated_parts():
    real, simulated = expand("false"), expand("true")
    assert "gz" not in real and "<gazebo" not in real
    for plugin in ("RosbotSystem", "ARHardwareInterface", "FeetechHardwareInterface"):
        assert plugin in real and plugin not in simulated
    first, second = (URDF.from_xml_string(text.encode()) for text in (real, simulated))
    assert [j.name for j in first.joints] == [j.name for j in second.joints]
    assert [link.name for link in first.links] == [link.name for link in second.links]
    some_pose = {"joint_1": 0.4, "joint_2": 0.5, "joint_3": 0.2, "joint_4": -0.3, "gripper_joint": 0.127, "fl_wheel_joint": 1.0}
    for one, other in zip(first.links, second.links):
        for here, there in zip(place(first, one.name, some_pose), place(second, other.name, some_pose)):
            assert here == pytest.approx(there, abs=1e-9), one.name
        assert (one.inertial is None) == (other.inertial is None), one.name
        if one.inertial:
            assert one.inertial.mass == other.inertial.mass, one.name
            assert vars(one.inertial.inertia) == vars(other.inertial.inertia), one.name
    for one, other in zip(first.joints, second.joints):
        assert (one.type, one.axis) == (other.type, other.axis), one.name
        assert (one.limit is None) == (other.limit is None) and (not one.limit or vars(one.limit) == vars(other.limit)), one.name


def test_only_the_real_rover_reads_the_wheel_board():
    real, simulated = (ET.fromstring(expand(sim).encode()) for sim in ("false", "true"))
    wheels = real.find("ros2_control[@name='rover_wheels']/hardware")
    settings = {param.get("name"): param.text for param in wheels.findall("param")}
    assert settings.keys() == {"connection_timeout_ms", "connection_check_period_ms", "velocity_command_joint_order"}
    assert settings["velocity_command_joint_order"].split(", ") == [f"{name}_wheel_joint" for name in ("fl", "fr", "rl", "rr")]
    sensor = real.find("ros2_control[@type='sensor']")
    assert sensor.findtext("hardware/plugin") == "rosbot_hardware_interfaces/RosbotImuSensor"
    assert len(sensor.findall("sensor[@name='imu']/state_interface")) == 10
    assert simulated.find("ros2_control[@type='sensor']") is None  # there the motion sensor is one of Gazebo's
    assert not simulated.findall("ros2_control[@name='rover_wheels']/hardware/param")


def test_wheels(robot):
    places = {name: place(robot, f"{name}_wheel", {})[0] for name in ("fl", "fr", "rl", "rr")}
    assert places["fl"][0] - places["rl"][0] == pytest.approx(0.160)
    wheel = next(link for link in robot.links if link.name == "fl_wheel")
    assert 2 * wheel.collision.geometry.radius == pytest.approx(0.1016)
    assert places["fl"][2] == pytest.approx(wheel.collision.geometry.radius)
    assert places["fl"][1] == pytest.approx(-places["fr"][1])


def test_only_simulated_wheels_are_a_little_off():
    """Left and right differ by one percent, so the wheel odometry drifts like a real one."""
    for sim, share in (("false", 0.0), ("true", 0.005)):
        links = {link.name: link for link in URDF.from_xml_string(expand(sim).encode()).links}
        for name in ("fl", "fr", "rl", "rr"):
            side = 1 if name[1] == "l" else -1
            assert links[f"{name}_wheel"].collision.geometry.radius == pytest.approx(0.0508 * (1 + side * share)), (sim, name)


def test_mass_without_the_arm(robot):
    names = {"body", "unilidar_lidar", "fl_wheel", "fr_wheel", "rl_wheel", "rr_wheel"}
    assert sum(link.inertial.mass for link in robot.links if link.name in names) == pytest.approx(10.3)


@pytest.mark.parametrize("reach_m, flange_z_m", [(0.363, 0.197), (0.342, 0.415), (0.342, 0.425)])
@pytest.mark.parametrize("yaw_rad", [0.0, math.pi / 2, -math.pi / 2])
def test_arm_reaches_floor_and_deck_with_a_level_gripper(robot, reach_m, flange_z_m, yaw_rad):
    joints = {"joint_1": yaw_rad, **arm_angles(reach_m, flange_z_m)}
    limits = {j.name: j.limit for j in robot.joints if j.limit}
    assert all(limits[name].lower <= value <= limits[name].upper for name, value in joints.items())
    base = place(robot, "arm_base", {})[0]
    flange, facing = place(robot, "wrist_flange", joints)
    assert math.hypot(*(flange - base)[:2]) == pytest.approx(reach_m, abs=1e-6)
    assert flange[2] == pytest.approx(flange_z_m, abs=1e-6)
    assert facing[:, 2] == pytest.approx([0, 0, 1], abs=1e-9)
    grip = place(robot, "gripper", joints)[0]
    assert flange[2] - grip[2] == pytest.approx(0.120)


@pytest.mark.parametrize("gap_m", [0.107, 0.127, 0.147])
def test_gripper_joint_is_the_gap(robot, gap_m):
    left, right = (place(robot, jaw, {"gripper_joint": gap_m})[0] for jaw in ("left_jaw", "right_jaw"))
    assert left[1] - right[1] == pytest.approx(gap_m)
    middle = place(robot, "gripper", {})[0]
    assert (left[1] + right[1]) / 2 == pytest.approx(middle[1])


def test_limits_written_in_the_notes(robot):
    """docs/notes/rover.md: gripper 107 to 147 mm, wrist 120 degrees both ways, wheels 9 N*m and 7.1 rad/s."""
    joints = {joint.name: joint for joint in robot.joints}
    gripper, left_jaw, wrist = (joints[name].limit for name in ("gripper_joint", "left_jaw_joint", "joint_4"))
    assert (gripper.lower, gripper.upper) == pytest.approx((0.107, 0.147))
    assert (left_jaw.lower, left_jaw.upper) == pytest.approx((0.107 / 2, 0.147 / 2))
    assert (wrist.lower, wrist.upper) == pytest.approx((-math.radians(120), math.radians(120)), abs=1e-4)
    for name in ("fl", "fr", "rl", "rr"):
        wheel = joints[f"{name}_wheel_joint"].limit
        assert (wheel.effort, wheel.velocity) == pytest.approx((9.0, 7.1)), name


def test_sensors(robot):
    _, lidar = place(robot, "unilidar_lidar", {})
    assert lidar[:, 2] == pytest.approx([math.sqrt(0.5), 0, math.sqrt(0.5)])
    camera, facing = place(robot, "wrist_camera_optical", {})
    assert facing[:, 2] == pytest.approx([0, 0, -1], abs=1e-9)
    grip = place(robot, "gripper", {})[0]
    assert math.hypot(*(camera - grip)[:2]) == pytest.approx(0.050)
