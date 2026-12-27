# Rover software

Runs on the rover's NVIDIA Jetson with ROS 2 Jazzy, domain 11.

| Job | Package | License |
|---|---|---|
| Wheels, position, obstacle stop | the same packages as the [mule](../mule/) | |
| 4D LiDAR | [`unilidar_sdk2`](https://github.com/unitreerobotics/unilidar_sdk2) 2.0.10 | BSD-3-Clause file, GPL in one package file, one closed library. Free to use, marked |
| Wrist camera | [`usb_cam`](https://github.com/ros-drivers/usb_cam) 0.8.1 | BSD |
| Arm and gripper servos | ROS 2 driver of the [SO-ARM-102](https://github.com/roboninecom/SO-ARM102), only tested with simulated motors so far | Apache-2.0 |
| Arm motion | [MoveIt 2](https://github.com/moveit/moveit2) 2.12.4 | BSD-3-Clause |

Wheel firmware: [`../../firmware/wheels/`](../../firmware/wheels/). The arm needs none, each servo has its own controller.
