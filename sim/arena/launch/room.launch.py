"""ros2 launch hive_sim_arena room.launch.py seed:=7 gui:=false
Builds the room, starts Gazebo with it and passes Gazebo's clock on. The robots come from their own launch files."""

import os
import shutil
import tempfile
from pathlib import Path

from ament_index_python.packages import get_package_prefix
from hive_sim_arena.make_room import write_room
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess, OpaqueFunction, Shutdown
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def start(context):
    def value(name):
        return LaunchConfiguration(name).perform(context)

    domain = {"ROS_DOMAIN_ID": value("domain")}
    folder, at_the_end = value("folder"), [Shutdown()]
    if not folder:
        folder = tempfile.mkdtemp(prefix="hive_room_")
        at_the_end.insert(0, OpaqueFunction(function=lambda _: shutil.rmtree(folder)))
    world, _ = write_room(int(value("seed")), Path(folder))
    window = {"true": [], "false": ["-s", "--headless-rendering"]}[value("gui")]
    # Gazebo finds the plug-in for the simulated motors only with this.
    plugins = [f"{get_package_prefix('gz_ros2_control')}/lib", os.environ.get("GZ_SIM_SYSTEM_PLUGIN_PATH", "")]
    return [
        ExecuteProcess(
            cmd=["gz", "sim", "-r", *window, str(world)],
            additional_env=domain | {"GZ_SIM_SYSTEM_PLUGIN_PATH": ":".join(filter(None, plugins))},
            output="screen",
            on_exit=at_the_end,
        ),
        Node(
            package="ros_gz_bridge",
            executable="parameter_bridge",
            name="clock_bridge",
            arguments=["/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock"],
            additional_env=domain,
        ),
    ]


def generate_launch_description():
    arguments = {
        "seed": ("1", "number of the room. The same number gives the same room"),
        "gui": ("true", "false: without a window"),
        "domain": ("11", "ROS domain of the Gazebo server and of all controllers in it"),
        "folder": ("", "where hive_arena.sdf and room.json go. Empty: a temporary folder, gone when Gazebo ends"),
    }
    return LaunchDescription(
        [
            *(DeclareLaunchArgument(name, default_value=v, description=d) for name, (v, d) in arguments.items()),
            OpaqueFunction(function=start),
        ]
    )
