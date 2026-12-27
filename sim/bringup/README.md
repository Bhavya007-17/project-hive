# Start and scorer of the simulation

## Start

```
ros2 launch hive_sim_bringup everything.launch.py
```

One command for the room, the mule and the rover, with a window. In WSL run these two lines first in the same terminal, otherwise the robots appear and never move ([setup guide](../../docs/setup.md)):

```
export ROS_AUTOMATIC_DISCOVERY_RANGE=SYSTEM_DEFAULT
export FASTDDS_BUILTIN_TRANSPORTS=SHM
```

| Argument | Meaning | Default |
|---|---|---|
| `seed` | number of the room | `1` |
| `gui` | `false`: without a window | `true` |
| `rover_domain` | ROS domain of the rover, of the Gazebo server and of all controllers | `11` |
| `mule_domain` | ROS domain of the mule | `12` |

Written, not run: this launch file has not started a simulation in its present form. Its test only reads which programs it would start.

What should happen: mule and rover stand side by side in the home square, the mule at the right, and don't move until a command comes. Each robot has its topics in its own domain, for example `ROS_DOMAIN_ID=12 ros2 topic list`.

Not here yet: the drone and the grip helper.

## Scorer

`hive_sim_bringup.scorer` says whether the red box is delivered. `score(track)` takes the true positions of at least the last second and returns four checks. The box is delivered when all four are ok:

| Check | Rule |
|---|---|
| Box in the home square | the middle of the box is inside |
| Box on the mule's deck | gap at most 0.03 m, at least 90 % of the box over the deck |
| Box stands still, mule stands still | below 0.005 m/s and 0.017 rad/s for the last 1.0 s |

- The rules are the checks `in_zone`, `on` and `still` of `contracts/executive/lists.json` with the start values of their margins. A test compares the numbers.
- A missing position or a track that is too short is an error.
- The scorer uses the simulator's true positions. No robot program may read its output.

Not here yet: the program that reads the positions from Gazebo. The rules were tested on made-up positions only.

## Test

| Check | What it shows | State |
|---|---|---|
| `test/test_scorer.py` | the rules of the scorer on made-up positions | run |
| `test/test_launch_everything.py` | one Gazebo server, one clock per ROS domain, every robot in its own domain and at its own start place. Starts no program | run |

`tools/test-ros.sh hive_sim_bringup` runs them, and also the tests of the packages it builds on. Some of those start Gazebo, none of them the mule. It must end with `0 errors, 0 failures`.
