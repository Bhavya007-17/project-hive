"""The simulated controllers run inside the Gazebo server, in its one ROS domain. So no program may go to another one."""

import importlib.util
from pathlib import Path

from launch import LaunchContext
from launch.actions import DeclareLaunchArgument, OpaqueFunction
from launch.utilities import perform_substitutions
from launch_ros.actions import Node

LAUNCH_FILE = Path(__file__).parents[1] / "launch" / "rover.launch.py"


def test_every_program_runs_in_the_same_domain():
    spec = importlib.util.spec_from_file_location("rover_launch", LAUNCH_FILE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    entities = module.generate_launch_description().entities
    context = LaunchContext()
    for number, argument in enumerate(a for a in entities if isinstance(a, DeclareLaunchArgument)):
        default = perform_substitutions(context, argument.default_value)
        context.launch_configurations[argument.name] = str(40 + number) if "domain" in argument.name else default
    context.launch_configurations["sim"] = "true"
    programs = [p for a in entities if isinstance(a, OpaqueFunction) for p in a.execute(context) if isinstance(p, Node)]
    domains = {
        perform_substitutions(context, value)
        for program in programs
        for name, value in program.additional_env
        if perform_substitutions(context, name) == "ROS_DOMAIN_ID"
    }
    assert len(programs) > 5
    assert domains == {context.launch_configurations["domain"]}
