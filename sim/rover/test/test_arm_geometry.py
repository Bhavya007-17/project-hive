"""The joint angles against the model itself, and the limits of the elbow."""

import math
import subprocess
from pathlib import Path
from xml.etree import ElementTree

import numpy as np
import pytest
from ament_index_python.packages import get_package_share_directory
from hive_sim_rover.arm_geometry import ELBOW_MAX_RAD, ELBOW_MIN_RAD, Arm, OutOfReach, check_elbow, elbow_rad
from hive_sim_rover.picker import FOLDED


FLANGE_TO_GRIP_M = 0.120  # sim/TASK.md


@pytest.fixture(scope="module")
def model():
    file = Path(get_package_share_directory("rover_description")) / "urdf" / "rover.urdf.xacro"
    done = subprocess.run(["xacro", str(file), "sim:=true"], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    return done.stdout


@pytest.fixture(scope="module")
def arm(model):
    return Arm.from_urdf(model)


def numbers(element, name, default):
    text = element.get(name, default) if element is not None else default
    return [float(part) for part in text.split()]


def turn(axis, angle_rad):
    x, y, z = axis
    cross = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + math.sin(angle_rad) * cross + (1 - math.cos(angle_rad)) * cross @ cross


def place_of(link, model, joints):
    """Position and rotation of a link in base_link, worked out from the description alone."""
    parents = {joint.find("child").get("link"): joint for joint in ElementTree.fromstring(model).findall("joint")}
    at, rotation = np.zeros(3), np.eye(3)
    while link != "base_link":
        joint = parents[link]
        origin, mimic = joint.find("origin"), joint.find("mimic")
        angle_rad = joints.get(joint.get("name"), 0.0)
        if mimic is not None:
            angle_rad = float(mimic.get("multiplier")) * joints[mimic.get("joint")]
        own = np.eye(3)
        if joint.get("type") == "revolute":
            own = turn(numbers(joint.find("axis"), "xyz", "1 0 0"), angle_rad)
        roll, pitch, yaw = numbers(origin, "rpy", "0 0 0")
        fixed = turn((0, 0, 1), yaw) @ turn((0, 1, 0), pitch) @ turn((1, 0, 0), roll)
        at = fixed @ own @ at + numbers(origin, "xyz", "0 0 0")
        rotation = fixed @ own @ rotation
        link = joint.find("parent").get("link")
    return at, rotation


def test_sizes_come_from_the_model(arm):
    assert (arm.x_m, round(arm.y_m, 4), arm.shoulder_ahead_m, round(arm.shoulder_z_m, 4)) == (0.0, 0.1125, 0.020, 0.240)
    assert (arm.upper_arm_m, arm.forearm_m) == (0.175, 0.250)


@pytest.mark.parametrize("reach_m, flange_z_m, elbow_deg", [(0.363, 0.197, 107.5), (0.342, 0.415, 118), (0.342, 0.425, 121)])
def test_elbow_as_in_the_notes(arm, reach_m, flange_z_m, elbow_deg):
    joints = arm.joints_at(reach_m, flange_z_m, 0.0)
    assert 90 + math.degrees(joints["joint_2"] - joints["joint_3"]) == pytest.approx(elbow_deg, abs=0.6)
    assert arm.flange(joints) == pytest.approx((reach_m, flange_z_m), abs=1e-9)


def test_box_place_and_yaw(arm):
    joints = arm.joints_over(0.36, 0.05, 0.197, math.radians(100))
    reach, _ = arm.flange(joints)
    assert reach * math.cos(joints["joint_1"]) == pytest.approx(0.36)
    assert 0.1125 + reach * math.sin(joints["joint_1"]) == pytest.approx(0.05)
    # 100 degrees looks like 10 for a square box, so the wrist turns the short way
    assert joints["joint_1"] + joints["joint_4"] == pytest.approx(math.radians(10))
    assert abs(joints["joint_4"]) <= math.pi / 4


@pytest.mark.parametrize("x_m, y_m, flange_z_m, yaw_deg", [(0.36, 0.05, 0.197, 20), (0.10, 0.46, 0.415, -35), (-0.05, -0.25, 0.30, 10)])
def test_gripper_of_the_model_stands_over_the_box(arm, model, x_m, y_m, flange_z_m, yaw_deg):
    joints = arm.joints_over(x_m, y_m, flange_z_m, math.radians(yaw_deg))
    at, rotation = place_of("gripper", model, joints)
    assert at == pytest.approx((x_m, y_m, flange_z_m - FLANGE_TO_GRIP_M), abs=1e-6)
    assert rotation[2, 2] == pytest.approx(1), "the gripper does not hang straight down"
    beside_deg = (math.degrees(math.atan2(rotation[1, 0], rotation[0, 0])) - yaw_deg + 45) % 90 - 45
    assert beside_deg == pytest.approx(0, abs=1e-4)


def test_the_folded_arm_is_inside_its_limits(arm, model):
    folded = {}
    for joint in ElementTree.fromstring(model).findall("ros2_control/joint"):
        if joint.get("name") in arm.limits_rad:
            folded[joint.get("name")] = float(joint.find("state_interface[@name='position']/param").text)
    assert folded == pytest.approx(FOLDED, abs=1e-6)
    check_elbow([folded])
    assert all(arm.limits_rad[name][0] <= value <= arm.limits_rad[name][1] for name, value in folded.items())


@pytest.mark.parametrize("reach_m, flange_z_m", [(0.32, 0.197), (0.44, 0.197), (0.70, 0.197), (0.342, 0.532)])
def test_refuses_what_the_elbow_must_not_do(arm, reach_m, flange_z_m):
    with pytest.raises(OutOfReach, match="elbow"):
        arm.joints_at(reach_m, flange_z_m, 0.0)


def test_refuses_what_a_joint_cannot_do(arm):
    with pytest.raises(OutOfReach, match="joint_1"):
        arm.joints_at(0.363, 0.197, math.pi)


def test_elbow_limits():
    assert (math.degrees(ELBOW_MIN_RAD), math.degrees(ELBOW_MAX_RAD)) == (pytest.approx(97), pytest.approx(150))


def bent(elbow_deg, joint_2=0.5):
    return {"joint_2": joint_2, "joint_3": math.pi / 2 + joint_2 - math.radians(elbow_deg)}


def test_longest_reach_is_the_one_of_the_task(arm):
    """411 mm from joint_2 to the wrist flange at most, sim/TASK.md"""
    reach, height = arm.flange(bent(150))
    assert math.hypot(reach - arm.shoulder_ahead_m, height - arm.shoulder_z_m) == pytest.approx(0.411, abs=0.0005)


@pytest.mark.parametrize("joint_2", [-0.2, 0.5, 0.9])
def test_path_inside_the_elbow_range_passes(joint_2):
    path = [bent(97.5, joint_2), bent(120, joint_2), bent(149.5, joint_2)]
    assert [math.degrees(elbow_rad(joints)) for joints in path] == pytest.approx([97.5, 120, 149.5])
    check_elbow(path)


@pytest.mark.parametrize("elbow_deg", [96.5, 150.5])
def test_path_just_outside_is_refused_also_in_its_middle(elbow_deg):
    for path in ([bent(elbow_deg)], [bent(120), bent(elbow_deg), bent(120)]):
        with pytest.raises(OutOfReach, match=f"elbow to {elbow_deg} degrees"):
            check_elbow(path)


def test_single_joint_limits_do_not_hold_the_elbow(arm):
    """Upright upper arm and level forearm are inside the limits of both joints, but the elbow stands at 90 degrees."""
    joints = {"joint_2": 0.0, "joint_3": 0.0}
    assert all(arm.limits_rad[name][0] <= value <= arm.limits_rad[name][1] for name, value in joints.items())
    with pytest.raises(OutOfReach, match="90.0 degrees"):
        check_elbow([joints])


def test_names_a_missing_joint():
    with pytest.raises(ValueError, match="arm_base_joint"):
        Arm.from_urdf('<robot name="x"/>')
