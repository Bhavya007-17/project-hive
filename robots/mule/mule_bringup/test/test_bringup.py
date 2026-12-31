"""The mule's launch file and settings, read without starting a program."""

import importlib.util
from pathlib import Path

import pytest
import xacro
import yaml
from ament_index_python.packages import get_package_share_directory
from launch import LaunchContext
from launch.actions import DeclareLaunchArgument, OpaqueFunction
from launch.utilities import perform_substitutions
from launch_ros.actions import Node
from launch_ros.utilities import evaluate_parameters

PACKAGE = Path(__file__).parents[1]
YAW, FORWARD_SPEED, SIDEWAYS_SPEED, YAW_RATE = 5, 6, 7, 11  # places in the filter's lists of 15 values


def nodes(**arguments):
    """The programs the launch file would start, by name."""
    file = PACKAGE / "launch" / "mule.launch.py"
    spec = importlib.util.spec_from_file_location("mule_launch", file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    context = LaunchContext()
    context.launch_configurations.update(arguments)
    found = []
    for entity in module.generate_launch_description().entities:
        if isinstance(entity, (DeclareLaunchArgument, OpaqueFunction)):
            found += entity.execute(context) or []
    return context, {node._Node__node_name: node for node in found if isinstance(node, Node)}


@pytest.mark.parametrize("name", ["start_joint_state_broadcaster", "start_diff_drive_controller"])
def test_a_lost_answer_does_not_hold_up_the_start_for_long(name):
    """ROS can lose an answer of the controller manager. The spawner asks again only when this time is over."""
    words = nodes(sim="true")[1][name]._Node__arguments
    switch_s, answer_s = (float(words[words.index(name) + 1]) for name in ("--switch-timeout", "--service-call-timeout"))
    assert switch_s < answer_s <= 30


def filter_settings(sim):
    """All settings of the position filter. A later one replaces an earlier one, as in ROS."""
    context, found = nodes(sim=sim)
    settings = {}
    for part in evaluate_parameters(context, found["position_filter"]._Node__parameters):
        if isinstance(part, Path):
            part = yaml.safe_load(part.read_text())["/mule_01/position_filter"]["ros__parameters"]
        settings.update(part)
    return settings


def controller_settings(name):
    settings = yaml.safe_load((PACKAGE / "config" / "controllers.yaml").read_text())
    return settings[f"/mule_01/{name}"]["ros__parameters"]


@pytest.mark.parametrize("sim, motion_sensor", [("true", {YAW_RATE}), ("false", {YAW, YAW_RATE})])
def test_filter_takes_speed_from_the_wheels_and_turning_from_the_motion_sensor(sim, motion_sensor):
    """site/notes/software/mule.md: "the wheels' own turn rate is not in the filter". Gazebo's heading has no error."""
    settings = filter_settings(sim)
    used = {name: {n for n, on in enumerate(settings[name]) if on} for name in settings if name.endswith("_config")}
    assert used == {"odom0_config": {FORWARD_SPEED, SIDEWAYS_SPEED}, "imu0_config": motion_sensor}
    assert len(settings["odom0_config"]) == len(settings["imu0_config"]) == 15
    assert settings["odom0"] == "diff_drive_controller/odom"
    assert settings["imu0"] == "imu/data"


@pytest.mark.parametrize("sim, goes_to", [("true", "cmd_vel_checked"), ("false", None)])
def test_only_in_the_simulation_a_pretend_wheel_board_stands_before_the_wheels(sim, goes_to):
    context, found = nodes(sim=sim)
    assert ("wheel_board" in found) is (sim == "true")
    names = found["collision_monitor"]._Node__remappings
    renamed = {perform_substitutions(context, old): perform_substitutions(context, new) for old, new in names}
    assert renamed.get("diff_drive_controller/cmd_vel") == goes_to


def test_wheel_controller_and_filter_use_the_same_frames():
    """Left out, the controller puts its namespace in front of both names, and the filter ignores the wheels."""
    wheels, position_filter = controller_settings("diff_drive_controller"), filter_settings("false")
    assert wheels.get("tf_frame_prefix_enable", True) is False
    assert wheels["odom_frame_id"] == position_filter["odom_frame"] == "mule_01/odom"
    assert wheels["base_frame_id"] == position_filter["base_link_frame"] == "mule_01/base_link"


def test_speed_is_the_one_the_wheels_report():
    """Left out, it is worked out from positions and the time between two updates, which jumps on a busy computer."""
    assert controller_settings("diff_drive_controller").get("position_feedback", True) is False


def test_reverses_only_at_creep_speed():
    """site/notes/mule.md: "Reverse and turning on the spot: at most 0.1 m/s"."""
    assert controller_settings("diff_drive_controller")["linear"]["x"]["min_velocity"] == -0.1


@pytest.mark.parametrize("name", ["static_covariance_orientation", "static_covariance_angular_velocity"])
def test_real_motion_sensor_is_not_called_perfect(name):
    """Left out, the variance is 0. The last of the nine numbers is the one of the turn around z."""
    assert controller_settings("imu_sensor_broadcaster").get(name, [0.0] * 9)[8] > 0


def test_description_and_controller_have_the_same_wheels():
    urdf = Path(get_package_share_directory("mule_description")) / "urdf" / "mule.urdf.xacro"
    robot = xacro.process_file(str(urdf)).documentElement
    controller = controller_settings("diff_drive_controller")

    def side_m(name):
        (joint,) = [
            j
            for j in robot.getElementsByTagName("joint")
            if j.getAttribute("name") == name and j.getElementsByTagName("origin")
        ]
        return float(joint.getElementsByTagName("origin")[0].getAttribute("xyz").split()[1])

    for left, right in zip(controller["left_wheel_names"], controller["right_wheel_names"], strict=True):
        assert side_m(left) - side_m(right) == pytest.approx(controller["wheel_separation"])
    wheels = [link for link in robot.getElementsByTagName("link") if link.getAttribute("name").endswith("_wheel")]
    assert len(wheels) == 4
    for wheel in wheels:
        radius = float(wheel.getElementsByTagName("cylinder")[0].getAttribute("radius"))
        assert radius == pytest.approx(controller["wheel_radius"])
