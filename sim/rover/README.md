# Rover practice

The rover in Gazebo, alone in a small world with one red box and a block as high as the mule's deck.

- `ros2 launch hive_sim_rover bench.launch.py` opens it with a window, `gui:=false` without one. `x:=-3.0 y:=-3.0` starts on free floor: at the usual place the box and the block are so near that the obstacle stop keeps the rover from driving.
- `hive_sim_rover/rover.py` drives the rover and moves arm and gripper over the same topics and actions as on the real robot. `Rover(sim=True)` counts time with the simulator's `/clock` and ends with an error when this clock stands still, `Rover(sim=False)` is for the real rover: it takes stamps from the wall clock and measures how long it drives and waits with a clock that never jumps. It has not run on the real rover yet. The three scripts below, `pick_box`, `fetch_box` and `load_box`, are for the simulation only and always use `Rover(sim=True)`.
- `hive_sim_rover/route.py` drives from the start to the red box and to the handoff place, by `odometry/filtered` alone, and works out the last part up to the box from where the box is seen.
- `hive_sim_rover/planned_arm.py` lets MoveIt plan each arm motion, checks the whole path and then runs exactly this path.
- `ros2 run hive_sim_rover pick_box` lifts the box and sets it on the block (`hive_sim_rover/picker.py`). The script knows only the given places and what the jaws feel. When they close on nothing it ends with an error.
- `hive_sim_rover/grip_helper.py` exists only in the simulation, because Gazebo cannot judge a grip. It reads Gazebo's true places and holds the box where it is, but only when the jaws' controller has ended the grip and the box really is between the closed jaws. It never pulls a box in, and no other program of the rover reads true places.
- The grip helper also stands in for the wrist camera: it sends where the red box and the front edge of the mule's deck are, on `seen/box` and `seen/deck`. After the drive the odometry is off by more than the 10 mm that are free on each side of the box, so the scripts need these two places: the box for the last part up to it, the deck for loading. They are the only true places that a script of the rover gets, only as seen from the rover and only within 1 m, never a place in the room. The simulation proves nothing about seeing.
- `ros2 run hive_sim_rover fetch_box --box X_M Y_M` drives in the demo room to the red box, whose rough place in the room is given, picks it and brings it to the agreed handoff place. The rover is there first and does not look for a mule: the mule comes afterwards with `ros2 run hive_sim_arena mule_to_rover` and measures the gap itself. Then `ros2 run hive_sim_rover load_box` sets the box on its deck (`hive_sim_rover/loader.py`). The two scripts of the rover need `rover.launch.py`, `arm_planner.launch.py` and the grip helper. They end with an error when the jaws no longer hold the box, or when the box is not seen where it belongs.
- `hive_sim_rover/arm_geometry.py` works out the joints for a reach and a height. It refuses a reach over 411 mm and an elbow outside 97 to 150 degrees.

## Tests

`tools/test-ros.sh hive_sim_rover`

They start Gazebo without a window, one simulation at a time. They use the ROS domains 88 to 94: 88 driving and gripper, then the drive through the demo room, then the box from its place onto the mule that comes for it, 89 sensors, 90 picking, 91 planned arm, 92 obstacle stop and position filter, 93 what happens without Gazebo, then the topics against `contracts/gateway/topics.json`. The way of a command without Gazebo is tested in `robots/rover/rover_bringup/test/test_command_way.py`, domain 94.
