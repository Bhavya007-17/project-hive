from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    return LaunchDescription([
        Node(package="tern_base", executable="tern_driver", name="tern_driver", parameters=["config/tern.yaml"]),
        Node(package="robot_state_publisher", executable="robot_state_publisher"),
        # The LiDAR went back to the maker. Put this in again when the new one is here.
        # Node(package="sllidar_ros2", executable="sllidar_node", name="sllidar",
        #      parameters=["config/lidar.yaml"], remappings=[("scan", "/scan")]),
    ])
