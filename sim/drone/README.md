# The drone in the simulation

Our drone in Gazebo Harmonic, flown by the real PX4 code, and two practice flights over MAVLink. The model is [`robots/drone/drone_description`](../../robots/drone/drone_description/), the same file as for the real drone.

## Before the first start

1. Build PX4 v1.18.0 as the [setup guide](https://bhavya007-17.github.io/project-hive/#setup/px4) says. When it is not in `~/PX4-Autopilot`, set `PX4_DIR` to its folder.
2. Install MAVSDK in an environment that also sees ROS: `python3 -m venv --system-site-packages ~/hive-mavsdk && ~/hive-mavsdk/bin/pip install mavsdk==4.7.0`.
3. Build the packages with `tools/test-ros.sh hive_sim_drone`.

## Start

```
ros2 launch hive_sim_drone flight.launch.py seed:=1 gui:=false
```

This builds the room, puts the drone on its taped spot and starts PX4. It is ready when PX4 prints `Startup script returned successfully`. Then, in a second terminal with `ROS_DOMAIN_ID=13` and the MAVSDK environment:

| Command | What must happen |
|---|---|
| `ros2 run hive_sim_drone hover_flight` | Up to 2.25 m, 20 s of hover, 1 m to the side, back, landing where it started |
| `ros2 run hive_sim_drone search_flight` | Flies two lanes over the boxes at 2.25 m and lands where it started |

A flight prints `LANDED` and ends with exit code 0 only when PX4's own position confirms the result. On any error the drone lands where it is.

`drone.launch.py` puts the drone into a room that is already running. Both take `domain` (default `13`) and `px4` (folder of the built PX4). With `gui:=true`, the default, Gazebo opens a window.

## How it flies

- PX4 has no GPS and no compass. It gets its position from Gazebo's odometry plug-in, which stands in for the tracking with the front camera.
- `config/px4_flight.yaml` holds the settings of the real drone from `site/notes/drone.md`, `config/px4_simulation.yaml` those for the simulation only.
- PX4 calls its position valid too early: after some starts its height sags by up to 0.2 m for 3 to 4 s. The script waits until the position has stood still for 3 s, then takes its start place.
- For the landing it flies back over the start place by this position. It does not look for a mark on the floor.
- Offboard mode comes before arming. Hold and Return are never used, the way out is always Land.

## Tests

`tools/test-ros.sh hive_sim_drone` needs neither PX4 nor MAVSDK. It must end with `0 errors, 0 failures`. `test_topics.py` starts the drone in the room (ROS domain 96) and compares its topics with `contracts/gateway/topics.json`.

The checks in `px4_tests` need PX4 and MAVSDK, so GitHub does not run them. They use ROS domain 95:

```
python -m pytest -s -p no:launch_testing_ros_pytest_entrypoint sim/drone/px4_tests/test_no_gps.py
```

| File | What it measures |
|---|---|
| `test_no_gps.py` | Our settings are in PX4, and nothing comes from GPS or compass |
| `test_mavlink.py` | The MAVLink rows of the list, both ways |
| `test_silent_px4.py` | A flight in which PX4 stops reporting its place, or that lands somewhere else, ends in an error, never in a good result |
| `test_topics_in_flight.py` | The ROS rows of the list while the drone flies |
| `test_other_rooms.py` | The search flight in the rooms 2 and 3 stays inside and lands where it started, by the drone's own estimate |
| `test_hover.py` | The hover flight: height for 20 s, side step and landing |
| `test_landings.py` | Five flights that leave the start and land there again, 5 out of 5 |
| `test_search.py` | The search flight: every box was in the down camera's view, speed, distance to the walls, landing |

The last three read the drone's true place from Gazebo (`truth.py`) and judge it with the scorer of `hive_sim_bringup`, so that package must be built too. No flight script gets a true place. In all other checks, height and landing are the drone's own estimate.
