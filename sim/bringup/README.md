# Start and scorer of the simulation

## Start

1. Install ROS 2, Gazebo and PX4 v1.18.0 as the [setup guide](https://bhavya007-17.github.io/project-hive/#setup/ros) says, and also `ros-jazzy-laser-filters`, `ros-jazzy-pcl-ros`, `ros-jazzy-depth-image-proc` and, for the tests, `liburdfdom-tools`. `tools/setup-ros.sh` does not install these four yet.
2. Set `PX4_DIR` to the folder of the built PX4. Without it the programs look in `~/PX4-Autopilot`. When PX4 is missing or has another version, the start says so and starts nothing.
3. Build, then start the room, the mule, the rover with MoveIt and its grip helper, and the drone with PX4, with a window:

```
tools/test-ros.sh hive_sim_bringup
source ~/.cache/hive-build/install/setup.bash
ros2 launch hive_sim_bringup everything.launch.py
```

In WSL run this line in every terminal first, otherwise the robots appear and never move:

```
export ROS_AUTOMATIC_DISCOVERY_RANGE=SYSTEM_DEFAULT FASTDDS_BUILTIN_TRANSPORTS=SHM
```

After a start in WSL some programs never hear the others, for example the wheels of the mule never get ready? Look at Ubuntu's clock: `journalctl -b -u systemd-resolved | grep -c "Clock change"`. On the laptop this was built on, the clock was set forward by 2.9 s about every 35 s, and Fast DDS then throws away the shared memory through which the programs find each other. When that happened 1.4 to 1.7 s after the start, the robots were cut off from each other in 3 of 4 tries; from 1.8 s on it did no harm, in 4 of 4. Stop everything and start again.

| Argument | Meaning | Default |
|---|---|---|
| `seed` | number of the room | `1` |
| `gui` | `false`: without a window | `true` |
| `rover_domain` | ROS domain of the rover, of the Gazebo server and of all controllers | `11` |
| `mule_domain` | ROS domain of the mule | `12` |
| `drone_domain` | ROS domain of the drone | `13` |
| `px4` | folder of the built PX4 | `PX4_DIR` |

Run on one laptop with software rendering (`LIBGL_ALWAYS_SOFTWARE=1`), once without and once with a window: after 16 s and 11 s all three robots send their topics, they stand at their start places and do not move, and each ROS domain has one clock. The simulation runs at 0.84 of real time without a window and at 0.79 with one, nothing moving. Not run: with the graphics card.

What should happen: mule and rover stand side by side in the home square, the mule at the right, and the drone on its blue pad. Nothing moves until a command comes. Each robot has its topics in its own domain, for example `ROS_DOMAIN_ID=12 ros2 topic list`. The rover's domain also shows the topics of the mule's controllers, because Gazebo runs the controllers of both robots in one program.

## Scripted run

```
ros2 run hive_sim_bringup scripted_run
```

The whole demo without an agent, in a second terminal while `everything.launch.py` runs. The drone's flight needs the MAVSDK environment from [`sim/drone`](../drone/) in that terminal. It starts one program after the other, each in the ROS domain of its robot: `search_flight` (drone), `fetch_box` (rover), `mule_to_rover` (mule), `load_box` (rover), `mule_home` (mule). After the flight and at the end the scorer looks at the true places. `fetch_box` gets the rough place of the red box from the written room, so give `--seed` the same number as `everything.launch.py`. The drone's flight finds nothing here, finding the box is the part of world memory. The first program that fails ends the run. Exit code 0 means that the drone landed on its pad and the red box is in the home square, on the mule.

Run on one laptop, once per line. Each run ended with `DELIVERED: the red box is in the home square, on the mule`:

| Room | Window | Real time | Real-time factor |
|---|---|---|---|
| 11 | no | 263 s | 0.83 |
| 1 | yes, while the screen was recorded | 305 s | 0.68 |
| 1, with an earlier version of the programs | no | 230 s | 0.91 |

The robots move one after the other, and the rover gets the rough place of the red box from the written room, not from the flight. The grip helper holds the box and tells the rover where box and deck are. So these runs prove nothing about finding, seeing or gripping the box. Not run: the other rooms as they are now.

An earlier run with the window failed: `load_box` said `no mule in sight` although the mule stood 50 mm beside the rover. The likely cause, not proven for that run: while the program waited for MoveIt, its clock stood still, and then it jumped over the whole look. The programs now hear the clock while they wait.

## Scorer

`hive_sim_bringup.scorer` says whether the red box is delivered. `score(track)` takes the true positions of at least the last second and returns four checks. The box is delivered when all four are ok:

| Check | Rule |
|---|---|
| Box in the home square | the middle of the box is inside |
| Box on the mule's deck | gap at most 0.03 m, at least 90 % of the box over the deck, box and mule tilted by at most 0.1 rad (our guess) |
| Box stands still, mule stands still | below 0.005 m/s and 0.017 rad/s for the last 1.0 s |

`score_landing(track)` looks at the drone after a flight. It has landed on the pad when all three are ok:

| Check | Rule |
|---|---|
| Feet on the pad | all four feet are over the pad |
| Drone stands on the ground | at most 0.03 m higher or lower than on its feet, tilted by at most 0.1 rad (our guess) |
| Drone stands still | as above |

`score_hover(track, begin_s, end_s)` says whether the drone kept its height: at least 20 s, never more than 0.2 m from 2.25 m. `hover_flight` prints both times (`HOVER BEGIN`, `HOVER END`). The task has no limit for the way to the side, so the text only tells it.

- The rules are the checks `in_zone`, `on` and `still` of `contracts/executive/lists.json` with the start values of their margins. A test compares the numbers. The numbers of the hover are those of [the task](../TASK.md).
- The feet are stricter than the check `landed` in the shared list, which asks only for the middle of the drone inside the pad and an edge around it. The task says that the drone lands on the pad.
- Whether the drone saw the pad is not decided here. Its flight finds the pad in the camera picture.
- A missing position or a track that is too short is an error. So is a gap between two positions of more than 0.1 s in the second that shows that a thing stands still, or of more than 0.5 s in the hover (both our guess).
- A box may lie on any of its sides. Its tilt is the angle to the nearest side.
- The scorer uses the simulator's true positions. No robot program may read its output.

`hive_sim_arena.true_places` reads the positions from Gazebo. The rules have their own tests on made-up positions. `test/test_mule_trips.py`, the scripted run and the flight tests of [`sim/drone`](../drone/) use them on the places in Gazebo.

## Test

| Check | What it shows | State |
|---|---|---|
| `test/test_scorer.py` | the rules of the scorer on made-up positions | run |
| `test/test_launch_everything.py` | one Gazebo server, one clock per ROS domain, every robot in its own domain and at its own start place, with and without a window, and a clear error when PX4 is missing. Starts no program | run |
| `test/test_everything.py` | starts it without a window, in the ROS domains 85 to 87: all three robots stand at their start places, one clock and only its own topics in every domain, the grip helper runs. Needs PX4: without `PX4_DIR` it is skipped and says so | run |
| `test/test_scripted_run.py` | the order of the scripted run, each program in its domain, and when it says no. With stand-ins, starts no robot | run |
| `test/test_mule_trips.py` | the mule drives to the standing rover, the test sets the red box on its deck, the mule brings it home and the scorer finds it there. ROS domains 73 and 74 | run |

`tools/test-ros.sh hive_sim_bringup` runs them, and also the tests of the packages it builds on. Many of those start Gazebo. Without `PX4_DIR` the test of the whole start is skipped. It must end with `0 errors, 0 failures`.
