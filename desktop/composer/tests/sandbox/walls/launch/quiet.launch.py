"""Made up by hand. It does nothing wrong, so its one node has to come out."""
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument("speed", default_value="0.5"),
        Node(package="walls", executable="quiet", parameters=[{"speed": LaunchConfiguration("speed")}]),
    ])
