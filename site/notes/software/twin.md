# Simulation: notes for every block

The website shows the flowchart, what to do and what is pending: https://bhavya007-17.github.io/project-hive/#software/twin. This page keeps the details: how a block works, its rules, its numbers and what happens when it fails.

How sure a number is: **checked** (read in a data sheet or in the CAD), **worked out** (it follows from checked numbers), **guess** (replace it as soon as somebody knows better), **measure it** (nobody knows it yet).

## The room

### The arena in the simulation

The same rules as on the real floor: box centers at least 0.65 m apart, every box at least 0.5 m from a wall. Apart from that they stand anywhere in the room. A seed number makes the same room again, so a failed run can be repeated.

**Where it runs:** Gazebo, in Ubuntu 24.04.

**It is done when:** 200 random rooms all keep the rules, and the same seed gives the same room.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [Gazebo with ros_gz](https://github.com/gazebosim/ros_gz) | The simulator and its bridge to ROS 2 | 1.0.25 | Apache-2.0 | Linux desktop, ROS 2 Jazzy | We add the robot model and the test world. Its values never enter the robot description. |

## The robots

### The mule in the simulation

Four driven wheels, the 2D LiDAR and the deck, with the sizes from the CAD. It speaks through the same ROS 2 topics as the real mule, so the programs above it cannot tell the difference.

**Where it runs:** Gazebo, in Ubuntu 24.04.

**It is done when:** It drives a square, stops for a wall and publishes every topic of the topic list.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [rosbot_ros](https://github.com/husarion/rosbot_ros) | The rover with arm in simulation | 1.3.1, branch `jazzy` | Apache-2.0 | CPU only, on the Hive desktop | None. It is read, never run on a Hive robot. |
| [Gazebo with ros_gz](https://github.com/gazebosim/ros_gz) | The simulator and its bridge to ROS 2 | 1.0.25 | Apache-2.0 | Linux desktop, ROS 2 Jazzy | We add the robot model and the test world. Its values never enter the robot description. |
| [diff_drive_controller](https://github.com/ros-controls/ros2_controllers) | The mule's four-wheel drive controller | 4.43.1 | Apache-2.0 | Linux desktop, ROS 2 Jazzy | Settings only: two left and two right wheels, speed limits, and a command timeout of 0.5 s. |
| [gz_ros2_control](https://github.com/ros-controls/gz_ros2_control) | Simulated motors, so the same controllers run in the twin | 1.2.20 | Apache-2.0 | Linux desktop, ROS 2 Jazzy | Nothing in its code. The robot model loads its plug-in when the simulation switch is on. |

### The rover with its arm in the simulation

Four wheels, the 3D LiDAR, the wrist camera, the five arm joints and the gripper. MoveIt 2 plans the arm. The simulation shows that the software runs. It proves nothing about real gripping.

**Where it runs:** Gazebo, in Ubuntu 24.04.

**It is done when:** Five picks out of five from random places in reach.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [rosbot_ros](https://github.com/husarion/rosbot_ros) | The rover with arm in simulation | 1.3.1, branch `jazzy` | Apache-2.0 | CPU only, on the Hive desktop | None. It is read, never run on a Hive robot. |
| [Gazebo with ros_gz](https://github.com/gazebosim/ros_gz) | The simulator and its bridge to ROS 2 | 1.0.25 | Apache-2.0 | Linux desktop, ROS 2 Jazzy | We add the robot model and the test world. Its values never enter the robot description. |
| [diff_drive_controller](https://github.com/ros-controls/ros2_controllers) | The mule's four-wheel drive controller | 4.43.1 | Apache-2.0 | Linux desktop, ROS 2 Jazzy | Settings only: two left and two right wheels, speed limits, and a command timeout of 0.5 s. |
| [gz_ros2_control](https://github.com/ros-controls/gz_ros2_control) | Simulated motors, so the same controllers run in the twin | 1.2.20 | Apache-2.0 | Linux desktop, ROS 2 Jazzy | Nothing in its code. The robot model loads its plug-in when the simulation switch is on. |

### The drone in the simulation

PX4 can run on a laptop instead of on the flight controller. It then flies a model of our drone in the same arena as the ground robots, with the depth camera and the down camera.

**Where it runs:** Gazebo and PX4, in Ubuntu 24.04.

**It is done when:** It takes off, holds its place within 0.2 m, flies to a point and lands on the pad five times out of five.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [Gazebo with ros_gz](https://github.com/gazebosim/ros_gz) | The simulator and its bridge to ROS 2 | 1.0.25 | Apache-2.0 | Linux desktop, ROS 2 Jazzy | We add the robot model and the test world. Its values never enter the robot description. |
| [PX4](https://github.com/PX4/PX4-Autopilot) | The drone in simulation, with the real flight code | 1.18.0 | BSD-3-Clause | Linux desktop, CPU | No code changes. We load the drone's own settings when the simulator starts, because its defaults differ from the real drone's. |

## The mission

### One goal through the whole simulation

The gateways, the agents, the Executive and the app are the same programs that later run with the real robots. Only the robots are simulated. This is the first time all parts meet.

**Where it runs:** Hive desktop. It never runs at the same time as the real robots.

**It is done when:** One launch command starts all three robots in the six-box arena, and the same gateway, agent and Executive code that will face the real robots runs against them.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [rosbot_ros](https://github.com/husarion/rosbot_ros) | The rover with arm in simulation | 1.3.1, branch `jazzy` | Apache-2.0 | CPU only, on the Hive desktop | None. It is read, never run on a Hive robot. |
| [Gazebo with ros_gz](https://github.com/gazebosim/ros_gz) | The simulator and its bridge to ROS 2 | 1.0.25 | Apache-2.0 | Linux desktop, ROS 2 Jazzy | We add the robot model and the test world. Its values never enter the robot description. |
| [diff_drive_controller](https://github.com/ros-controls/ros2_controllers) | The mule's four-wheel drive controller | 4.43.1 | Apache-2.0 | Linux desktop, ROS 2 Jazzy | Settings only: two left and two right wheels, speed limits, and a command timeout of 0.5 s. |
| [gz_ros2_control](https://github.com/ros-controls/gz_ros2_control) | Simulated motors, so the same controllers run in the twin | 1.2.20 | Apache-2.0 | Linux desktop, ROS 2 Jazzy | Nothing in its code. The robot model loads its plug-in when the simulation switch is on. |
| [PX4](https://github.com/PX4/PX4-Autopilot) | The drone in simulation, with the real flight code | 1.18.0 | BSD-3-Clause | Linux desktop, CPU | No code changes. We load the drone's own settings when the simulator starts, because its defaults differ from the real drone's. |
