"""The joint angles against the model itself, and the limits of the joints."""

import math
import subprocess
from pathlib import Path
from xml.etree import ElementTree

import numpy as np
import pytest
from ament_index_python.packages import get_package_share_directory
from hive_sim_rover.arm_geometry import Arm, OutOfReach
from hive_sim_rover.bench import ROVER_FRONT_M
from hive_sim_rover.picker import DOWN_TO_BOX_M, FREE_POSE_M, folded_arm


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


def level(rotation):
    """The jaws are level when their own x axis has no height and their z axis points up."""
    return rotation[2, 0] == pytest.approx(0, abs=1e-6) and rotation[2, 2] == pytest.approx(1)


def test_sizes_come_from_the_model(arm):
    assert (arm.x_m, arm.y_m, arm.shoulder_ahead_m, round(arm.shoulder_z_m, 4)) == (0.131, 0.0, 0.040, 0.226)
    assert (arm.upper_arm_m, round(arm.forearm_m, 4), arm.hand_m) == (0.113, 0.1400, 0.1973)


@pytest.mark.parametrize("x_m, y_m, z_m", [(0.525, 0.0, 0.0635), (0.505, 0.02, 0.2844), (0.372, -0.309, 0.12), (0.381, 0.12, 0.38)])
def test_level_jaws_of_the_model_are_at_the_place(arm, model, x_m, y_m, z_m):
    at, rotation = place_of("gripper", model, arm.joints_over(x_m, y_m, z_m))
    assert at == pytest.approx((x_m, y_m, z_m), abs=1e-4)  # the maker's hand is 0.05 mm beside the middle
    assert level(rotation)
    assert math.atan2(rotation[1, 0], rotation[0, 0]) == pytest.approx(math.atan2(y_m, x_m - 0.131), abs=1e-3)


def test_joint_1_turns_right(arm):
    assert arm.joints_over(0.40, -0.25, 0.12)["joint_1"] > 0
    assert arm.polar(0.131, -0.4) == pytest.approx((0.4, -math.pi / 2))


def test_the_rover_starts_with_the_folded_arm(arm, model):
    starts = {}
    for joint in ElementTree.fromstring(model).findall("ros2_control/joint"):
        if joint.get("name") in arm.limits_rad:
            starts[joint.get("name")] = float(joint.find("state_interface[@name='position']/param").text)
    assert starts == pytest.approx(folded_arm(), abs=1e-6)


@pytest.mark.parametrize("reach_m", [0.365, 0.375, 0.395, 0.420])
def test_reaches_all_heights_of_a_pick(arm, reach_m):
    """The rover stops where the box is 0.375 to 0.395 m from the arm. 0.420 m is the most that the contract allows."""
    for z_m in DOWN_TO_BOX_M:
        arm.joints_at(reach_m, z_m, 0.0)
    arm.joints_at(*FREE_POSE_M, math.pi - 0.09)


@pytest.mark.parametrize("reach_m, z_m, why", [(0.34, 0.0635, "joint_4"), (0.421, 0.0635, "arm.reach"), (0.60, 0.25, "arm.reach"), (0.42, 0.45, "too long")])
def test_refuses_what_the_arm_cannot_reach(arm, reach_m, z_m, why):
    with pytest.raises(OutOfReach, match=why):
        arm.joints_at(reach_m, z_m, 0.0)


def test_refuses_what_a_joint_cannot_do(arm):
    with pytest.raises(OutOfReach, match="joint_1"):
        arm.joints_at(0.39, 0.12, math.pi)


def test_names_a_missing_joint():
    with pytest.raises(ValueError, match="arm_base_joint"):
        Arm.from_urdf('<robot name="x"/>')


def test_the_front_of_the_frame_is_where_the_gap_to_the_deck_begins(model):
    body = ElementTree.fromstring(model).find("link[@name='body']")
    at, _ = place_of("body", model, {})
    fronts = [
        at[0] + numbers(part.find("origin"), "xyz", "0 0 0")[0] + numbers(part.find("geometry/box"), "size", "")[0] / 2
        for part in body.iter("collision")
    ]
    assert max(fronts) == pytest.approx(ROVER_FRONT_M)
