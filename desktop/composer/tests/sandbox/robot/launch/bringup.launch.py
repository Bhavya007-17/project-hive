from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition
from launch.substitutions import Command, LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    here = FindPackageShare("small_robot")
    arm = LaunchConfiguration("arm")
    body = Command(["xacro ", PathJoinSubstitution([here, "urdf", "small.urdf.xacro"]), " arm:=", arm])
    return LaunchDescription([
        DeclareLaunchArgument("arm", default_value="false"),
        DeclareLaunchArgument("log", default_value="info", choices=["info", "debug"]),
        DeclareLaunchArgument("port", default_value="/dev/ttyUSB0"),
        Node(package="robot_state_publisher", executable="robot_state_publisher",
             parameters=[{"robot_description": ParameterValue(body, value_type=str)}]),
        Node(package="small_robot", executable="base", name="base", namespace="small", remappings=[("cmd_vel", "drive")],
             parameters=[PathJoinSubstitution([here, "config", "base.yaml"]), {"port": LaunchConfiguration("port")}]),
        Node(package="small_robot", executable="arm", condition=IfCondition(arm)),
    ])
