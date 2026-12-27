"""MoveIt's move_group for the rover's arm and gripper. It runs on the desktop, not on the rover."""

from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, OpaqueFunction
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node

NAME = "rover_01"


def start(context):
    sim = {"true": True, "false": False}[LaunchConfiguration("sim").perform(context).lower()]
    config = Path(get_package_share_directory("rover_bringup")) / "config"
    return [
        Node(
            package="moveit_ros_move_group",
            executable="move_group",
            namespace=NAME,
            additional_env={"ROS_DOMAIN_ID": LaunchConfiguration("domain").perform(context)},
            # the model itself comes from the topic robot_description, so there is only one of it
            parameters=[
                str(config / "arm_planner.yaml"),
                {"robot_description_semantic": (config / "rover.srdf").read_text(), "use_sim_time": sim},
            ],
            remappings=[("/tf", "tf"), ("/tf_static", "tf_static")],
        )
    ]


def generate_launch_description():
    return LaunchDescription(
        [
            DeclareLaunchArgument("sim", default_value="false", description="true: use the simulation's clock"),
            DeclareLaunchArgument("domain", default_value="11", description="ROS domain of the rover's programs"),
            OpaqueFunction(function=start),
        ]
    )
