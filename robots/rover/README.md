# Rover software

Runs on the rover's NVIDIA Jetson with ROS 2 Jazzy, domain 11.

| Job | Package | License |
|---|---|---|
| Wheels, position, obstacle stop | the same packages as the [mule](../mule/) | |
| 4D LiDAR | [`unilidar_sdk2`](https://github.com/unitreerobotics/unilidar_sdk2) 2.0.10 | BSD-3-Clause file, GPL in one package file, one closed library. Free to use, marked |
| Wrist camera | [`usb_cam`](https://github.com/ros-drivers/usb_cam) 0.8.1 | BSD |
| Arm joints J1 to J3 | driver of [ar4_ros_driver](https://github.com/Annin-Robotics/ar4_ros_driver), cut down to three joints | MIT |
| Wrist J4 and gripper servos | [`feetech_ros2_driver`](https://github.com/ros-physical-ai/feetech_ros2_driver), main branch | BSD-3-Clause |
| Arm motion | [MoveIt 2](https://github.com/moveit/moveit2) 2.12.4 | BSD-3-Clause |

Firmware: [`../../firmware/wheels/`](../../firmware/wheels/) and [`../../firmware/arm/`](../../firmware/arm/).
