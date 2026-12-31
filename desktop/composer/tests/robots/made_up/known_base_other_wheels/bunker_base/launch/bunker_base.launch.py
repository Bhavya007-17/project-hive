from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    return LaunchDescription([
        Node(package="bunker_base", executable="bunker_base_node", name="bunker_base_node"),
    ])
