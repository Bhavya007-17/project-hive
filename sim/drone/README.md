# The drone in the simulation

A test bench for the drone's bridge and brain: our drone in Gazebo Harmonic, flown by the real PX4 code. The model is [`robots/drone/drone_description`](../../robots/drone/drone_description/), the same file as for the real drone.

Nothing in this folder looks for boxes or knows where they stand. The drone gets a marked area, which may be the whole floor. Finding the boxes in it is the work of its brain.

## Before the first start

1. Build PX4 v1.18.0 as the [setup guide](https://bhavya007-17.github.io/project-hive/#setup) says under PX4. When it is not in `~/PX4-Autopilot`, set `PX4_DIR` to its folder.
2. Install MAVSDK in an environment that also sees ROS: `python3 -m venv --system-site-packages ~/hive-mavsdk && ~/hive-mavsdk/bin/pip install mavsdk==4.7.0`.
3. Build the packages with `tools/test-ros.sh hive_sim_drone`.

## Start

```
ros2 launch hive_sim_drone flight.launch.py seed:=1 gui:=false
```

This builds the room, puts the drone on its taped spot and starts PX4. It is ready when PX4 prints `Startup script returned successfully`. `seed` picks where the boxes stand.

To see that everything works, run this in a second terminal with `ROS_DOMAIN_ID=13` and the MAVSDK environment: `ros2 run hive_sim_drone hover_flight`. The drone goes up to 2.25 m, hovers for 20 s, flies 1 m to the side and back, and lands where it started. The flight prints `LANDED` and ends with exit code 0 only when PX4's own position confirms it. On any error the drone lands where it is.

`drone.launch.py` puts the drone into a room that is already running. Both take `domain` (default `13`) and `px4` (folder of the built PX4). With `gui:=true`, the default, Gazebo opens a window.

## Plug in your bridge or brain

- **Flying:** listen for MAVLink on UDP port 14540 (in MAVSDK: `udpin://0.0.0.0:14540`). On the real drone it is 14550, where mavlink-router passes the messages on. Only one program can listen at a time, so not together with `hover_flight`.
- **Pictures and the drone's data:** ROS domain 13. The names, types and rates are the rows `/drone_01/...` in [`contracts/gateway/topics.json`](../../contracts/gateway/topics.json). The gateway on the desktop makes `/drone_01/odometry` and `/drone_01/tf` from MAVLink, so they are missing here.
- **Time:** use the simulator's clock (`use_sim_time`, topic `/clock`). The simulation can run slower than real time.
- **Example:** [`hive_sim_drone/flight.py`](hive_sim_drone/flight.py) takes off, flies to a point in the room, turns to a yaw, waits and lands, all in Offboard mode. The tests fly with it.
- **Looking around:** the drone turns and looks with its front camera, which points 30° down. From above it checks with the down camera.

## How it flies

- PX4 has no GPS and no compass. It gets its position from Gazebo's odometry plug-in, which stands in for the tracking with the front camera.
- `config/px4_flight.yaml` holds the settings of the real drone from `site/notes/drone.md`, `config/px4_simulation.yaml` those for the simulation only.
- PX4 calls its position valid too early: after some starts its height sags by up to 0.2 m for 3 to 4 s. The script waits until the position has stood still for 3 s, then takes its start place.
- For the landing it flies back over the start place by this position. It does not look for a mark on the floor.
- Offboard mode comes before arming. Hold and Return are never used, the way out is always Land.
- It turns with at most 0.5 rad/s. That is a guess, no limit for turning is written down yet.

## What the simulation cannot show

- **How well a camera sees.** The pictures have no blur, no noise and no real light. That something red shows here says nothing about the real drone.
- **A level down camera.** The gimbal keeps the real one level. Here the camera is fixed to the body, so its picture tilts with the drone. Measured by `test_points.py`: under 0.1° in hover, 0.5° at a steady 0.8 m/s, at most 3.8° while it speeds up or brakes. From 2.25 m up, 3.8° moves the view by 0.14 m on the floor.
- **Errors of the tracking.** The position comes from Gazebo and is better than the one the front camera will give.
- **The radio.** There is no Wi-Fi and no pilot's remote control.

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
| `test_pictures.py` | With the red box ahead there is a red patch in the front picture, above the box one in the middle of the down picture, and none when the drone looks away |
| `test_hover.py` | The hover flight: height for 20 s, side step and landing |
| `test_landings.py` | Five flights that leave the start and land there again, 5 out of 5 |
| `test_points.py` | A flight to the corners and the middle of the floor, a full turn on the spot, landing: speed, distance to the walls, yaw, tilt, silence of PX4, its own estimate against the true place |

The last three read the drone's true place from Gazebo (`truth.py`) and judge it with the scorer of `hive_sim_bringup`, so that package must be built too. No flight script gets a true place. In all other checks, height and landing are the drone's own estimate.
