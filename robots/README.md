# Robots

What runs on each robot's own computer: launch files, settings and the robot model. It is the software that a bought robot of its kind would come with. **No Hive code goes here**, and nothing in this folder knows about goals, plans or other robots.

| Folder | Computer | What it brings up |
|---|---|---|
| [`mule/`](mule/) | Raspberry Pi 4 | Wheel controller, position tracking, 2D LiDAR, obstacle stop |
| [`rover/`](rover/) | NVIDIA Jetson | Wheel controller, position tracking, 4D LiDAR, wrist camera, arm and gripper, obstacle stop |
| [`drone/`](drone/) | Raspberry Pi 5 and the flight controller | Position tracking, both cameras, gimbal angle, link to PX4 |

Each robot folder holds up to three things:

- `<robot>_description`: the robot model (URDF). The simulation uses the same model.
- `<robot>_bringup`: one launch file that starts everything on the robot, and its settings.
- `README.md`: what the robot publishes, what it accepts, and how to start it.

## Rules

- ROS 2 Jazzy, Fast DDS, each robot in its own ROS domain: rover 11, mule 12, drone 13.
- Use released packages and settings. Write code only where no package does the job.
- Topics that leave the robot are listed in [`../contracts/gateway/topics.json`](../contracts/gateway/topics.json).
- Every robot stops by itself when commands stop. That works without Hive.

## Test

`tools/test-ros.sh <package>` builds a package and runs its tests. The simulation in [`../sim/`](../sim/) starts the same launch files.
