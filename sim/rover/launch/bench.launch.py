"""The rover alone in its small world."""

import tempfile
from pathlib import Path

from ament_index_python.packages import get_package_prefix, get_package_share_directory
from hive_sim_rover.bench import NAME, bench_sdf
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess, IncludeLaunchDescription, OpaqueFunction, Shutdown
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def start(context):
    domain = LaunchConfiguration("domain").perform(context)
    place = {axis: LaunchConfiguration(axis).perform(context) for axis in ("x", "y")}
    window = {"true": [], "false": ["-s", "--headless-rendering"]}[LaunchConfiguration("gui").perform(context).lower()]
    world = Path(tempfile.mkdtemp(prefix="rover_bench_")) / "rover_bench.sdf"
    world.write_text(bench_sdf())
    env = {"ROS_DOMAIN_ID": domain, "GZ_SIM_SYSTEM_PLUGIN_PATH": str(Path(get_package_prefix("gz_ros2_control")) / "lib")}
    launch_files = Path(get_package_share_directory("rover_bringup")) / "launch"

    def include(name, **arguments):
        return IncludeLaunchDescription(
            PythonLaunchDescriptionSource(str(launch_files / name)),
            launch_arguments={"sim": "true", "domain": domain, **arguments}.items(),
        )

    return [
        ExecuteProcess(
            cmd=["gz", "sim", "-r", *window, str(world)],
            additional_env=env,
            output="screen",
            on_exit=Shutdown(reason="Gazebo has ended"),
        ),
        Node(
            package="ros_gz_bridge",
            executable="parameter_bridge",
            name="clock_bridge",
            arguments=["/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock"],
            additional_env={"ROS_DOMAIN_ID": domain},
        ),
        include("rover.launch.py", yaw="0.0", **place),
        include("arm_planner.launch.py"),
        Node(
            package="hive_sim_rover",
            executable="grip_helper",
            parameters=[{"world": NAME, "use_sim_time": True}],
            additional_env={"ROS_DOMAIN_ID": domain},
            output="screen",
            on_exit=Shutdown(reason="the grip helper has ended"),
        ),
    ]


def generate_launch_description():
    return LaunchDescription(
        [
            DeclareLaunchArgument("domain", default_value="11", description="ROS domain of all programs"),
            DeclareLaunchArgument("x", default_value="0.0", description="start place, meters. 0: in reach of box and block"),
            DeclareLaunchArgument("y", default_value="0.0", description="start place, meters"),
            DeclareLaunchArgument("gui", default_value="true", description="true: with a window"),
            OpaqueFunction(function=start),
        ]
    )
