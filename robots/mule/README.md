# Mule software

Runs on a Raspberry Pi 4 with Ubuntu 24.04 and ROS 2 Jazzy, domain 12.

| Job | Package | License |
|---|---|---|
| Wheel controller | [`diff_drive_controller`](https://github.com/ros-controls/ros2_controllers) 4.43.1 | Apache-2.0 |
| Link to the wheel board | [micro-ROS agent](https://github.com/micro-ROS/micro-ROS-Agent) 5.0.2 and the pattern of [rosbot_ros](https://github.com/husarion/rosbot_ros) | Apache-2.0 |
| Position from wheels and motion sensor | [`robot_localization`](https://github.com/cra-ros-pkg/robot_localization) 3.8.4 | Apache-2.0 or BSD, the package names both |
| 2D LiDAR | [`rplidar_ros`](https://github.com/Slamtec/rplidar_ros) 2.1.0 | BSD-2-Clause |
| Obstacle stop and speed caps | [`nav2_collision_monitor`](https://github.com/ros-navigation/navigation2) and `nav2_velocity_smoother` 1.3.14 | Apache-2.0 |
| Choice between command sources | [`twist_mux`](https://github.com/ros-teleop/twist_mux) 4.5.0 | Apache-2.0 |

Wheel firmware: [`../../firmware/wheels/`](../../firmware/wheels/).
