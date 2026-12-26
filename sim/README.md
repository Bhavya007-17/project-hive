# Simulation twin

The arena and the three robots in Gazebo Harmonic with ROS 2 Jazzy. The twin runs the same Hive code and the same robot settings as the real robots. It tests logic, links and stops. It proves nothing about seeing, gripping or Wi-Fi.

| Folder | What is in it |
|---|---|
| `arena/` | The room with home base, the landing pad, one red and five gray boxes in a random scatter. The mule with four wheels and its 2D LiDAR |
| `drone/` | PX4 in simulation with the depth camera and the down camera |
| `rover/` | The rover with arm, gripper, LiDAR and wrist camera |

- **Starts from:** [rosbot_ros](https://github.com/husarion/rosbot_ros) 1.3.1, branch `jazzy`, for the rover with arm (Apache-2.0), [PX4](https://github.com/PX4/PX4-Autopilot) 1.18.0 with its Gazebo models for the drone (BSD-3-Clause), [`gz_ros2_control`](https://github.com/ros-controls/gz_ros2_control) for the wheels (Apache-2.0).
- **Robot models** live in [`../robots/`](../robots/), so the twin and the real robot share one model.
- **Topic names** are those of the real robots. Each simulated robot runs in the ROS domain of the real one.

## Rules

- The boxes never stand in a grid. Centers are at least 0.65 m apart and at least 0.5 m from walls.
- A gray camera must not be able to tell the red box from a gray one. Red and gray have the same brightness.
- The simulation and the real robots never run at the same time on the Hive desktop.

## Test

`tools/test-ros.sh` builds everything. Each folder's README names the one command that starts it and what must happen.
