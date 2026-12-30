# Rover practice

Single abilities of the rover in Gazebo, each on its own: drive, pick a box, drive up to a box that it sees, set a held box on a mule. They are helpers for tests and measurements, not the rover's brain. No program here runs several of them as a mission, and none knows a place in the room.

`ros2 launch hive_sim_rover bench.launch.py` opens the bench: the rover alone in a small world with one red box and a block as high as the mule's deck. `gui:=false` runs it without a window. `x:=-3.0 y:=-3.0` starts on free floor: at the usual place the box and the block are so near that the obstacle stop keeps the rover from driving. The block stands before the rover like the mule's deck, the box to its right.

## The box falls when the rover drives

While the rover holds the box and drives, forward, backward or turning on the spot, the grip helper lets the box go. It says `DROPPED` in its log, and the box falls to the floor and lies there. The jaws hold it again only after they have opened and gripped it anew. While the rover stands, it keeps the box, also when the arm moves.

**This is a rule that Bhavya set, not a measurement of a real grip.** "Drives" means faster than the margins `M-still` (0.005 m/s) and `M-still-yaw` (0.017 rad/s) of `contracts/executive/lists.json`, by Gazebo's true place of the rover. No robot program is told this rule. It learns it like on a real robot: the jaws no longer hold anything.

- The simulated jaws have nearly no friction, so only the grip helper holds a box. With the friction of rubber on cardboard the box stayed between the closed jaws after the helper had let it go.
- When arm and box reach out in front, the obstacle stop sees them and lets the rover drive only backward. So the box does not fall then on a command to drive ahead or to turn: the rover just does not move.

## Programs

- `hive_sim_rover/rover.py` drives the rover and moves arm and gripper over the same topics and actions as on the real robot. `Rover(sim=True)` counts time with the simulator's `/clock` and ends with an error when this clock stands still, `Rover(sim=False)` is for the real rover: it takes stamps from the wall clock and measures how long it drives and waits with a clock that never jumps. It has not run on the real rover yet.
- The wheels start locked. `Rover.re_arm()` opens them as a person would, with speed zero and the service `hardware/e_stop_reset`. No program here calls it on its own: `drive` just does not move a locked rover, and `follow` ends with an error.
- `hive_sim_rover/planned_arm.py` lets MoveIt plan each arm motion as a whole and then runs exactly this path, at a tenth of the speed that the arm's maker allows. The longest path takes about 9 s (worked out). `arm.path_time` in the contracts allows 0.5 s, so that silence stops the arm. These programs do not keep that: when one of them dies, the arm ends the path it is on.
- `hive_sim_rover/picker.py` lifts a box off the floor and sets a held box on a deck. The jaws are level and point away from the arm. They come down around the box in small steps, because the arm cannot come level from behind: the rover's own body is in the way. It refuses a box when no side of it looks toward the arm within 0.035 rad: the jaws do not turn it square, and at 0.04 rad they stopped 128.1 mm apart (measured in the simulation), while 128 mm is the most that counts as held. It knows only the given places and what the jaws tell. A box counts as held when something stopped the closing jaws (the stall in the gripper's answer) and they stand as far apart as a box is wide, 124 to 128 mm. The force is not asked, because the maker's driver of the real gripper does not send it. When they close on nothing it ends with an error.
- `ros2 run hive_sim_rover pick_box --box X_M Y_M YAW_RAD` lifts the box at this place, as seen from the rover, and holds it up. Without `--box` it takes the place of the box on the bench. It needs the bench, or `rover.launch.py`, `arm_planner.launch.py` and the grip helper, and is for the simulation only.
- `hive_sim_rover/route.py` and `loader.py` drive up to a box that the rover sees: to a place 0.75 m straight before the side that faces the rover best, then up to it. They do not look for a way around other things. `loader.py` also sets a held box on the deck of a mule that stands 50 to 95 mm before the rover. They end with an error when the jaws no longer hold the box, or when the box is not seen where it belongs.
- `hive_sim_rover/arm_geometry.py` works out the joints for a reach and a height of the grip point, with level jaws. On the floor the arm reaches a box from 0.363 m on, counted from its first axis. It could go up to 0.431 m, but `arm.reach` in the contracts allows 0.42 m, and everything beyond is refused. To the right it reaches the floor up to about 50 degrees, beyond that its forearm would hit the rover, and to the left up to about 30 degrees, beyond that the LiDAR is in the way (both worked out from the model).

## The grip helper

`hive_sim_rover/grip_helper.py` exists only in the simulation, because Gazebo cannot judge a grip. It is the only program near the rover that reads Gazebo's true places.

- It holds whichever of the six boxes is there. A rover that takes a gray box by mistake has a gray box in its jaws. Only the red one is told on `seen/box`.
- It holds the box where it is, but only when the jaws' controller has ended the grip and the box really is between the closed jaws. It never pulls a box in.
- It stands in for the wrist camera: it sends where the red box and the front edge of the mule's deck are, on `seen/box` and `seen/deck`, only as seen from the rover and only within 1 m, never a place in the room. After a drive the odometry is off by more than the 6.5 mm that are free on each side of the box, so lining up and loading need these two places. The simulation proves nothing about seeing.

## Tests

`tools/test-ros.sh hive_sim_rover`

They start Gazebo without a window, one simulation at a time. The places come from the test. Every file has a ROS domain of its own:

| Domain | Test |
|---|---|
| 74 | the box falls when the rover drives, stays when it stands, and can be picked up again |
| 76 | where box and deck are seen |
| 77 | the topics against `contracts/gateway/topics.json` |
| 78 | driving and gripper |
| 79 | set a held box on a mule that the test puts before the rover: a gray one taken by mistake, and the red one from five random places |
| 80 | position filter |
| 88 | drive up to a box and pick it |
| 89 | sensors |
| 90 | pick a box in reach at five random places, and set it on the block |
| 91 | planned arm |
| 92 | obstacle stop |
| 93 | what happens without Gazebo |
| 101 | locked wheels: the rover does not drive, and the arm holds its box |

The way of a command without Gazebo is tested in `robots/rover/rover_bringup/test/test_command_way.py`, domain 94.
