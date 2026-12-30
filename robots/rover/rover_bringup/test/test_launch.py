"""Both launch files, read without starting a program."""

import importlib.util
from pathlib import Path

import pytest
from launch import LaunchContext
from launch.actions import DeclareLaunchArgument, OpaqueFunction
from launch.utilities import perform_substitutions
from launch_ros.actions import Node
from launch_ros.utilities import evaluate_parameters

LAUNCH = Path(__file__).parents[1] / "launch"
CONTROLLERS = {"joint_state_broadcaster", "diff_drive_controller", "arm_controller", "gripper_controller"}
DOMAIN = "41"


def programs(file="rover.launch.py", **arguments):
    """The programs the launch file would start, and the context with its arguments."""
    spec = importlib.util.spec_from_file_location("launch_file", LAUNCH / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    entities = module.generate_launch_description().entities
    context = LaunchContext()
    context.launch_configurations.update(arguments)
    for argument in (one for one in entities if isinstance(one, DeclareLaunchArgument)):
        context.launch_configurations.setdefault(
            argument.name, perform_substitutions(context, argument.default_value)
        )
    found = [p for a in entities if isinstance(a, OpaqueFunction) for p in a.execute(context) if isinstance(p, Node)]
    return context, found


def program(found, executable):
    return next(one for one in found if one.node_executable == executable)


@pytest.mark.parametrize("sim", ["true", "false"])
@pytest.mark.parametrize("file, count", [("rover.launch.py", 7), ("arm_planner.launch.py", 1)])
def test_every_program_gets_its_domain_and_the_right_clock(file, count, sim):
    """In the simulation all of them, because the controllers live in the Gazebo server and so in its one domain."""
    context, found = programs(file, sim=sim, domain=DOMAIN)
    assert len(found) >= count
    for one in found:
        env = {perform_substitutions(context, name): perform_substitutions(context, value) for name, value in one.additional_env}
        assert env["ROS_DOMAIN_ID"] == DOMAIN, one.node_executable
        settings = [part for part in evaluate_parameters(context, one._Node__parameters) if isinstance(part, dict)]
        assert [part["use_sim_time"] for part in settings if "use_sim_time" in part] == [sim == "true"], one.node_executable


@pytest.mark.parametrize("sim, more", [("true", set()), ("false", {"imu_sensor_broadcaster"})])
def test_all_controllers_are_started(sim, more):
    """site/notes/rover.md names them. In the simulation a bridge brings the motion sensor."""
    context, found = programs(sim=sim)
    words = [perform_substitutions(context, part) for part in program(found, "spawner").cmd]
    started = {word for word in words if word.endswith(("_controller", "_broadcaster"))}
    assert started == CONTROLLERS | more


@pytest.mark.parametrize("sim, brings_motors, others", [("true", "create", "ros2_control_node"), ("false", "ros2_control_node", "create")])
def test_motors_are_simulated_or_real_but_never_both(sim, brings_motors, others):
    names = [one.node_executable for one in programs(sim=sim)[1]]
    assert brings_motors in names and others not in names
