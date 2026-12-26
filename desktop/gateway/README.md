# Gateway

The only way to a robot. One process per robot joins the robot's own ROS network, copies the listed topics to the desktop, and is the only program that sends the robot a command.

| Folder | For | Starts from |
|---|---|---|
| `ground/` | Rover and mule | [`domain_bridge`](https://github.com/ros2/domain_bridge) 0.5.0 (Apache-2.0), [cpp-httplib](https://github.com/yhirose/cpp-httplib) 0.72.0 (MIT) |
| `drone/` | Drone | [MAVSDK](https://github.com/mavlink/MAVSDK) 4.7.0 in Python (BSD-3-Clause) |

- **Address:** 127.0.0.1:8811 rover, 8812 mule, 8813 drone.
- **Pages:** [`../../contracts/gateway/`](../../contracts/gateway/).

## Rules

- It starts stopped and latched. Nothing moves until a person re-arms.
- It lets motion through only for the robot that holds the right to move, and only while that robot's agent sends its heartbeat.
- It caps every speed after the choice between the inputs, so no input can go around the cap.
- A topic that is not on the list does not cross.
- It never says that a robot stands still because it sent a stop. It says so when the robot's own data shows it.

## Test

Rover and mule: `tools/test-ros.sh hive_gateway`. Drone: `uv run pytest desktop/gateway/drone`.
