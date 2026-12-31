from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument("publish_body"),
        Node(package="tiny_base", executable="tiny_base_node", name="tiny_base",
             parameters=["config/tiny_base.yaml"],
             remappings=[("/cmd_vel", "/tiny/cmd_vel")]),
        Node(package="robot_state_publisher", executable="robot_state_publisher",
             condition=IfCondition(LaunchConfiguration("publish_body"))),
    ])
