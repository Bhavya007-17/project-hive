# Bridge to the drone

Write the program that flies the drone for Hive: it checks each command, keeps the drone inside the limits and stops it safely.

Bhavya assigned this to Thomas B. The same page with check boxes is on the website: https://bhavya007-17.github.io/project-hive/#tasks/s7

## Steps

1. **Connect:** Get PX4 flying in the simulator, then connect to it from Python.
   - Do steps 1, 5, 6 and 7 of the setup guide, about 20 GB of disk. On Windows, do it all inside Ubuntu (WSL)
   - The package is already in `desktop/gateway/drone`. Check it with `uv run pytest desktop/gateway/drone`
   - Use `mavsdk` 4.7.0. Guides with `from mavsdk import System` are for the old version and won't work
   - Start it with `Configuration.create_manual(245, 190, True)`, so our heartbeat goes out from the first second
   - Print height, flight mode and battery to see that it works
2. **Show the state:** Serve what you know about the drone as a live stream the app can read.
   - Build it with FastAPI on port 8813, as server-sent events named `state`
   - Fill in the page `gateway_state`. The example `gateway_state--drone.json` shows a full one
   - PX4 counts right and down as positive, our pages left and up. Flip y, z and the heading in one single place
   - Leave out what you don't know. In the simulator the clock state is `sim`
3. **Check before flight:** Read the drone's safety settings and refuse to fly if one is wrong.
   - Compare with the settings under Numbers and name each one that's off. Only read, never write a setting
   - Also refuse when a fence is loaded, the pilot's radio is bad or the kill switch is on
   - Load a setting at start: `PX4_PARAM_NAV_DLL_ACT=3 make px4_sitl gz_x500_vision`. It stays after a restart
   - The simulator has no pilot radio. Let a test script play it with `RC_CHANNELS_OVERRIDE`, 20 times a second
   - PX4 ignores that radio until you load the radio channels under Numbers. Keep the sticks in the middle
4. **Fly:** Take off, go to a point, hold and land with position targets.
   - Send targets from your own loop with `MavlinkDirect`. The Offboard plugin repeats old targets by itself
   - Start the targets first, then switch to Offboard (the mode where PX4 follows us), then arm and climb
   - To hold, keep sending the present position. Never use PX4's Hold mode or its own Takeoff
   - Take off and go to a point only while the brain keeps renewing its permit. If it runs out, hold, and land after 120 s
5. **Keep the limits:** Slow down every move and refuse targets outside the flight box.
   - Each time you send the target, 20 times a second, move it at most 4 cm across and 2 cm up or down. That's the speed cap
   - Refuse a point outside the box with `outside_flight_box` and one plain sentence
   - Refuse a move if the drone's position has jumped since the sender read it (`reset_counter`)
6. **Stop and re-arm:** After a stop, block everything until a person re-arms the drone.
   - Blocked is called latched. Your program also starts latched, and a stop is never refused
   - In the air, hold the spot and land 120 s after the first stop. Below 0.5 m, land right away
   - The example drone has no height sensor, so use the estimated height there
   - On the ground, switch the motors off. If the pilot takes over, stop your targets and leave the flight mode alone
   - Re-arm only on the ground, with a good link, the kill switch off and a person's name
7. **Lose the link:** Cut the connection in a test and check that the drone lands by itself.
   - Ask PX4 for its time with `TIMESYNC` 10 times a second. The replies show that both directions work
   - PX4 sends time requests too. Don't answer those
   - No reply for 0.7 s: stop the targets and latch with `link_lost`. PX4 then lands on its own
   - When the link is back, let the landing finish and don't touch the flight mode
   - Put a small relay script between your program and PX4, so your test can cut one or both directions

## What I need from you

- The program in `desktop/gateway/drone`, with its tests
- A script that plays the robot's brain: take off, fly to a point, land
- A README with the start command and what the simulator showed

## Links

- [MAVSDK for Python, first flight](https://mavsdk.mavlink.io/main/en/python/quickstart.html)
- [MavlinkDirect in Python](https://mavsdk.mavlink.io/main/en/python/mavlink_direct.html)
- [PX4 Offboard mode](https://docs.px4.io/v1.18/en/flight_modes/offboard.html)
- [Web addresses](../../../contracts/gateway/routes.json)
- [Flight command format](../../../contracts/gateway/flight_command.schema.json)
- [State format](../../../contracts/gateway/gateway_state.schema.json)
- [FastAPI](https://github.com/fastapi/fastapi)
- [Setup guide](../../../docs/setup.md)
- [How to get your stuff on GitHub](../../../CONTRIBUTING.md)

## Numbers

| What | Value |
| --- | --- |
| Your folder and branch | `desktop/gateway/drone`, branch `task/s7-drone-bridge` |
| Versions | Python 3.12, `mavsdk` 4.7.0, PX4 v1.18.0, FastAPI 0.168.4, Uvicorn 0.58.0 |
| Start the simulator | `make px4_sitl gz_x500_vision` in `~/PX4-Autopilot` |
| Your address | `127.0.0.1:8813` |
| For the app | `POST /api/gw/drone-01/stop`, `POST /api/gw/drone-01/rearm`, `GET /api/gw/drone-01/params` |
| For the drone's brain | `PUT /v1/permit`, `POST /v1/flight`, `GET /v1/feed` |
| Drone in the simulator | `udpin://127.0.0.1:14540` |
| Real drone, later | `udpout://10.42.0.13:14550` |
| Position targets | 20 times a second |
| Speed cap | 0.8 m/s across, 0.4 m/s up or down (our guess) |
| Flight box | 0.5 m from the walls, 0.75 m under the ceiling, at least 0.5 m up (our guess) |
| Permit | ends 3 s after the last renewal |
| Longest hold | 120 s, then land on the spot |
| Link from the drone | late after 0.3 s, lost after 1.0 s, good again after 2.0 s without a gap (our guess) |
| No time reply | targets stop after 0.7 s (our guess) |
| State goes out | once a second and at every change, 5 times a second while the motors are armed |
| Settings, targets and desktop | `COM_OF_LOSS_T` 1.0, `COM_OBL_RC_ACT` 4, `COM_DL_LOSS_T` 5, `NAV_DLL_ACT` 3, `COM_DLL_EXCEPT` 0 |
| Settings, pilot's radio | `COM_RC_LOSS_T` 0.5, `NAV_RCL_ACT` 3, `COM_RCL_EXCEPT` 0, `COM_RC_IN_MODE` 0 |
| Settings, the rest | `COM_HOME_EN` 0, `GF_ACTION` 5, `COM_LOW_BAT_ACT` 2 |
| Settings that keep factory values | `COM_FAIL_ACT_T` 5, `CP_DIST` -1, `CBRK_FLIGHTTERM` 121212, `MAN_OVERRIDE_SPD` above 0 |
| Position in the simulator | `EKF2_EV_CTRL` 11, `EKF2_HGT_REF` 3, `SYS_HAS_GPS` 0, `EKF2_GPS_CTRL` 0, `SYS_HAS_MAG` 0 |
| Radio channels, simulator only | `RC_CHAN_CNT` 8, `RC_MAP_ROLL` 1, `RC_MAP_PITCH` 2, `RC_MAP_THROTTLE` 3, `RC_MAP_YAW` 4 (our guess) |
| Kill switch, simulator only | `RC_MAP_KILL_SW` 5 (our guess) |

## You're done when

- One script takes off, flies to a point and lands in the simulator, and never goes over the speed cap
- With PX4's factory settings it refuses to take off and names the settings that are wrong
- After a stop in the air the drone holds, lands after 120 s, and ignores commands until someone re-arms it
- Kill your program in flight, or cut the link, and the drone lands and switches its motors off
- `uv run pytest desktop/gateway/drone` passes, and every state you send fits the page `gateway_state`

## Working with the others

- Austin writes the drone's settings file. Until it's there, use the values under Numbers
- Vivian writes the brain that will send your commands. Until then your own script plays it
- We get the arena's size by January 19. Keep the flight box in one settings file and make up a room for now

## Not part of your task

- Camera pictures and ROS 2 topics. We add those after January 19
- The bridge to the rover and the mule. Adam E. writes that one
- Our own drone model with its cameras. I'm building it. Use the example drone
- Flying by hand from the app and the calibration steps. Those come later

Stuck? Ask Adam E. first, then me, Bhavya.

This page is made from `site/data/tasks.json`. Change it there, then run `node site/tools/task-pages.mjs`.
