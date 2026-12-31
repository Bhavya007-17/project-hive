# Simulation

A test bench for the robots in Gazebo until the real ones are built. It is only the room, the robots and physics: nothing here knows a mission. Plug in your program and it finds the topics of the real robots, with the same robot settings.

- Who: Bhavya D., [Simulations](https://bhavya007-17.github.io/project-hive/#tasks/s9)
- Flowchart: [Simulation](https://bhavya007-17.github.io/project-hive/#software/twin)
- Test: `tools/test-ros.sh`, one run at a time on a computer that does nothing else

## Start

1. Install ROS 2 and Gazebo as the [setup guide](https://bhavya007-17.github.io/project-hive/#setup) says. The drone needs PX4 too, see [`bringup`](bringup).
2. Build. This only builds, `tools/test-ros.sh` also runs all tests, and that takes long:

```
source /opt/ros/jazzy/setup.bash
out=~/.cache/hive-build
colcon --log-base $out/log build --base-paths contracts/ros robots firmware desktop sim --build-base $out/build --install-base $out/install --packages-up-to hive_sim_bringup
```

3. In every terminal, first:

```
source ~/.cache/hive-build/install/setup.bash
```

In WSL also this line in every terminal, otherwise the robots appear and never move:

```
export ROS_AUTOMATIC_DISCOVERY_RANGE=SYSTEM_DEFAULT FASTDDS_BUILTIN_TRANSPORTS=SHM
```

With WSL's mirrored network `ros2 topic`, `ros2 node` and `ros2 param` hang at first: they look for a helper program on `127.0.0.1`, and there a closed port gives no answer. Add `--no-daemon --spin-time 5` to them.

4. All three robots: `ros2 launch hive_sim_bringup everything.launch.py seed:=1`. Without PX4 this starts nothing and says so.

Without the drone, or one robot alone: start the room, and then only what you need, each line in a terminal of its own.

| What | Command |
|---|---|
| Room, always first | `ros2 launch hive_sim_arena room.launch.py seed:=1` |
| Mule | `ros2 launch mule_bringup mule.launch.py sim:=true controller_domain:=11` |
| Rover | `ros2 launch rover_bringup rover.launch.py sim:=true` |
| MoveIt for the rover's arm | `ros2 launch rover_bringup arm_planner.launch.py sim:=true` |
| Grip helper, else the rover can hold no box | `ROS_DOMAIN_ID=11 ros2 run hive_sim_rover grip_helper --ros-args -p use_sim_time:=true` |

Without `sim:=true` these files start the programs of the real robot. To see whether the red box stands on the mule in the home square: `ros2 run hive_sim_bringup score`.

## The wheels start locked

Rover and mule have a stand-in for their wheel board, the program `wheel_board`. Like the real board it starts locked: the robot does not drive before a person re-arms it. Send no speed or speed zero, then:

```
ROS_DOMAIN_ID=11 ros2 service call /rover_01/hardware/e_stop_reset std_srvs/srv/Trigger
ROS_DOMAIN_ID=12 ros2 service call /mule_01/hardware/e_stop_reset std_srvs/srv/Trigger
```

The answer says why it is refused: the last speed command is not zero, the wheels are not still, or the button is pressed. Press the red button with `true` and let it go with `false`:

```
ROS_DOMAIN_ID=11 ros2 param set --no-daemon --spin-time 5 /rover_01/wheel_board button_pressed true
```

- The button and the service `hardware/e_stop_trigger` stop the wheels and lock them. Letting the button go unlocks nothing, only a new re-arm does
- **A stop does not stop the arm.** A path that runs goes on to its end, and a new one is accepted while the wheels are locked. The rover's own program has to cancel the goals of arm and jaws on a stop, see [rover.md](../site/notes/software/rover.md), and it does not exist yet. Arm and jaws that stand still keep holding. On the real rover the button also cuts the arm's power, and the arm sinks
- Nothing here keeps the rule that the base drives only with the arm folded. The obstacle stop fits the folded arm only
- `hardware/e_stop` is true while the wheels are locked. `base/state` says the cause: `start-up`, `e_stop_trigger` or `physical_stop`. The form of `base/state` is our guess, `contracts/` does not fix it yet
- It brakes with the ramp of the wheel controller, 1 m/s each second. It does not look for a silent computer, a blocked wheel, a wrong direction or an overspeed, as the real board does

## What you can plug in

Names, types, rates and delivery settings (best effort or reliable) are in [topics.json](../contracts/gateway/topics.json), and tests hold every robot against it. What is known to differ:

- The rover's `joint_states` and `diff_drive_controller/odom` and the mule's `scan` are sent reliable, the list says best effort. Their programs have no setting for it. The drone's `camera_info` topics and its depth picture are sent reliable too. Listen best effort, then you hear both
- `collision_monitor_state` comes only when the obstacle stop acts. The topic tests see only that it is there

All names begin with the robot's name, for example `/rover_01/autonomous/cmd_vel`.

| Robot | ROS domain | It sends | It takes |
|---|---|---|---|
| Rover | 11 | `odometry/filtered`, `diff_drive_controller/odom`, `joint_states`, `tf`, `unilidar/cloud`, `unilidar/imu`, `wrist/image_raw/compressed`, `wrist/camera_info`, `collision_monitor_state`, `hardware/e_stop`, `base/state` | `autonomous/cmd_vel`, the services `hardware/e_stop_trigger` and `hardware/e_stop_reset`, the actions `arm_controller/follow_joint_trajectory` and `gripper_controller/gripper_cmd` |
| Mule | 12 | `odometry/filtered`, `diff_drive_controller/odom`, `joint_states`, `tf`, `scan`, `imu/data`, `collision_monitor_state`, `hardware/e_stop`, `base/state` | `autonomous/cmd_vel`, the services `hardware/e_stop_trigger` and `hardware/e_stop_reset` |
| Drone | 13 | `front/color/image_raw/compressed`, `front/depth/image_rect_raw/compressedDepth`, `down/image_raw/compressed`, each camera's `camera_info` | flies by MAVLink, see [`drone`](drone) |

- Send `autonomous/cmd_vel` 20 times a second. When it stops, the wheels stop. An obstacle in front stops them too
- To test one ability alone, put a box, a robot or an obstacle where you need it with `set_pose` in `hive_sim_arena/simulation.py`. [`rover/test`](rover/test) has examples

## Only in the simulation

These do not exist on the real robots, so no program of a robot may count on them:

| Program | What it does |
|---|---|
| `grip_helper` in [`rover`](rover) | holds a box between the jaws, drops it when the rover drives, and sends `seen/box` and `seen/deck` in place of a program that looks at pictures. `grip/...` are its own topics to Gazebo |
| `wheel_board` in [`arena`](arena) | stands in for the wheel board of rover and mule, see above. `cmd_vel_checked` is its own topic, from the obstacle stop to it |
| `gray_picture` in `rover_bringup` | makes the gray wrist picture from a color one |
| `bridge` (rover), `gazebo_bridge`, `to_mule`, `from_mule` (mule), `clock_bridge` | carry Gazebo's sensors, its clock and the mule's topics to where the real robots have them |
| `drone_bridge`, `drone_pictures`, `drone_depth` | the same for the drone's cameras. PX4 runs on your computer in place of the flight controller, see [`drone`](drone) |
| `gimbal` in [`drone`](drone) | holds the drone's down camera level, in place of the Pico on the real gimbal |
| `pilot_radio` in [`drone`](drone) | stands in for the pilot's transmitter, with a switch to turn it off and a kill switch. See [the pilot's radio](drone/README.md#the-pilots-radio) |
| `hover_flight` | a test flight, see [`drone`](drone) |
| `make_room`, `score` | build the room, and say whether the red box is delivered |

`mule.py`, `rover.py`, `picker.py`, `loader.py`, `route.py` and `pick_box` are helpers for tests. They are not the brain of a robot.

## Where the boxes may be

Anywhere on the floor, another place for each seed number. No program of a robot gets the places of the boxes or of the walls, nor the size of the room. The robots find both with their own sensors. Only the tests, the scorer and the grip helper may read `rooms.py` in `hive_sim_arena` or the simulator's true places. The launch files take from `rooms.py` only where each robot starts and the name of the world.

## What it cannot show

- How well a camera sees, a gripper grips or Wi-Fi works. Test these on the real robots
- Box, deck and floor are plain faces without a pattern. The gray wrist camera shows edges at most, and nothing to measure a distance by
- Red and gray have the same brightness, so a gray camera can't tell them apart
- How far a heading drifts. The simulated motion sensors give the exact direction in `orientation`, the real ones do not. Use `odometry/filtered`: in the simulation it takes only the turning rate from them
- More than six boxes. The room has six, and the jaws can hold only boxes with those names
- A box in the rover's jaws falls when the rover drives. That is a rule Bhavya set, not a measurement of a grip, see [`rover`](rover)

## Rules

- Topic names and ROS domains are those of the real robots, so never run it on the Hive computer together with them
- No program here may run a mission, or know the place of a box or a wall or where robots meet. The agents work that out
