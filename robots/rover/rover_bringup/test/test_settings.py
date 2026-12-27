"""The settings against the rover's model and against docs/notes/rover.md."""

import ast
import itertools
import math
import subprocess
from pathlib import Path

import numpy as np
import pytest
import yaml
from ament_index_python.packages import get_package_share_directory
from urdf_parser_py.urdf import URDF, Box

CONFIG = Path(__file__).parents[1] / "config"
BASE_PARTS = ["body", "unilidar_lidar", "fl_wheel", "fr_wheel", "rl_wheel", "rr_wheel"]  # the folded arm stays inside
ARM = ["joint_1", "joint_2", "joint_3", "joint_4"]
FORWARD_SPEED, SIDEWAYS_SPEED, TURNING_RATE = 6, 7, 11  # places in the lists of robot_localization


def settings(file, node):
    return yaml.safe_load((CONFIG / file).read_text())[f"/rover_01/{node}"]["ros__parameters"]


@pytest.fixture(scope="module")
def robot():
    model = Path(get_package_share_directory("rover_description")) / "urdf" / "rover.urdf.xacro"
    done = subprocess.run(["xacro", str(model), "sim:=false"], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    return URDF.from_xml_string(done.stdout.encode())


def turned(points, rpy):
    roll, pitch, yaw = rpy or (0, 0, 0)
    about_x = [[1, 0, 0], [0, math.cos(roll), -math.sin(roll)], [0, math.sin(roll), math.cos(roll)]]
    about_y = [[math.cos(pitch), 0, math.sin(pitch)], [0, 1, 0], [-math.sin(pitch), 0, math.cos(pitch)]]
    about_z = [[math.cos(yaw), -math.sin(yaw), 0], [math.sin(yaw), math.cos(yaw), 0], [0, 0, 1]]
    return points @ (np.array(about_z) @ np.array(about_y) @ np.array(about_x)).T


def edge_points(shape):
    if isinstance(shape, Box):
        return np.array(list(itertools.product(*[(-size / 2, size / 2) for size in shape.size])))
    circle = [(shape.radius * math.cos(a), shape.radius * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 73)]
    return np.array([(x, y, z) for x, y in circle for z in (-shape.length / 2, shape.length / 2)])


@pytest.fixture(scope="module")
def outline(robot):
    """Edge points of the base in base_link, seen from above."""
    points = []
    for name in BASE_PARTS:
        for collision in next(link for link in robot.links if link.name == name).collisions:
            here, origin = edge_points(collision.geometry), collision.origin
            link = name
            while True:
                if origin:
                    here = turned(here, origin.rpy) + (origin.xyz or (0, 0, 0))
                if link == "base_link":
                    break
                joint = next(joint for joint in robot.joints if joint.child == link)
                link, origin = joint.parent, joint.origin
            points.append(here[:, :2])
    return np.vstack(points)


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


def test_numbers_of_the_wheel_controller():
    """sim/TASK.md and docs/notes/rover.md: 100 rounds a second, brakes 0.5 s after the last command, speed limits."""
    drive, mux = settings("controllers.yaml", "diff_drive_controller"), settings("driving.yaml", "twist_mux")
    assert settings("controllers.yaml", "controller_manager")["update_rate"] == 100
    assert drive["cmd_vel_timeout"] == 0.5
    assert [one["timeout"] for one in mux["topics"].values()] == [0.5]
    ahead, turn = drive["linear"]["x"], drive["angular"]["z"]
    assert (ahead["max_velocity"], turn["min_velocity"], turn["max_velocity"]) == (0.3, -0.75, 0.75)
    assert (ahead["max_acceleration"], ahead["max_deceleration"]) == (0.5, -1.0)


def test_an_arm_that_leaves_its_path_stops():
    """docs/notes/rover.md: path tolerance 0.1 rad."""
    allowed = settings("controllers.yaml", "arm_controller")["constraints"]
    assert {joint: allowed[joint]["trajectory"] for joint in ARM} == dict.fromkeys(ARM, 0.1)


def test_the_planner_plans_no_faster_than_the_joints_may_move(robot):
    limits = settings("arm_planner.yaml", "move_group")["robot_description_planning"]["joint_limits"]
    assert limits.keys() == {*ARM, "gripper_joint"}
    for joint in robot.joints:
        if joint.name in limits:
            assert limits[joint.name]["has_velocity_limits"] is True
            assert limits[joint.name]["max_velocity"] <= joint.limit.velocity, joint.name
