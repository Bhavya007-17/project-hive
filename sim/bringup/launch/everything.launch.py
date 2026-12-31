"""ros2 launch hive_sim_bringup everything.launch.py seed:=7 gui:=false: the room with all three robots in it."""

from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from hive_sim_arena.rooms import MULE_START, ROVER_START, WORLD
from hive_sim_drone import px4
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, GroupAction, IncludeLaunchDescription, OpaqueFunction, Shutdown
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def part(package, file, **arguments):
    """In a group of its own. Otherwise the arguments of one launch file would also reach the next one."""
    path = Path(get_package_share_directory(package)) / "launch" / file
    source = PythonLaunchDescriptionSource(str(path))
    return GroupAction([IncludeLaunchDescription(source, launch_arguments=arguments.items())])


def at(place):
    return dict(zip(("x", "y", "yaw"), map(str, place)))


def start(context):
    seed, gui, rover, mule, drone, px4_folder = (
        LaunchConfiguration(name).perform(context)
        for name in ("seed", "gui", "rover_domain", "mule_domain", "drone_domain", "px4")
    )
    px4.build_folder(px4_folder)  # stops here when PX4 is missing, before anything runs
    # Gazebo runs all controllers in its own domain, and that is the rover's.
    return [
        part("hive_sim_arena", "room.launch.py", seed=seed, gui=gui, domain=rover),
        part("rover_bringup", "rover.launch.py", sim="true", domain=rover, **at(ROVER_START)),
        part("rover_bringup", "arm_planner.launch.py", sim="true", domain=rover),
        Node(
            package="hive_sim_rover",
            executable="grip_helper",
            parameters=[{"world": WORLD, "use_sim_time": True}],
            additional_env={"ROS_DOMAIN_ID": rover},
            output="screen",
            on_exit=Shutdown(reason="the grip helper has ended"),
        ),
        part("mule_bringup", "mule.launch.py", sim="true", domain=mule, controller_domain=rover, **at(MULE_START)),
        part("hive_sim_drone", "drone.launch.py", domain=drone, px4=px4_folder),
    ]


def generate_launch_description():
    arguments = {
        "seed": ("1", "number of the room. The same number gives the same room"),
        "gui": ("true", "false: without a window"),
        "rover_domain": ("11", "ROS domain of the rover, of the Gazebo server and of all controllers"),
        "mule_domain": ("12", "ROS domain of the mule"),
        "drone_domain": ("13", "ROS domain of the drone"),
        "px4": (px4.default_folder(), "folder of the built PX4. The default is PX4_DIR, or ~/PX4-Autopilot without it"),
    }
    return LaunchDescription(
        [
            *(DeclareLaunchArgument(name, default_value=v, description=d) for name, (v, d) in arguments.items()),
            OpaqueFunction(function=start),
        ]
    )
