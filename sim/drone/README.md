# The drone in the simulation

A test bench for the drone's bridge and brain: our drone in Gazebo Harmonic, flown by the real PX4 code. The model is [`robots/drone/drone_description`](../../robots/drone/drone_description/), the same file as for the real drone.

Nothing in this folder looks for boxes or knows where they stand. Finding them is the work of the drone's brain, and it is told only to look in this room. It gets no corners, no size and no area to stay in, because it could be any room. It sees the walls with its front camera and the floor with its down camera, and works out from them where it is flying.

## Before the first start

1. Build PX4 v1.18.0 as the [setup guide](https://bhavya007-17.github.io/project-hive/#setup) says under PX4. When it is not in `~/PX4-Autopilot`, set `PX4_DIR` to its folder. PX4's Python packages bring `pymavlink`, which the pilot's radio needs.
2. Install MAVSDK in an environment that also sees ROS: `python3 -m venv --system-site-packages ~/hive-mavsdk && ~/hive-mavsdk/bin/pip install mavsdk==4.7.0`.
3. Build the packages with `tools/test-ros.sh hive_sim_drone`.

## Start

```
ros2 launch hive_sim_drone flight.launch.py seed:=1 gui:=false
```

This builds the room, puts the drone on its taped spot and starts PX4. It is ready when PX4 prints `Startup script returned successfully`. `seed` picks where the boxes stand.

To see that everything works, run this in a second terminal with `ROS_DOMAIN_ID=13` and the MAVSDK environment: `ros2 run hive_sim_drone hover_flight`. The drone goes up to 2.25 m, hovers for 20 s, flies 1 m to the side and back, and lands where it started. The flight prints `LANDED` and ends with exit code 0 only when PX4's own position confirms it. On any error the drone lands where it is.

`drone.launch.py` puts the drone into a room that is already running. Both take `domain` (default `13`) and `px4` (folder of the built PX4). With `gui:=true`, the default, Gazebo opens a window.

## The pilot's radio

`pilot_radio.py` starts with the drone and stands in for the pilot's transmitter: 8 channels, 20 times a second, sticks in the middle, all switches off. PX4 reports them as `RC_CHANNELS`. You are the pilot. In a second terminal with `ROS_DOMAIN_ID=13`:

```
ros2 param set --no-daemon /pilot_radio transmitter false
ros2 param set --no-daemon /pilot_radio kill_switch true
```

The first one switches the transmitter off: a drone in Offboard mode lands by itself. PX4 waits 0.5 s for that, but with sticks that nobody moves it counts from a message up to 0.35 s before the last one. The second one flips the kill switch: the motors stop at once and the drone falls. `transmitter true` and `kill_switch false` put them back. Without `--no-daemon` the command can hang in WSL.

PX4 v1.18.0 also arms in Offboard mode when there has never been a radio, and then it does not land for the missing one. So your program must check `RC_CHANNELS` itself and refuse to fly without it.

## Plug in your bridge or brain

- **Flying:** listen for MAVLink on UDP port 14540 (in MAVSDK: `udpin://0.0.0.0:14540`). On the real drone it is 14550, where mavlink-router passes the messages on. Only one program can listen at a time, so not together with `hover_flight`.
- **Pictures and the drone's data:** ROS domain 13. The names, types and rates are the rows `/drone_01/...` in [`contracts/gateway/topics.json`](../../contracts/gateway/topics.json). The gateway on the desktop makes `/drone_01/odometry` and `/drone_01/tf` from MAVLink, so here `/drone_01/odometry` is missing, and `/drone_01/tf` holds only the two joints of the gimbal.
- **Where the down camera is:** on the two joints of the gimbal. Their measured angles are in `/drone_01/joint_states` and in `/drone_01/tf`, both not yet in the list. `/drone_01/tf_static` has the rest.
- **Time:** use the simulator's clock (`use_sim_time`, topic `/clock`). The simulation can run slower than real time.
- **Example:** [`hive_sim_drone/flight.py`](hive_sim_drone/flight.py) takes off, flies to a point in the room, turns to a yaw, waits and lands, all in Offboard mode. The tests fly with it.
- **Looking around:** the drone turns and looks with its front camera, which points 30° down. From above it checks with the down camera.

## How it flies

- PX4 has no GPS and no compass. It gets its position from Gazebo's odometry plug-in, which stands in for the tracking with the front camera.
- `config/px4_flight.yaml` holds the settings of the real drone from `site/notes/drone.md`, `config/px4_simulation.yaml` those for the simulation only.
- PX4 calls its position valid too early: after some starts its height sags by up to 0.2 m for 3 to 4 s. The script waits until the position has stood still for 3 s, then takes its start place.
- For the landing it flies back over the start place by this position. It does not look for a mark on the floor.
- Offboard mode comes before arming. Hold and Return are never used, the way out is always Land.
- It flies at most 0.8 m/s to the side and climbs with at most 0.4 m/s. The goal that it follows moves at 0.68 and 0.34 m/s, because the drone gets about 15 % faster than the goal while it catches up. A bridge that moves its goal at 0.8 m/s flies at 0.92 m/s. After arming, the goal climbs only once the drone has left the floor: the motors take time to speed up, and a goal that runs ahead makes the drone climb at 0.46 m/s.
- It turns with at most 0.5 rad/s. That is a guess, no limit for turning is written down yet.

## What the simulation cannot show

- **How well a camera sees.** The pictures have no blur, no noise and no real light. That something red shows here says nothing about the real drone.
- **How level the real gimbal keeps the down camera.** Here a small program (`gimbal.py`) stands in for the Pico. It knows the body's tilt without an error, and the motors are as fast as we guess. So the camera stays within 0.1° of level while the drone tilts by up to 3.2° (measured by `test_points.py`). The real one may be worse.
- **Errors of the tracking.** The position comes from Gazebo and is better than the one the front camera will give.
- **Wi-Fi and a weak radio.** There is no Wi-Fi. The pilot's radio is a small program (`pilot_radio.py`) that is either on or off.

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
| `test_landings.py` | Five flights that hover for 20 s, leave the start and land there again, 5 out of 5 |
| `test_points.py` | A flight to the corners and the middle of the floor, a full turn on the spot, landing: speed, distance to the walls, yaw, tilt of the drone and of its down camera, silence of PX4, its own estimate against the true place |
| `test_lost_links.py` | Targets, ground station or tracking lost in the air: PX4 comes down by itself, and how soon |
| `test_pilot_switches.py` | Transmitter off in the air: PX4 lands by itself, and how soon. Kill switch in low flight: the motors stop |

All from `test_hover.py` on read the drone's true place from Gazebo (`truth.py`) and judge it with the scorer of `hive_sim_bringup`, so that package must be built too. No flight script gets a true place. The tests also know where the walls really are, because they have to check the flight. No program of the drone is told. In all other checks, height and landing are the drone's own estimate.
