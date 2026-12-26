# Drone software

The flight controller, a Holybro Kakute H7 v1.5, runs [PX4](https://github.com/PX4/PX4-Autopilot) 1.18.0 (BSD-3-Clause). A Raspberry Pi 5 with ROS 2 Jazzy, domain 13, does the seeing.

| Job | Package | License |
|---|---|---|
| Position tracking from the depth camera | [OpenVINS](https://github.com/rpng/open_vins) 2.7 | GPL-3.0, marked. It runs as its own program |
| Depth camera | [realsense-ros](https://github.com/realsenseai/realsense-ros) 4.59.2 with [librealsense](https://github.com/realsenseai/librealsense) 2.59.2 | Apache-2.0 |
| Down camera | [`camera_ros`](https://github.com/christianrauch/camera_ros) 0.8.1 | MIT |
| PX4 messages in ROS 2 | [Micro XRCE-DDS Agent](https://github.com/eProsima/Micro-XRCE-DDS-Agent) 2.4.3 | Apache-2.0 |
| MAVLink over Wi-Fi | [mavlink-router](https://github.com/mavlink-router/mavlink-router) 4 | Apache-2.0 |

`px4/` holds the parameter file of the flight controller. Every line that differs from PX4's own value says why.

Gimbal firmware: [`../../firmware/gimbal/`](../../firmware/gimbal/).
