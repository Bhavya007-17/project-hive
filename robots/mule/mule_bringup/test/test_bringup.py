"""The mule's launch file and settings, read without starting a program."""

import importlib.util
from pathlib import Path

import pytest
import xacro
import yaml
from ament_index_python.packages import get_package_share_directory
from launch import LaunchContext
from launch.actions import DeclareLaunchArgument, OpaqueFunction
from launch_ros.actions import Node
from launch_ros.utilities import evaluate_parameters

PACKAGE = Path(__file__).parents[1]
YAW, YAW_RATE = 5, 11  # places in the filter's lists of 15 values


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


def filter_settings(sim):
    """All settings of the position filter. A later one replaces an earlier one, as in ROS."""
    context, found = nodes(sim=sim)
    settings = {}
    for part in evaluate_parameters(context, found["position_filter"]._Node__parameters):
        if isinstance(part, Path):
            part = yaml.safe_load(part.read_text())["/mule_01/position_filter"]["ros__parameters"]
        settings.update(part)
    return settings


@pytest.mark.parametrize("sim, heading", [("true", False), ("false", True)])
def test_only_the_real_motion_sensor_gives_a_heading(sim, heading):
    settings = filter_settings(sim)
    used = settings["imu0_config"]
    assert used[YAW] is heading
    assert used[YAW_RATE] is True
    assert len(used) == 15 and sum(used) == 1 + heading
    assert settings["imu0"] == "imu/data"


def test_description_and_controller_have_the_same_wheels():
    urdf = Path(get_package_share_directory("mule_description")) / "urdf" / "mule.urdf.xacro"
    robot = xacro.process_file(str(urdf)).documentElement
    settings = yaml.safe_load((PACKAGE / "config" / "controllers.yaml").read_text())
    controller = settings["/mule_01/diff_drive_controller"]["ros__parameters"]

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
