"""The model against task s9, contracts/package/examples/package--rover-01.json, site/notes/rover.md and the maker of the arm."""

import json
import math
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest
from urdf_parser_py.urdf import URDF

MODEL = Path(__file__).parents[1] / "urdf" / "rover.urdf.xacro"
PACKAGE = Path(__file__).resolve().parents[4] / "contracts" / "package" / "examples" / "package--rover-01.json"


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


def arm_angles(reach_m, z_m):
    """joint_2 to joint_4 for level jaws around a place at this distance from the joint_1 axis, worked out apart from the package."""
    ahead, up = reach_m - 0.040 - 0.0592999999 - 0.138, z_m - 0.226
    upper, fore, rise = 0.113, math.hypot(0.1360845, 0.0329458), math.atan2(0.0329458, 0.1360845)
    far = math.hypot(ahead, up)
    lift = math.atan2(up, ahead) + math.acos((upper**2 + far**2 - fore**2) / (2 * upper * far))
    forearm = math.atan2(up - upper * math.sin(lift), ahead - upper * math.cos(lift)) - rise
    joint_2 = math.remainder(lift - math.pi / 2, math.tau)
    return {"joint_2": joint_2, "joint_3": forearm - joint_2, "joint_4": forearm}


@pytest.mark.parametrize("sim", ["true", "false"])
def test_is_a_valid_urdf(sim, tmp_path):
    file = tmp_path / "rover.urdf"
    file.write_text(expand(sim))
    done = subprocess.run(["check_urdf", str(file)], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr


def test_the_switch_changes_only_plugins_and_simulated_parts():
    real, simulated = expand("false"), expand("true")
    assert "gz" not in real and "<gazebo" not in real
    for plugin in ("RosbotSystem", "so_arm_102_hardware/Follower"):
        assert plugin in real and plugin not in simulated
    first, second = (URDF.from_xml_string(text.encode()) for text in (real, simulated))
    assert [j.name for j in first.joints] == [j.name for j in second.joints]
    assert [link.name for link in first.links] == [link.name for link in second.links]
    some_pose = {"joint_1": 0.4, "joint_2": 0.5, "joint_3": 0.2, "joint_4": -0.3, "joint_5": 0.1, "gripper_joint": 0.127, "fl_wheel_joint": 1.0}
    for one, other in zip(first.links, second.links):
        for here, there in zip(place(first, one.name, some_pose), place(second, other.name, some_pose)):
            assert here == pytest.approx(there, abs=1e-9), one.name
        assert (one.inertial is None) == (other.inertial is None), one.name
        if one.inertial:
            assert one.inertial.mass == other.inertial.mass, one.name
            assert vars(one.inertial.inertia) == vars(other.inertial.inertia), one.name
    for one, other in zip(first.joints, second.joints):
        assert (one.type, one.axis) == (other.type, other.axis), one.name
        assert (one.limit is None) == (other.limit is None), one.name
        if one.limit:
            jaw = one.name in ("gripper_joint", "left_jaw_joint")  # Gazebo places the rover with its jaws at 0
            assert vars(other.limit) == vars(one.limit) | ({"lower": 0.0} if jaw else {}), one.name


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


def test_the_real_arm_gets_its_three_settings():
    """The maker's driver takes the names of the settings from its own README. Without values it refuses to start."""
    hardware = ET.fromstring(expand("false").encode()).find("ros2_control[@name='rover_arm']/hardware")
    assert {param.get("name"): param.text for param in hardware.findall("param")} == dict.fromkeys(
        ("bridge_script", "calibration_digest", "port")
    )


def test_wheels(robot):
    """Task s9: 160 mm from front to rear, about 610 mm from left to right, 101.6 mm high."""
    places = {name: place(robot, f"{name}_wheel", {})[0] for name in ("fl", "fr", "rl", "rr")}
    assert places["fl"][0] - places["rl"][0] == pytest.approx(0.160)
    assert places["fl"][1] - places["fr"][1] == pytest.approx(0.610)
    wheel = next(link for link in robot.links if link.name == "fl_wheel")
    assert 2 * wheel.collision.geometry.radius == pytest.approx(0.1016)
    assert places["fl"][2] == pytest.approx(wheel.collision.geometry.radius)
    assert places["fl"][1] == pytest.approx(-places["fr"][1])


def test_the_frame_stands_between_the_wheels(robot):
    body, wheel = (next(link for link in robot.links if link.name == name).collision.geometry for name in ("body", "fl_wheel"))
    assert body.size[1] == pytest.approx(0.550)
    assert body.size[1] / 2 < place(robot, "fl_wheel", {})[0][1] - wheel.length / 2


def test_the_arm_stands_on_the_front_edge_of_the_deck(robot):
    """Task s9: 126 mm over the floor, in the middle. The deck ends where the base plate of the arm ends."""
    at = place(robot, "arm_base", {})[0]
    body = next(link for link in robot.links if link.name == "body")
    assert at[1:] == pytest.approx([0, 0.126])
    assert place(robot, "body", {})[0][2] + body.collision.geometry.size[2] / 2 == pytest.approx(0.126)
    assert at[0] + 0.044 == pytest.approx(body.collision.geometry.size[0] / 2)


def test_the_arm_weighs_as_much_as_the_makers(robot):
    """site/notes/rover.md says about 0.9 kg. The maker's model has 0.922 kg up to the gripper body, and 16 g of clamps."""
    names = {"arm_base", "turret", "upper_arm", "forearm", "wrist", "gripper_body"}
    assert sum(link.inertial.mass for link in robot.links if link.name in names) == pytest.approx(0.922, abs=0.001)
    for link in robot.links:
        if link.inertial:  # else the simulator refuses the model
            assert np.linalg.eigvalsh(np.array(link.inertial.inertia.to_matrix())).min() > 0, link.name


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


@pytest.mark.parametrize("reach_m, z_m", [(0.366, 0.0635), (0.42, 0.0635), (0.374, 0.2844), (0.28, 0.38)])
@pytest.mark.parametrize("bearing_rad", [0.0, math.pi / 2, -math.pi / 2])
def test_arm_reaches_floor_and_deck_with_level_jaws(robot, reach_m, z_m, bearing_rad):
    joints = {"joint_1": -bearing_rad, **arm_angles(reach_m, z_m)}
    limits = {j.name: j.limit for j in robot.joints if j.limit}
    assert all(limits[name].lower <= value <= limits[name].upper for name, value in joints.items())
    axis = place(robot, "turret", {})[0]
    grip, facing = place(robot, "gripper", joints)
    ahead = np.array([math.cos(bearing_rad), math.sin(bearing_rad), 0])
    # the maker's joint_4 stands 0.05 mm beside the middle
    assert grip == pytest.approx(axis * (1, 1, 0) + ahead * reach_m + (0, 0, z_m), abs=1e-4)
    assert facing[:, 0] == pytest.approx(ahead, abs=1e-6)
    assert facing[:, 2] == pytest.approx([0, 0, 1], abs=1e-6)


@pytest.mark.parametrize("gap_m", [0.056, 0.127, 0.141])
def test_gripper_joint_is_the_gap(robot, gap_m):
    left, right = (place(robot, jaw, {"gripper_joint": gap_m})[0] for jaw in ("left_jaw", "right_jaw"))
    assert left[1] - right[1] == pytest.approx(gap_m)
    middle = place(robot, "gripper", {})[0]
    assert (left[1] + right[1]) / 2 == pytest.approx(middle[1])


def test_the_jaws_hold_a_box_past_its_middle_and_the_palm_stays_free(robot):
    parts = {link.name: link for link in robot.links}
    grip_x = place(robot, "gripper", {})[0][0]
    jaw, palm = parts["left_jaw"].collision, parts["gripper_body"].collisions[-1]
    jaw_end = place(robot, "left_jaw", {})[0][0] + jaw.origin.xyz[0] + jaw.geometry.size[0] / 2
    palm_end = place(robot, "gripper_body", {})[0][0] + palm.origin.xyz[0] + palm.geometry.size[0] / 2
    assert jaw_end - grip_x == pytest.approx(0.020)
    assert grip_x - 0.127 / 2 - palm_end == pytest.approx(0.0065)


def test_limits_of_the_package_and_the_notes(robot):
    joints = {joint.name: joint for joint in robot.joints}
    opening = next(one for one in json.loads(PACKAGE.read_text(encoding="utf-8"))["facts"] if one["id"] == "gripper.gripper_opening")
    gripper, left_jaw = joints["gripper_joint"].limit, joints["left_jaw_joint"].limit
    assert [gripper.lower, gripper.upper] == pytest.approx(opening["value"])
    assert [left_jaw.lower, left_jaw.upper] == pytest.approx([value / 2 for value in opening["value"]])
    for name in ("fl", "fr", "rl", "rr"):
        wheel = joints[f"{name}_wheel_joint"].limit  # site/notes/rover.md
        assert (wheel.effort, wheel.velocity) == pytest.approx((9.0, 7.1)), name


def test_sensors(robot):
    lidar_at, lidar = place(robot, "unilidar_lidar", {})
    assert lidar[:, 2] == pytest.approx([math.sqrt(0.5), 0, math.sqrt(0.5)])
    eye = place(robot, "unilidar_eye", {})[0]
    assert np.linalg.norm(eye - lidar_at) == pytest.approx(0.0445)


def test_the_wrist_camera_sees_both_tips_and_the_box(robot):
    """In the camera's frame z looks ahead, x to the right and y down. 70 degrees across, and 640 x 400 pixels."""
    at, facing = place(robot, "wrist_camera_optical", {})
    grip = place(robot, "gripper", {})[0]
    across, down = math.tan(math.radians(35)), math.tan(math.radians(35)) * 400 / 640
    tips = [grip + (0.020, side * 0.0635, 0) for side in (1, -1)]
    front_edge = [grip + (0.0635, side * 0.0635, 0.0635) for side in (1, -1)]
    for point in tips + front_edge:
        right, below, ahead = facing.T @ (point - at)
        assert ahead > 0 and abs(right / ahead) < across and abs(below / ahead) < down, point
