from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    return LaunchDescription([
        Node(package="controller_manager", executable="ros2_control_node", parameters=["config/controllers.yaml"]),
        Node(package="controller_manager", executable="spawner", arguments=["joint_state_broadcaster"]),
        Node(package="controller_manager", executable="spawner", arguments=["arm_controller"]),
        Node(package="controller_manager", executable="spawner", arguments=["gripper_controller"]),
        Node(package="heron_camera", executable="camera_node", name="wrist_camera"),
    ])
