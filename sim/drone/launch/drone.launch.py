"""Puts the drone into a running Gazebo world and starts PX4, the pilot's radio and the drone's bridges."""

import tempfile
from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from hive_sim_arena.rooms import WORLD
from hive_sim_drone import px4
from hive_sim_drone.drone import NAME
from hive_sim_drone.start import model_and_bridges
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess, OpaqueFunction, Shutdown
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def flight_controller(folder):
    share = Path(get_package_share_directory("hive_sim_drone"))
    settings = px4.read_settings([share / "config" / "px4_simulation.yaml", share / "config" / "px4_flight.yaml"])
    build = px4.build_folder(folder)
    return ExecuteProcess(
        name="px4",
        cmd=[str(build / "bin" / "px4"), "-d", str(build / "etc")],
        # PX4 keeps changed settings in its folder. A new folder for each start means that only our files count
        cwd=tempfile.mkdtemp(prefix="hive_px4_"),
        additional_env=px4.environment(WORLD, NAME, settings),
        output="screen",
        on_exit=Shutdown(reason="PX4 has ended"),
    )


def pilot_radio(domain):
    return Node(
        package="hive_sim_drone",
        executable="pilot_radio",
        name="pilot_radio",
        additional_env={"ROS_DOMAIN_ID": domain},
        output="screen",
        on_exit=Shutdown(reason="the pilot's radio has ended"),
    )


def parts(context):
    domain, folder = (LaunchConfiguration(name).perform(context) for name in ("domain", "px4"))
    return model_and_bridges(domain, then=[flight_controller(folder), pilot_radio(domain)])


def generate_launch_description():
    return LaunchDescription(
        [
            DeclareLaunchArgument("domain", default_value="13", description="ROS domain of the drone"),
            DeclareLaunchArgument("px4", default_value=px4.default_folder(), description="folder of the built PX4"),
            OpaqueFunction(function=parts),
        ]
    )
