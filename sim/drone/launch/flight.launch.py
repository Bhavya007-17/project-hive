"""The demo room with only the drone in it: ros2 launch hive_sim_drone flight.launch.py"""

import tempfile
from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from hive_sim_arena.make_room import write_room
from hive_sim_drone import px4
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess, IncludeLaunchDescription, OpaqueFunction, Shutdown
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration


def world(context):
    seed = int(LaunchConfiguration("seed").perform(context))
    window = LaunchConfiguration("gui").perform(context) == "true"
    world_file, _ = write_room(seed, tempfile.mkdtemp(prefix="hive_room_"))
    no_window = [] if window else ["-s", "--headless-rendering"]
    return [
        ExecuteProcess(
            name="gazebo",
            cmd=["gz", "sim", "-r", *no_window, str(world_file)],
            output="screen",
            on_exit=Shutdown(reason="Gazebo has ended"),
        )
    ]


def generate_launch_description():
    drone = Path(get_package_share_directory("hive_sim_drone")) / "launch" / "drone.launch.py"
    passed_on = {name: LaunchConfiguration(name) for name in ("domain", "px4")}
    return LaunchDescription(
        [
            DeclareLaunchArgument("seed", default_value="1", description="number of the room"),
            DeclareLaunchArgument(
                "gui", default_value="true", choices=["true", "false"], description="true: with a window"
            ),
            DeclareLaunchArgument("domain", default_value="13", description="ROS domain of the drone"),
            DeclareLaunchArgument("px4", default_value=px4.default_folder(), description="folder of the built PX4"),
            OpaqueFunction(function=world),
            IncludeLaunchDescription(PythonLaunchDescriptionSource(str(drone)), launch_arguments=passed_on.items()),
        ]
    )
