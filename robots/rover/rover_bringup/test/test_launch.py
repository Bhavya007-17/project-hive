"""Both launch files, read without starting a program."""

import importlib.util
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from launch import LaunchContext
from launch.actions import DeclareLaunchArgument, LogInfo, OpaqueFunction
from launch.utilities import perform_substitutions
from launch_ros.actions import Node
from launch_ros.utilities import evaluate_parameters

LAUNCH = Path(__file__).parents[1] / "launch"
CONTROLLERS = {"joint_state_broadcaster", "diff_drive_controller", "arm_controller", "gripper_controller"}
DOMAIN = "41"


def actions(file="rover.launch.py", **arguments):
    """What the launch file would do, and the context with its arguments."""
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
    return context, [p for a in entities if isinstance(a, OpaqueFunction) for p in a.execute(context)]


def programs(file="rover.launch.py", **arguments):
    context, found = actions(file, **arguments)
    return context, [one for one in found if isinstance(one, Node)]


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


def test_a_lost_answer_does_not_hold_up_the_start_for_long():
    """ROS can lose an answer of the controller manager. The spawner asks again only when this time is over."""
    context, found = programs(sim="true")
    words = [perform_substitutions(context, part) for part in program(found, "spawner").cmd]
    switch_s, answer_s = (float(words[words.index(name) + 1]) for name in ("--switch-timeout", "--service-call-timeout"))
    assert switch_s < answer_s <= 30


@pytest.mark.parametrize("sim, brings_motors, others", [("true", "create", "ros2_control_node"), ("false", "ros2_control_node", "create")])
def test_motors_are_simulated_or_real_but_never_both(sim, brings_motors, others):
    names = [one.node_executable for one in programs(sim=sim)[1]]
    assert brings_motors in names and others not in names


@pytest.mark.parametrize("sim, boards, goes_to", [("true", 1, "cmd_vel_checked"), ("false", 0, None)])
def test_only_in_the_simulation_a_pretend_wheel_board_stands_before_the_wheels(sim, boards, goes_to):
    context, found = programs(sim=sim)
    assert [one.node_executable for one in found].count("wheel_board") == boards
    names = program(found, "collision_monitor")._Node__remappings
    renamed = {perform_substitutions(context, old): perform_substitutions(context, new) for old, new in names}
    assert renamed.get("diff_drive_controller/cmd_vel") == goes_to


def test_the_driver_of_the_real_arm_gets_its_three_settings():
    """It refuses to start without them, and only a launch argument can bring them."""
    given = {"arm_port": "/dev/arm", "arm_calibration": "abc123", "arm_bridge": "/opt/servo_bridge.cjs"}
    context, found = programs(sim="false", **given)
    settings = evaluate_parameters(context, program(found, "robot_state_publisher")._Node__parameters)
    urdf = next(part["robot_description"] for part in settings if "robot_description" in part)
    driver = ET.fromstring(urdf).find("ros2_control[@name='rover_arm']/hardware")
    assert {one.get("name"): one.text for one in driver.findall("param")} == {
        "port": given["arm_port"],
        "calibration_digest": given["arm_calibration"],
        "bridge_script": given["arm_bridge"],
    }


@pytest.mark.parametrize("sim", ["true", "false"])
def test_says_that_two_sensors_of_the_real_rover_are_missing(sim):
    context, found = actions(sim=sim)
    said = " ".join(perform_substitutions(context, one.msg) for one in found if isinstance(one, LogInfo))
    assert ("does not start the LiDAR and the wrist camera" in said) == (sim == "false")
