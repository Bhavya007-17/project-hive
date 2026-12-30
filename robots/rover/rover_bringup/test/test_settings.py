"""The settings against the rover's model and against site/notes/rover.md."""

import ast
import itertools
import json
import math
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest
import yaml
from ament_index_python.packages import get_package_share_directory
from urdf_parser_py.urdf import URDF, Box

CONFIG = Path(__file__).parents[1] / "config"
BOX_M = 0.127
ARM = ["joint_1", "joint_2", "joint_3", "joint_4", "joint_5"]
FORWARD_SPEED, SIDEWAYS_SPEED, TURNING_RATE = 6, 7, 11  # places in the lists of robot_localization


def settings(file, node):
    return yaml.safe_load((CONFIG / file).read_text())[f"/rover_01/{node}"]["ros__parameters"]


@pytest.fixture(scope="module")
def robot():
    model = Path(get_package_share_directory("rover_description")) / "urdf" / "rover.urdf.xacro"
    done = subprocess.run(["xacro", str(model), "sim:=false"], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    return URDF.from_xml_string(done.stdout.encode())


def turned(axis, angle):
    x, y, z = axis
    cross = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + math.sin(angle) * cross + (1 - math.cos(angle)) * cross @ cross


def seen_from_parent(points, origin):
    """Points in a frame with this origin, given in the frame the origin stands in."""
    if not origin:
        return points
    roll, pitch, yaw = origin.rpy or (0, 0, 0)
    facing = turned((0, 0, 1), yaw) @ turned((0, 1, 0), pitch) @ turned((1, 0, 0), roll)
    return points @ facing.T + (origin.xyz or (0, 0, 0))


def in_base_link(robot, link, points, joints):
    while link != "base_link":
        joint = next(joint for joint in robot.joints if joint.child == link)
        value = joints.get(joint.name, 0.0)
        if joint.type in ("revolute", "continuous"):
            points = points @ turned(joint.axis, value).T
        elif joint.type == "prismatic":
            half = joint.mimic.multiplier * joints[joint.mimic.joint] if joint.mimic else value
            points = points + np.array(joint.axis) * half
        points, link = seen_from_parent(points, joint.origin), joint.parent
    return points


def edge_points(shape):
    if isinstance(shape, Box):
        return np.array(list(itertools.product(*[(-size / 2, size / 2) for size in shape.size])))
    circle = [(shape.radius * math.cos(a), shape.radius * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 73)]
    return np.array([(x, y, z) for x, y in circle for z in (-shape.length / 2, shape.length / 2)])


def arm_places():
    states = ET.parse(CONFIG / "rover.srdf").getroot().findall("group_state")
    return {state.get("name"): {joint.get("name"): float(joint.get("value")) for joint in state} for state in states}


@pytest.fixture(scope="module")
def edges(robot):
    """Edge points of the rover in base_link: with the arm folded, and with a box in the folded arm."""
    points = []
    for name, gap_m in (("folded", 0.141), ("folded_with_box", BOX_M)):
        joints = arm_places()[name] | {"gripper_joint": gap_m}
        for link in robot.links:
            for part in link.collisions:
                points.append(in_base_link(robot, link.name, seen_from_parent(edge_points(part.geometry), part.origin), joints))
    points.append(in_base_link(robot, "gripper", edge_points(Box((BOX_M,) * 3)), joints))
    return np.vstack(points)


@pytest.fixture(scope="module")
def outline(edges):
    """Seen from above."""
    return edges[:, :2]


def test_wheel_controller_knows_the_wheels_of_the_model(robot):
    drive = settings("controllers.yaml", "diff_drive_controller")
    joints = {joint.name: joint for joint in robot.joints}
    left, right = drive["left_wheel_names"], drive["right_wheel_names"]
    assert sorted(left + right) == sorted(name for name in joints if name.endswith("_wheel_joint"))
    for side, names in ((1, left), (-1, right)):
        for name in names:
            assert joints[name].origin.xyz[1] == pytest.approx(side * drive["wheel_separation"] / 2), name
            wheel = next(link for link in robot.links if link.name == joints[name].child)
            assert wheel.collision.geometry.radius == pytest.approx(drive["wheel_radius"]), name


def test_reverses_only_at_creep_speed():
    """Behind the rover the LiDAR sees nothing near the floor."""
    assert settings("controllers.yaml", "diff_drive_controller")["linear"]["x"]["min_velocity"] == -0.1


def test_position_filter_takes_speed_from_the_wheels_and_only_the_turning_rate_from_the_motion_sensor():
    position_filter = settings("driving.yaml", "position_filter")
    used = {name: {n for n, on in enumerate(value) if on} for name, value in position_filter.items() if name.endswith("_config")}
    assert used == {"odom0_config": {FORWARD_SPEED, SIDEWAYS_SPEED}, "imu0_config": {TURNING_RATE}}


def test_stop_zones_follow_the_outline(outline):
    zones = settings("driving.yaml", "collision_monitor")["stop_zone"]
    (rear, right), (front, left) = outline.min(axis=0), outline.max(axis=0)
    corners = {name: np.array(ast.literal_eval(zones[name]["points"])) for name in zones["velocity_polygons"]}
    for name, ahead, behind in (("forward", 0.10, 0), ("backward", 0, 0.05)):
        assert corners[name].max(axis=0) == pytest.approx((front + ahead, left + 0.05), abs=0.002), name
        assert corners[name].min(axis=0) == pytest.approx((rear - behind, right - 0.05), abs=0.002), name
    # a turn sweeps a circle, and the zone's sides have to lie 0.05 m outside of it
    swept = np.hypot(*outline.T).max() + 0.05
    around = corners["turning"]
    middles = (around + np.roll(around, 1, axis=0)) / 2
    assert np.hypot(*middles.T) == pytest.approx(swept, abs=0.002)


def test_the_filter_cuts_out_the_rover_and_nothing_of_the_stop_zones(outline):
    cut = settings("driving.yaml", "cloud_filter")
    assert cut["negative"] is True
    assert ((cut["min_x"], cut["min_y"]) <= outline.min(axis=0) - 0.009).all()
    assert (outline.max(axis=0) + 0.009 <= (cut["max_x"], cut["max_y"])).all()
    assert (outline.min(axis=0) - 0.021 <= (cut["min_x"], cut["min_y"])).all()
    assert ((cut["max_x"], cut["max_y"]) <= outline.max(axis=0) + 0.021).all()


def test_the_filter_and_the_zones_reach_over_the_whole_rover(edges):
    cloud = settings("driving.yaml", "collision_monitor")["cloud"]
    assert cloud["max_height"] == pytest.approx(edges[:, 2].max() + 0.1, abs=0.005)
    assert settings("driving.yaml", "cloud_filter")["max_z"] >= cloud["max_height"]


def test_the_folded_arm_stays_near_the_rover_and_starts_there(robot, outline):
    """Behind the deck, which ends at -0.181, the held box is the farthest part. The simulation starts with the arm folded."""
    assert outline[:, 0].min() == pytest.approx(-0.196, abs=0.001)
    model = Path(get_package_share_directory("rover_description")) / "urdf" / "rover.urdf.xacro"
    simulated = subprocess.run(["xacro", str(model), "sim:=true", "controllers_file:=/none.yaml"], capture_output=True, text=True)
    arm = ET.fromstring(simulated.stdout.encode()).find("ros2_control[@name='rover_arm']")
    start = {joint.get("name"): float(joint.findtext("state_interface/param")) for joint in arm.findall("joint")}
    places = arm_places()
    assert {joint: start[joint] for joint in ARM} == places["folded"]
    limits = {joint.name: joint.limit for joint in robot.joints if joint.limit}
    for name, joints in places.items():
        assert list(joints) == ARM, name
        assert all(limits[joint].lower <= value <= limits[joint].upper for joint, value in joints.items()), name


def test_numbers_of_the_wheel_controller():
    """Task s9 and site/notes/rover.md: 100 rounds a second, brakes 0.5 s after the last command, speed limits."""
    drive, mux = settings("controllers.yaml", "diff_drive_controller"), settings("driving.yaml", "twist_mux")
    assert settings("controllers.yaml", "controller_manager")["update_rate"] == 100
    assert drive["cmd_vel_timeout"] == 0.5
    assert [one["timeout"] for one in mux["topics"].values()] == [0.5]
    ahead, turn = drive["linear"]["x"], drive["angular"]["z"]
    assert (ahead["max_velocity"], turn["min_velocity"], turn["max_velocity"]) == (0.3, -0.75, 0.75)
    assert (ahead["max_acceleration"], ahead["max_deceleration"]) == (0.5, -1.0)


def test_an_arm_that_leaves_its_path_stops():
    """site/notes/rover.md: path tolerance 0.1 rad."""
    allowed = settings("controllers.yaml", "arm_controller")["constraints"]
    assert {joint: allowed[joint]["trajectory"] for joint in ARM} == dict.fromkeys(ARM, 0.1)


def test_the_arm_is_planned_at_the_speed_share_of_its_package(robot):
    package = Path(__file__).resolve().parents[4] / "contracts" / "package" / "examples" / "package--rover-01.json"
    limits = {limit["id"]: limit for limit in json.loads(package.read_text(encoding="utf-8"))["limits"]}
    planned = settings("arm_planner.yaml", "move_group")["robot_description_planning"]["joint_limits"]
    assert planned.keys() == {*ARM, "gripper_joint"}
    full = {joint.name: joint.limit.velocity for joint in robot.joints if joint.name in planned}
    for joint in ARM:
        assert planned[joint]["has_velocity_limits"] is True
        assert planned[joint]["max_velocity"] == pytest.approx(limits["arm.speed_share"]["max"] * full[joint], abs=1e-4), joint
    assert planned["gripper_joint"]["max_velocity"] <= full["gripper_joint"]
    assert planned["gripper_joint"]["min_position"] == next(j.limit.lower for j in robot.joints if j.name == "gripper_joint")
