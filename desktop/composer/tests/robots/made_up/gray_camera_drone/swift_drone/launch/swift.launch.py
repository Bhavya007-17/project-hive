from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    return LaunchDescription([
        Node(package="swift_drone", executable="offboard", name="offboard"),
        Node(package="swift_drone", executable="down_camera", name="down_camera"),
    ])
