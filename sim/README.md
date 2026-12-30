# Simulation twin

The arena and the three robots in Gazebo Harmonic with ROS 2 Jazzy. The twin runs the same Hive code and the same robot settings as the real robots. It tests logic, links and stops. It proves nothing about seeing, gripping or Wi-Fi.

| Folder | What is in it |
|---|---|
| `bringup/` | The one command that starts the room and all three robots, and the scorer |
| `arena/` | The room with home base, the landing pad, one red and five gray boxes in a random scatter. The topic check for all robots |
| `drone/` | PX4 in simulation with the depth camera and the down camera, the hover flight and the search flight |
| `rover/` | A bench for the rover with arm, gripper, LiDAR and wrist camera |

- **Starts from:** [rosbot_ros](https://github.com/husarion/rosbot_ros) 1.3.1, branch `jazzy`, for the rover with arm (Apache-2.0), [PX4](https://github.com/PX4/PX4-Autopilot) 1.18.0 with its Gazebo models for the drone (BSD-3-Clause), [`gz_ros2_control`](https://github.com/ros-controls/gz_ros2_control) for the wheels (Apache-2.0).
- **Robot models** live in [`../robots/`](../robots/), so the twin and the real robot share one model.
- **Topic names** are those of the real robots. Each simulated robot runs in the ROS domain of the real one.

## Before the first start

1. Install ROS 2, Gazebo and PX4 v1.18.0 as the [setup guide](../docs/setup.md) says. Also install `ros-jazzy-laser-filters`, `ros-jazzy-pcl-ros`, `ros-jazzy-depth-image-proc` and, for the tests, `liburdfdom-tools`: `tools/setup-ros.sh` does not install them yet.
2. Set `PX4_DIR` to the folder of the built PX4. Without it the programs look in `~/PX4-Autopilot`.
3. In WSL run this line in every terminal before anything else, otherwise the robots appear and never move:

```
export ROS_AUTOMATIC_DISCOVERY_RANGE=SYSTEM_DEFAULT FASTDDS_BUILTIN_TRANSPORTS=SHM
```

After a start in WSL some programs never hear the others, for example the wheels of the mule never get ready? Look at Ubuntu's clock: `journalctl -b -u systemd-resolved | grep -c "Clock change"`. On the laptop this was built on, the clock was set forward by 2.9 s about every 35 s, and Fast DDS then throws away the shared memory through which the programs find each other. When that happened 1.4 to 1.7 s after the start, the robots were cut off from each other in 3 of 4 tries; from 1.8 s on it did no harm, in 4 of 4. Stop everything and start again.

## Start

```
tools/test-ros.sh hive_sim_bringup
source ~/.cache/hive-build/install/setup.bash
ros2 launch hive_sim_bringup everything.launch.py
```

The first line builds the packages and tests them. With `gui:=false` the last one starts without a window. [`bringup/README.md`](bringup/README.md) has the other settings, what must happen, and what has not been run yet.

## Rules

- The boxes never stand in a grid. Centers are at least 0.65 m apart and at least 0.5 m from walls.
- A gray camera must not be able to tell the red box from a gray one. Red and gray have the same brightness.
- The simulation and the real robots never run at the same time on the Hive desktop.
- Only the grip helper, the scorer and the tests may read the true positions of the simulator. The one exception is the odometry plug-in of the drone, which stands in for its tracking camera.

## Test

`tools/test-ros.sh` builds and tests everything. Each folder's README says what its tests show and what they leave open.

- Run one test at a time on a computer. The tests use fixed ROS domains, so two runs at once hear each other's robots and fail.
- The tests need the computer for themselves. On a busy one the simulation runs slower than real time, and a flight or a drive can miss its time limit.
