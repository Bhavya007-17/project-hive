# Simulation

A test bench for the robots in Gazebo until the real ones are built. It is only the room, the robots and physics: nothing here knows a mission. Plug in your program and it finds the same topics as on the real robots, with the same robot settings.

- Who: Bhavya D., [Simulations](https://bhavya007-17.github.io/project-hive/#tasks/s9)
- Flowchart: [Simulation](https://bhavya007-17.github.io/project-hive/#software/twin)
- Start it: `ros2 launch hive_sim_bringup everything.launch.py seed:=1`. What it needs first is in [`bringup`](bringup)
- Test: `tools/test-ros.sh`, one run at a time on a computer that does nothing else

## What you can plug in

Names, types and rates are in [topics.json](../contracts/gateway/topics.json), and tests hold every robot against it. All names begin with the robot's name, for example `/rover_01/autonomous/cmd_vel`.

| Robot | ROS domain | It sends | It takes |
|---|---|---|---|
| Rover | 11 | `odometry/filtered`, `diff_drive_controller/odom`, `joint_states`, `tf`, `unilidar/cloud`, `unilidar/imu`, `wrist/image_raw/compressed`, `collision_monitor_state` | `autonomous/cmd_vel`, the actions `arm_controller/follow_joint_trajectory` and `gripper_controller/gripper_cmd` |
| Mule | 12 | `odometry/filtered`, `diff_drive_controller/odom`, `joint_states`, `tf`, `scan`, `imu/data`, `collision_monitor_state` | `autonomous/cmd_vel` |
| Drone | 13 | `front/color/image_raw/compressed`, `front/depth/image_rect_raw/compressedDepth`, `down/image_raw/compressed`, each camera's `camera_info` | flies by MAVLink, see [`drone`](drone) |

- Send `autonomous/cmd_vel` 20 times a second. When it stops, the wheels stop. An obstacle in front stops them too
- Not there: the topics of the wheel boards (`hardware/...`, `base/state`)
- To test one ability alone, put a box, a robot or an obstacle where you need it with `set_pose` in `hive_sim_arena/simulation.py`. [`rover/test`](rover/test) has examples

## Where the boxes may be

Anywhere on the floor, another place for each seed number. No program of a robot gets the places of the boxes or of the walls, nor the size of the room. The robots find both with their own sensors. Only the tests, the scorer and the grip helper may read `rooms.py` in `hive_sim_arena` or the simulator's true places. The launch files take from `rooms.py` only where each robot starts and the name of the world.

## What it cannot show

- How well a camera sees, a gripper grips or Wi-Fi works. Test these on the real robots
- Box, deck and floor are plain faces without a pattern. The gray wrist camera shows edges at most, and nothing to measure a distance by
- Red and gray have the same brightness, so a gray camera can't tell them apart
- A box in the rover's jaws falls when the rover drives. That is a rule Bhavya set, not a measurement of a grip, see [`rover`](rover)

## Rules

- Topic names and ROS domains are those of the real robots, so never run it on the Hive computer together with them
- No program here may run a mission, or know the place of a box or a wall or where robots meet. The agents work that out
