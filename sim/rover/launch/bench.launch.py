"""The rover alone in its small world."""

import tempfile
from pathlib import Path

from ament_index_python.packages import get_package_prefix, get_package_share_directory
from hive_sim_rover.bench import bench_sdf
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess, IncludeLaunchDescription, OpaqueFunction
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration


def start(context):
    domain = LaunchConfiguration("domain").perform(context)
    window = {"true": [], "false": ["-s", "--headless-rendering"]}[LaunchConfiguration("gui").perform(context).lower()]
    world = Path(tempfile.mkdtemp(prefix="rover_bench_")) / "rover_bench.sdf"
    world.write_text(bench_sdf())
    env = {"ROS_DOMAIN_ID": domain, "GZ_SIM_SYSTEM_PLUGIN_PATH": str(Path(get_package_prefix("gz_ros2_control")) / "lib")}
    rover = Path(get_package_share_directory("rover_bringup")) / "launch" / "rover.launch.py"
    return [
        ExecuteProcess(cmd=["gz", "sim", "-r", *window, str(world)], additional_env=env, output="screen"),
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(str(rover)),
            launch_arguments={"sim": "true", "domain": domain, "x": "0.0", "y": "0.0", "yaw": "0.0"}.items(),
        ),
    ]


def generate_launch_description():
    return LaunchDescription(
        [
            DeclareLaunchArgument("domain", default_value="11", description="ROS domain of all programs"),
            DeclareLaunchArgument("gui", default_value="true", description="true: with a window"),
            OpaqueFunction(function=start),
        ]
    )
