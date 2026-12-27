"""Publishes the places of the drone's parts: /drone_01/robot_description and /drone_01/tf_static."""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import Command, LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
from launch_ros.substitutions import FindPackageShare

NAME = "drone_01"


def generate_launch_description():
    sim, domain = LaunchConfiguration("sim"), LaunchConfiguration("domain")
    model = PathJoinSubstitution([FindPackageShare("drone_description"), "urdf", "drone.urdf.xacro"])
    description = Command(["xacro ", model, " sim:=", sim, " name:=", NAME])
    return LaunchDescription(
        [
            DeclareLaunchArgument("sim", default_value="false", description="true: the simulated drone"),
            DeclareLaunchArgument("domain", default_value="13", description="ROS domain of the drone"),
            Node(
                package="robot_state_publisher",
                executable="robot_state_publisher",
                namespace=NAME,
                parameters=[
                    {
                        "robot_description": ParameterValue(description, value_type=str),
                        "frame_prefix": f"{NAME}/",
                        "publish_frequency": 60.0,
                        "use_sim_time": ParameterValue(sim, value_type=bool),
                    }
                ],
                remappings=[("/tf", "tf"), ("/tf_static", "tf_static")],
                additional_env={"ROS_DOMAIN_ID": domain},
            ),
        ]
    )
