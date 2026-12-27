# The drone in the simulation

Our drone in Gazebo Harmonic, flown by the real PX4 code, and two practice flights over MAVLink. The model is [`robots/drone/drone_description`](../../robots/drone/drone_description/), the same file as for the real drone.

## Before the first start

1. Build PX4 v1.18.0 once: `git clone --recursive -b v1.18.0 https://github.com/PX4/PX4-Autopilot && cd PX4-Autopilot && make px4_sitl`. When it is not in `~/PX4-Autopilot`, set `PX4_DIR` to its folder.
2. Install MAVSDK in an environment that also sees ROS: `python3 -m venv --system-site-packages ~/hive-mavsdk && ~/hive-mavsdk/bin/pip install mavsdk==4.7.0`.
3. Build the packages with `tools/test-ros.sh hive_sim_drone`.

## Start

```
ros2 launch hive_sim_drone flight.launch.py seed:=1 gui:=false
```

This builds the room, puts the drone on the pad and starts PX4. It is ready when PX4 prints `Startup script returned successfully`. Then, in a second terminal with `ROS_DOMAIN_ID=13` and the MAVSDK environment:

| Command | What must happen |
|---|---|
| `ros2 run hive_sim_drone hover_flight` | Up to 2.25 m, 20 s of hover, 1 m to the side and back, landing on the pad. Prints `LANDED` |
| `ros2 run hive_sim_drone search_flight` | Flies two lanes over the boxes at 2.25 m and lands on the pad. Prints `LANDED` |

A flight ends with exit code 0 only when the drone's own sensors confirmed the result. On any error the drone lands where it is.

`drone.launch.py` puts the drone into a room that is already running. Both take `domain` (default `13`) and `px4` (folder of the built PX4). With `gui:=true`, the default, Gazebo opens a window.

## How it flies

- PX4 has no GPS and no compass. It gets its position from Gazebo's odometry plug-in, which stands in for the tracking camera. `config/px4_flight.yaml` holds the settings of the real drone from `docs/notes/drone.md`, `config/px4_simulation.yaml` those for the simulation only.
- PX4 calls its position valid too early: after some starts its height sags by up to 0.2 m for 3 to 4 s. The script waits until the position has stood still for 3 s, then takes its start height.
- Offboard mode comes before arming. Hold and Return are never used, the way out is always Land.
- The pad is found in the picture of the down camera by its blue color. The colors fit the simulated light, not the real room.

## Tests

`tools/test-ros.sh hive_sim_drone` needs neither PX4 nor MAVSDK. It must end with `0 errors, 0 failures`. `test_topics.py` starts the drone in the room (ROS domain 96) and compares its topics with `contracts/gateway/topics.json`.

The checks in `px4_tests` need PX4 and MAVSDK, so GitHub does not run them. They use ROS domain 95:

```
python -m pytest -s -p no:launch_testing_ros_pytest_entrypoint sim/drone/px4_tests/test_no_gps.py
```

| File | What it measures |
|---|---|
| `test_no_gps.py` | Our settings are in PX4, and nothing comes from GPS or compass |
| `test_mavlink.py` | The MAVLink rows of the list, both ways, without the battery |
| `test_silent_px4.py` | A flight in which PX4 stops reporting its place ends in an error and a landing, never in a good result |
| `test_topics_in_flight.py` | The ROS rows of the list while the drone flies |
| `test_other_rooms.py` | The search flight in the rooms 2 and 3 stays inside and ends on the pad, by the drone's own estimate |
| `test_hover.py` | The hover flight: height for 20 s, side step and landing |
| `test_landings.py` | Five flights that come back beside the pad and land on it, 5 out of 5 |
| `test_search.py` | The search flight: every box was in the down camera's view, speed, distance to the walls, landing |

The last three read the drone's true place from Gazebo (`truth.py`) and judge it with the scorer of `hive_sim_bringup`, so that package must be built too. No flight script gets a true place. In all other checks, height and landing are the drone's own estimate.
