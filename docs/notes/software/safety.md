# Safety: notes for every block

The website shows the flowchart, what to do and what is pending: https://bhavya007-17.github.io/project-hive/#software/safety. This page keeps the details: how a block works, its rules, its numbers and what happens when it fails.

How sure a number is: **checked** (read in a data sheet or in the CAD), **worked out** (it follows from checked numbers), **guess** (replace it as soon as somebody knows better), **measure it** (nobody knows it yet).

## Reasons to stop

### STOP ALL

The operator, the person at the app, presses one red button. The browser sends a stop to every robot's gateway at the same time. A gateway is the desktop program that is the only one allowed to send motion to its robot. No relay, plan or lease (a permission to move that the Executive gives out) sits in between. This is a software stop: motor power stays on. It is not the emergency stop. The emergency stop is the physical one on the robot.

**Where it runs:** In the browser app on the desktop, through Caddy on port 8780. No GPU.

**How it works**

1. The operator presses STOP ALL.
2. The browser makes one stop id.
3. It sends POST /api/gw/\<id\>/stop with that id to all gateways in parallel.
4. Caddy, the web server on the desktop, passes each call to that robot's gateway: port 8811 rover, 8812 mule, 8813 drone.
5. The browser repeats the call every 0.2 s until the gateway answers 202.
6. Show red after 1 s with no answer. Show amber after 1 s with an answer but no proof of standing still.
7. Check the robot's own speed every 0.2 s for up to 5 s, then show "stopped (confirmed)" or "not confirmed".

**Rules**

- A stop never waits for a lease, a plan or a model.
- Never call this button an emergency stop.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Resend until answered | every 0.2 s |  |
| Red with no answer | after 1 s |  |
| Check for standing still | every 0.2 s, up to 5 s |  |

**When something fails**

| If | Then |
| --- | --- |
| Caddy, the browser or the desktop is dead | The button does nothing. Use the physical stop, or the pilot's remote for the drone. |
| One robot does not answer | Its line turns red. The robot stops by its own command timeout if the link is down. |
| The robot has no software stop of its own | The gateway still sends zero speed. The app says "stop sent; no robot-side latch". |

**It is done when:** Every robot's line says "stopped (confirmed)": its own speed reading is zero and the link was good when the stop was sent.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [Caddy](https://github.com/caddyserver/caddy) | Carries each stop from the browser to the right gateway | v2.11.9 | Apache-2.0 | the desktop, no GPU | Add one route per robot in the Caddyfile: /api/gw/\<id\>/\* to that gateway's port |
| [FastAPI](https://github.com/fastapi/fastapi) | The gateway's small stop endpoint | 0.168.4 | MIT | the desktop, no GPU | Write POST /stop: latch first, then answer 202 with the stop id and latch number |
| [Uvicorn](https://github.com/Kludex/uvicorn) | Serves the endpoint | 0.58.0 | BSD-3-Clause | the desktop, no GPU | Bind it to 127.0.0.1 only, one port per robot |

### Stop when the Wi-Fi link drops

No stop message can cross a dead link, so each robot must stop by itself. A ground robot stops when commands stop arriving. The arm ends its short move and holds. The drone lands. The desktop sees the same loss from its side: the robot's speed messages get old. After 1.0 s the gateway latches. When the link comes back, nothing moves until the operator re-arms.

**Where it runs:** On each robot (its own timeouts) and in its gateway on the desktop.

**How it works**

1. On the robot, the motor board stops the wheels after 0.2 s without a message from the robot's own computer. The arm's board does the same.
2. On the robot, the wheel controller stops after 0.5 s without a fresh command.
3. The arm gets moves of at most 0.5 s. With no new one it holds its pose. The gripper never opens.
4. On the desktop, check the age of the robot's speed messages every 50 ms.
5. Over 0.3 s: show amber. A short gap does not latch, and motion goes on when the link is back.
6. Over 1.0 s: LOST. Latch with cause link_lost and stop sending motion.
7. The link counts as back after 2.0 s with no gap over 0.3 s.
8. Then call the robot's own software stop and wait for the operator.
9. Drone: stop the position targets after 0.7 s without a time reply, so PX4 lands it. Its gateway latches at that same moment, so the mission suspends. When the link returns, let the landing finish and never change the flight mode.

**Rules**

- The robot's timeout is a setting of its own stack. Hive installs nothing on it.
- A robot whose timeout is 0 may not move.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Motor board timeout | 0.2 s | worked out |
| Robot command timeout | 0.5 s |  |
| Amber, lost, back | 0.3 s, 1.0 s, 2.0 s | guess |
| Stopping distance | 0.3 m from 0.4 m/s | worked out |
| Drone targets stop | 0.7 s without a reply | guess |
| Longest arm move sent at once | 0.5 s | worked out |

**When something fails**

| If | Then |
| --- | --- |
| Only one direction of the link is dead | If the robot cannot hear the desktop, it stops by its timeout, but the gateway still hears it and does not latch. A round-trip check in the gateway latches after 1.0 s. |
| The robot's timeout is missing or 0 | Onboarding finds it, records a gap and refuses motion. |
| The desktop loses power or freezes | The app and STOP ALL are gone too. Ground robots stop after 0.5 s and the arm holds. The drone lands about 1 s after its last target. The pilot and the watcher stand by. After a restart every gateway is latched and the mission is suspended. |

**It is done when:** With the radio switched off in a test, each ground robot stops within 0.3 m from 0.4 m/s, and stays stopped when the link returns. With only one direction cut, the gateway latches within about 1 s.

**Still open**

- No link-loss test has run yet.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [diff_drive_controller](https://github.com/ros-controls/ros2_controllers) | Stops the wheels when commands get old | 4.43.1 | Apache-2.0 | the rover and mule computers | Set cmd_vel_timeout to 0.5 s; never 0, because 0 turns the timeout off |
| [joint_trajectory_controller](https://github.com/ros-controls/ros2_controllers) | Holds the last point when no new arm move comes | 4.43.1 | Apache-2.0 | the rover computer | Keep each move at most 0.5 s long. Its own cmd_timeout setting counts only from the end of a move, so the arm stack needs its own 0.5 s timer that cancels the move |
| [linorobot2_hardware](https://github.com/linorobot/linorobot2_hardware) | Motor board code with a message timeout | jazzy branch | Apache-2.0; it pulls in LGPL-2.1 and LGPL-3.0 parts (copyleft, flag) | a Raspberry Pi Pico 2 in each ground robot, with a chip marked A3 or A4, never A2 | Set its command timeout to 0.2 s and brake the motors |
| [ar4_ros_driver](https://github.com/Annin-Robotics/ar4_ros_driver) | Firmware of the arm's board, a Teensy | main branch | MIT | the arm's Teensy and the rover computer | The stock firmware has no timeout: after a speed command the motors keep turning. Fork it: add a 0.2 s message timeout that stops the arm motors and locks |
| [MAVSDK](https://github.com/mavlink/MAVSDK) | Sends time requests to the drone and reads the replies | 4.7.0 | BSD-3-Clause | the desktop, no GPU | Send TIMESYNC at 10 Hz and stop the targets after 0.7 s with no reply |
| [tc netem (iproute2)](https://github.com/iproute2/iproute2) | Test tool: adds delay and loss on the desktop's network port |  | GPL-2.0 | the desktop only | Write one test script per fault; it never runs on a robot |
| [nftables](https://git.netfilter.org/nftables/) | Test tool: cuts one robot's traffic on the desktop |  | GPL-2.0 | the desktop only | Add one drop rule per robot address during a test, then remove it |

### Stop a robot whose agent went silent

The agent is the AI program that drives one robot. If it crashes, hangs or loses its model, no new command comes. The command filters on the desktop let the old command run out, and the robot's own timeout ends it. The Executive, which plans the mission, sees the missing heartbeat and suspends the mission. A slow model is different: the agent is alive, the robot just holds and waits.

**Where it runs:** On the desktop: the filters in front of the gateway, and the Executive. The last timeout is on the robot.

**How it works**

1. The agent's input drops out of the priority filter (twist_mux on the desktop, which lets one command source through) after 0.5 s without a command.
2. The smoothing filter reaches its own timeout and ramps the speed down to zero.
3. On the robot, the wheel controller stops by itself if no fresh command arrives.
4. The Executive misses the heartbeat, sent once a second. After 3 s it marks the agent silent. If the connection closes and a reconnect fails within 1 s, the agent is down.
5. Mark the agent's open attempts "unknown", never "failed", and suspend the mission.
6. If the agent is alive but its model gives no answer for 3 minutes: ask once more, hold, and report "degraded".
7. A flying drone holds its place through the gateway for at most 120 s, then lands where it is. The flight back to the pad is only for a drone that waits for an answer.

**Rules**

- Silence always means stop, never "keep going".
- A restarted agent does not continue the old task by itself.
- If the Executive goes silent in the middle of a task, the robot goes on only until its right to move runs out, 3 s at most. Then it holds and reports.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Agent input drops out | 0.5 s | worked out |
| Agent marked silent | 3 s without a heartbeat | guess |
| Model counted as quiet | 3 minutes |  |
| Longest drone hold | 120 s |  |
| Frozen agent restarted | after 10 s; at most 3 starts in 300 s | guess |

**When something fails**

| If | Then |
| --- | --- |
| The agent sends the same bad command again and again | The timeouts do not help. The limits, the obstacle stop and the watcher do. |
| The drone's agent dies in the air | The gateway keeps the drone in place and lands it at 120 s. |

**It is done when:** With the agent killed in a test, the robot stands still and the Executive shows the agent as down or silent.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [twist_mux](https://github.com/ros-teleop/twist_mux) | Drops an input that went silent and lets manual win over the agent | 4.5.0 | Apache-2.0 | the desktop, no GPU | Two inputs: manual priority 10, agent priority 1, each with a 0.5 s timeout |
| [nav2_velocity_smoother](https://github.com/ros-navigation/navigation2) | Limits speed changes and ramps to zero when its input stops | 1.3.14 | Apache-2.0 | the desktop, no GPU | Set velocity_timeout to 0.5 s (the default is 1.0 s) and feedback to CLOSED_LOOP |
| [systemd](https://github.com/systemd/systemd) | Starts a crashed or frozen agent again |  | LGPL-2.1 and GPL-2.0 | the desktop | One service per agent: Type=notify, WatchdogSec=10, Restart=on-failure, RestartSec=2, at most 3 starts in 300 s |

### Stop when no app is watching

A person must be able to watch and stop the robots. If every browser window is closed or cut off, nobody can press STOP ALL. So the Executive watches its open connection to the app. After 10 s without one, it sends no new task, suspends the mission and stops every gateway. Manual driving has a much shorter limit, because a person is holding the button.

**Where it runs:** In the Executive on the desktop. The manual hold is watched by each robot's gateway.

**How it works**

1. The app holds one live connection (SSE, a one-way web stream) per browser to the Executive. All its tabs share it.
2. The Executive counts the time since the last open connection.
3. At 10 s it gives out no new task.
4. It suspends the mission with the reason app_gone.
5. It posts a stop to each gateway directly on the desktop, ports 8811 to 8813.
6. For manual driving, the page sends a keep-alive every 0.25 s while the button is held.
7. The gateway sends zero speed after 0.5 s without a keep-alive. Letting go, leaving the window or hiding the tab stops at once.

**Rules**

- The operator's browser runs on the desktop for real missions.
- No automatic change of the 0.5 s limit: if its test fails, the project lead picks a new value.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Manual limit in the gateway | 0.5 s (built code: 1.0 s) | guess |
| Keep-alive while held | every 0.25 s | checked |
| Distance an agent could drive in 10 s | 4 m at 0.4 m/s | worked out |
| Laptop tunnel counted as dead | about 6 s (a check every 2 s, 3 misses) | checked |
| App counted as gone | 10 s |  |

**When something fails**

| If | Then |
| --- | --- |
| A robot does something wrong in those 10 s | The watcher at the robot presses the physical stop. |
| The Executive itself is dead | The app shows it. STOP ALL still works, because it does not pass through the Executive. |

**It is done when:** With the browser closed in a test, all gateways are latched with cause app_gone soon after 10 s.

**Still open**

- The 0.5 s limit holds only if a test shows under 1 false stop in 10 minutes.
- The 10 s value is decided but not tested yet. The project lead can still change it.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [FastAPI](https://github.com/fastapi/fastapi) | The live stream whose open connections are counted | 0.168.4 | MIT | the desktop, no GPU | Count the open streams and start the 10 s timer when the count is zero |
| [Caddy](https://github.com/caddyserver/caddy) | Carries the live stream to the browser | v2.11.9 | Apache-2.0 | the desktop, no GPU | Turn off buffering for the stream route |

### Obstacle stop on the ground robots

nav2_collision_monitor is a ready-made filter in each ground robot's own software. It sits between the command switch (twist_mux on the robot, also called the command gate) and the wheel controller. It compares the LiDAR points with zones around the body and slows or stops the wheels. It works without Wi-Fi. Manual driving passes through it too. The drone has no obstacle stop in version 1. The arm stops when a joint falls behind its planned path.

**Where it runs:** On the rover's and the mule's own computers, as part of their own stacks.

**How it works**

1. Take the speed command from the robot's command switch.
2. Take the newest LiDAR data. If it is too old, stop.
3. Pick the zone that fits the current speed.
4. Something inside the stop zone: send zero speed.
5. Contact expected within 1.0 s: slow down so that the time stays above it.
6. Send the result to the wheel controller.
7. Publish the state. The gateway reads it and tells the agent.
8. Arm: if a joint is over 0.1 rad off its path, stop the move and hold.

**Rules**

- Nobody turns the filter off with its toggle service.
- The mule's LiDAR does not see behind it, so it backs up or turns in place only at creep speed and only where the map is clear.
- When the way clears, the robot goes on by itself. That run does not count as a clean run.
- A smaller zone ahead for docking, so that the mule can creep to 50 to 95 mm from the rover. The normal zone would stop it at 75 mm. The twin tests it first.
- Picked to fill a gap: the circle around the landing pad (1.0 m) is enforced on the desktop. The gate refuses a goal inside it, and Nav2, which also runs on the desktop, plans around it with its keepout filter. Nothing is added to a robot.
- Picked to fill a gap: the slow-down check uses the robot's real outline, not a circle around it. A circle would stop the mule about 190 mm before the rover.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Stop zone at creep | footprint plus 0.05 m | guess |
| Slow down before contact | 1.0 s | worked out |
| LiDAR data too old, mule | 0.3 s (default 2.0 s) | worked out |
| What the mule's LiDAR sees | about 186 degrees | worked out |
| Arm off its path | 0.1 rad, then it stops and holds | guess |
| Stop zone ahead while docking | outline plus 0.02 m, only at 0.05 m/s or less | guess |

**When something fails**

| If | Then |
| --- | --- |
| LiDAR data stops | The filter stops the wheels. |
| A low or thin object is not seen | The filter cannot help. The watcher uses the physical stop. |

**It is done when:** On the bench: from obstacle to zero speed command in at most 0.2 s, 99 % of its cycles in at most 20 ms, and at most 25 % of one processor core.

**Still open**

- The rover's LiDAR timeout waits for its measured rate.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [nav2_collision_monitor](https://github.com/ros-navigation/navigation2) | The obstacle stop filter | 1.3.14 | Apache-2.0 | the rover and mule computers, each with its own LiDAR | Write zones that change with speed (VelocityPolygon: forward, reverse, turning): footprint plus 0.05 m at creep. Set time_before_collision 1.0 s, source_timeout 0.3 s for the mule, base_shift_correction on |
| [joint_trajectory_controller](https://github.com/ros-controls/ros2_controllers) | Stops the arm when it touches something and falls behind | 4.43.1 | Apache-2.0 | the rover computer | Path tolerance 0.1 rad, goal_time 0.5 s |
| [nav2_costmap_2d (keepout filter)](https://github.com/ros-navigation/navigation2) | Keeps ground paths out of the drone's landing area | 1.3.14 | Apache-2.0 and BSD-3-Clause | the desktop, no GPU | Draw a mask with a circle of 1.0 m radius around the pad |
| [unilidar_sdk2](https://github.com/unitreerobotics/unilidar_sdk2) | Driver that gives the rover's 3D points | v2.0.10 | LICENSE file BSD-3-Clause, but package.xml says GPLv3 and the core is a closed library (flag both) | the rover computer and the Unitree LiDAR | Settings only here. Measure its real rate, then set source_timeout to three frames |
| [rplidar_ros](https://github.com/Slamtec/rplidar_ros) | Driver that gives the mule's 2D scan | 2.1.0 | BSD-2-Clause | the mule computer and the RPLIDAR | Settings only: port, frame name and 10 Hz |

## How it stops

### Gateway latches and holds the stop

A latch is a lock in software: once closed, it stays closed. Each robot has its own, inside its gateway on the desktop. While it is closed, the gateway blocks the agent, manual driving and the planner, sends zero speed and calls the robot's own software stop. It remembers why it closed. Every gateway also starts latched, so a restart never lets a robot move.

**Where it runs:** In each robot's gateway on the desktop, after the command filters. In memory, not in a file.

**How it works**

1. Close the latch and note the cause: stop_all, robot_stop, physical_stop, robot_fault (the robot stopped itself), link_lost, app_gone, gateway_start, or drone_down (an unplanned drone landing).
2. Answer 202 with the stop id and a new latch number.
3. Block all commands that come from the filters.
4. Ground robot: send zero speed 20 times a second for as long as it is latched.
5. Call the robot's own software stop, and repeat every 0.2 s until it answers.
6. Cancel the arm and gripper moves that the gateway started. The gripper stays closed.
7. Drone in the air: send its current position as the target. 120 s after the first latch, stop the targets and command Land.
8. Drone under 0.5 m: land now. Already landing: let it finish. On the ground: disarm. Pilot flying: change nothing.
9. Report the latch in the feed (the gateway's state stream, /v1/feed, which the app and the Executive read) at once. The Executive suspends the mission.
10. Watch that the robot stays still. If it moves, raise the alarm STOP_NOT_HELD.

**Rules**

- Only the operator opens the latch.
- Order on the ground: physical stop, motor board, latch, person's hold button, agent.
- Order for the drone: kill switch, pilot, PX4 loss rules, latch, agent.
- A latch always holds its robot, but it does not always suspend the mission. The mule beside the arena and the drone during a planned battery swap are expected to be latched.
- The alarm STOP_NOT_HELD is off for the mule while its person step (a task that a person does by hand, here carrying the mule) is open, because a person carries it. The latch itself stays closed.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Zero speed sent | 20 times a second | worked out |
| Drone hold | 120 s, then land |  |
| Low height: land at once | under 0.5 m | guess |
| Alarm if it moves | over 0.02 m/s for 0.2 s, or 1 degree | guess |
| Restart after a crash | 0.5 s; hang found after 3 s | guess |

**When something fails**

| If | Then |
| --- | --- |
| The gateway crashes | The robot stops by its own timeout. The gateway restarts latched. |
| The robot moves while latched | Alarm in the app, and the motor board opens the contactor. The watcher presses the physical stop. |
| The feed is silent for 3 s | The Executive counts the gateway as down and suspends. |

**It is done when:** The feed says latched, with a cause, and the robot's own speed is zero.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [domain_bridge](https://github.com/ros2/domain_bridge) | Base for the gateway program, which joins the robot's ROS 2 network and Hive's | 0.5.0 | Apache-2.0 | the desktop, no GPU | Add the latch behind its command path; it is our own code |
| [std_srvs](https://github.com/ros2/common_interfaces) | The Trigger service type of the robot's own stop | 5.3.8 | Apache-2.0 | nothing extra | Call hardware/e_stop_trigger, or the name found during onboarding |
| [husarion_ugv_ros (stop service pattern)](https://github.com/husarion/husarion_ugv_ros) | The pattern for a robot-side stop with trigger and reset | 2.3.2 | Apache-2.0 | the rover and mule computers | Our ground robots offer the same two services |
| [twist_mux](https://github.com/ros-teleop/twist_mux) | Chooses manual or agent before the latch | 4.5.0 | Apache-2.0 | the desktop, no GPU | Nothing extra: the latch sits behind it |
| [MAVSDK](https://github.com/mavlink/MAVSDK) | Holds or lands the drone | 4.7.0 | BSD-3-Clause | the desktop, no GPU | Send position targets at 20 Hz; never use PX4 Hold mode |
| [systemd](https://github.com/systemd/systemd) | Restarts a dead gateway, which then starts latched |  | LGPL-2.1 and GPL-2.0 | the desktop | Restart=always, RestartSec=0.5, WatchdogSec=3 |

### How each body stops

The same word "stop" means something different for each body. Wheels go to zero speed and brake. The arm holds its pose, and the gripper keeps its grip, so the box does not fall. The drone must keep flying, so it holds its place and then lands. All of this is in the robot's own stack. Every software stop and every timeout ends here. The physical stop takes a shorter way.

**Where it runs:** On each robot: its motor boards, wheel and arm controllers, or flight controller.

**How it works**

1. Rover and mule: slow down at up to 1.0 m/s2 to zero, then keep the motors braked.
2. Rover arm: end the move and hold the pose, with power on.
3. Gripper: keep the last grip. It never opens because of a stop.
4. Mule with a box: stop gently enough that the box does not slide.
5. Drone in the air: hold the place for up to 120 s, then land there.
6. Drone on the ground: disarm the motors.
7. Report the real speed and state back to the desktop.

**Rules**

- A stop never drops the load.
- A stop never cuts a flying drone's motors. Only the pilot's kill switch does.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Braking on the ground | 1.0 m/s2 | guess |
| Stopping distance after lost commands | 0.3 m from 0.4 m/s | worked out |

**When something fails**

| If | Then |
| --- | --- |
| A goal just sent to a servo is still running | That short move ends first; it is at most 0.5 s long. |
| The wheels do not stop | The motor board reports a fault, and the watcher uses the physical stop. |

**It is done when:** The robot's own sensors show zero speed. For the drone: holding, or landed and disarmed.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [diff_drive_controller](https://github.com/ros-controls/ros2_controllers) | Brings the wheels to zero | 4.43.1 | Apache-2.0 | the rover and mule computers | Limit the braking to 1.0 m/s2 |
| [joint_trajectory_controller](https://github.com/ros-controls/ros2_controllers) | Holds the arm's pose | 4.43.1 | Apache-2.0 | the rover computer | Keep it active during a stop, so that the arm has power |
| [ar4_ros_driver](https://github.com/Annin-Robotics/ar4_ros_driver) | Moves and holds the first three arm joints | main branch | MIT | the arm's Teensy and the rover computer | On a stop, end the move and hold with power on |
| [feetech_ros2_driver](https://github.com/ros-physical-ai/feetech_ros2_driver) | Keeps the gripper servo at its last target | 0.2.2 in apt; we need main | BSD-3-Clause | the rover computer | Set the grip force limit to about 50 % |
| [rosbot-firmware](https://github.com/husarion/rosbot-firmware) | Example of a motor board with a stop and a reset | v2.5.0 | Apache-2.0 | its own board; we only port the logic to the Pico 2 | Port its stop and reset logic to our Pico 2 |
| [PX4](https://github.com/PX4/PX4-Autopilot) | Keeps the drone level, holds and lands it | v1.18.0 | BSD-3-Clause | the drone's Holybro Kakute H7 flight controller | None beyond the loss settings |

### The drone's own loss rules

A drone cannot just switch off, so its flight controller has its own rules. If the desktop's position targets stop, it lands. If the desktop's link is gone, it lands. If the pilot's remote is lost, it lands. The factory settings do not fit indoors: one of them flies back to the start point. So the person who builds the drone changes them. Hive only reads them, and refuses to fly if one is wrong.

**Where it runs:** In PX4 on the drone's flight controller. The check runs in the drone's gateway on the desktop.

**How it works**

1. The builder sets the loss settings once, over USB.
2. Before each flight the gateway reads every one of them. It must already send its heartbeat, or PX4 does not arm.
3. If one differs, a fence is loaded, the remote is not healthy or the kill switch is on: refuse to arm and name the reason.
4. In flight: no position target for 1.0 s means land.
5. No heartbeat from the desktop for 5 s means land.
6. No signal from the remote for 0.5 s means land.
7. Critical battery means land.
8. If the drone no longer knows its position, it goes down and may drift. The pilot takes over with the sticks or Altitude.

**Rules**

- Hive never writes a flight controller setting.
- Every loss ends in Land, never in Return.
- Take-off, landing and waiting need clear floor. A short look may pass over boxes, never over a robot or a person.
- After 120 s of waiting for an answer, the drone flies back to its pad and lands. After a stop it does not fly back: it lands where it is, also when that is on a box.
- For the pilot's first hovers without Wi-Fi, the rule for the lost desktop link is off. It is switched on again before the drone joins.
- Two battery rules stay in version 1, only to protect the drone: it lands by itself on a critical battery, and it does not take off when the flight time left is too short.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Targets lost | land after 1.0 s | checked |
| Desktop link lost | land after 5 s | checked |
| Remote lost | land after 0.5 s | checked |
| Extra wait before landing | none in this setup; COM_FAIL_ACT_T stays 5 s | checked |

**When something fails**

| If | Then |
| --- | --- |
| The settings are still the factory ones | The gateway refuses to arm, because a lost remote would fly the drone back. |
| Position is lost in the air | PX4 goes down without holding its place. The pilot steers. |

**It is done when:** In the PX4 simulator, each lost link ends with a landed and disarmed drone.

**Still open**

- The set has not been tried in the simulator yet.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [PX4](https://github.com/PX4/PX4-Autopilot) | Holds and runs the loss rules | v1.18.0 | BSD-3-Clause | the drone's Holybro Kakute H7 flight controller | Builder sets: COM_HOME_EN 0, COM_OF_LOSS_T 1.0, COM_OBL_RC_ACT 4, COM_DL_LOSS_T 5, NAV_DLL_ACT 3, COM_DLL_EXCEPT 0, COM_RC_LOSS_T 0.5, NAV_RCL_ACT 3, COM_RCL_EXCEPT 0, COM_RC_IN_MODE 0, GF_ACTION 5, COM_LOW_BAT_ACT 2. Keep COM_FAIL_ACT_T 5, CP_DIST -1 and CBRK_FLIGHTTERM 121212 |
| [MAVSDK](https://github.com/mavlink/MAVSDK) | Reads the settings before each flight | 4.7.0 | BSD-3-Clause | the desktop, no GPU | Compare with the signed list. Send targets with MavlinkDirect, not the Offboard plugin, which repeats the last target by itself |
| [PX4 simulator with gz_x500_vision](https://github.com/PX4/PX4-Autopilot) | Tests every lost link before a real flight | v1.18.0 | BSD-3-Clause | the desktop, no flight hardware | Load our settings after it starts, because its own defaults differ. Then cut each link in turn |
| [PX4 failsafe state machine simulator](https://github.com/PX4/PX4-Autopilot/tree/v1.18.0/src/modules/commander/failsafe) | Shows which action PX4 picks when a link, the position or the battery is lost | 1.18.0 | BSD-3-Clause | Desktop with a browser and the emscripten compiler. No GPU, no ROS 2. | Nothing in its code. We enter the drone's real settings, walk through every loss case and write down the action. We repeat this when a setting changes. It only helps if PX4 stays the autopilot. |

## Start again

### Safe to re-arm?

After a stop that closed the latch, nothing starts by itself. Not when the link returns, not when the button is released, not after a restart. The operator looks at the robot, then presses Re-arm in the app. The gateway checks the link, the clock, the physical stop and the robot's own faults. A wrong clock also ends here: a robot that thinks a command is old will drop it. Re-arming moves nothing. The mission waits for a second press, Resume.

**Where it runs:** The button is in the app. The checks run in the robot's gateway on the desktop.

**How it works**

1. The operator looks at the robot and presses Re-arm.
2. Is the link good, or back for 2.0 s?
3. Is the clock in step, under 20 ms off?
4. Is the physical stop released, or the drone's kill switch off?
5. Are the wheels still, and is no fault present now? The lock that a stop left on the robot does not count here, because the reset two steps below clears it.
6. Send zero speed for 0.3 s.
7. Call the robot's own reset. It refuses if the last commands were not zero.
8. Open the latch and give it a new number.
9. If any check fails, stay latched and show which one.

**Rules**

- Re-arm and Resume are two separate presses.
- A clock that is off blocks arming. It does not stop a running mission.
- No model may re-arm a robot.
- The check for a dead motor line applies only when the contactor was opened. After a software stop the motor power stays on.
- A drone is never re-armed in the air. After a stop it lands first, by itself at 120 s or earlier by the pilot, and is re-armed on the ground.
- Picked to fill a gap: only in the app. A button on the robot would be a second way to re-arm, beside the checks of the app.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Clock limit | under 20 ms |  |
| Zero speed before the reset | 0.3 s |  |
| Link back | 2.0 s without a gap over 0.3 s | guess |
| Button circuit closed before power returns | 0.5 s | worked out |
| Wheels count as still | under 0.05 rad/s | worked out |

**When something fails**

| If | Then |
| --- | --- |
| The clock is off | Re-arm is refused. Fix the time service on the robot, then try again. |
| The motor line does not come up as expected | The motor board opens the contactor again and reports the fault. |

**It is done when:** The latch is open, with a new number and the operator's name in the log, and the robot has not moved.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [chrony](https://github.com/mlichvar/chrony) | Keeps the robot's clock in step with the desktop | 4.5 | GPL-2.0 | the desktop and each robot computer | Point each robot at the desktop as its time server |
| [std_srvs](https://github.com/ros2/common_interfaces) | The Trigger service type of the robot's own reset | 5.3.8 | Apache-2.0 | nothing extra | Call hardware/e_stop_reset, or the name found during onboarding |
| [husarion_ugv_ros (stop service pattern)](https://github.com/husarion/husarion_ugv_ros) | The pattern: its reset refuses while commands are not zero | 2.3.2 | Apache-2.0 | the rover and mule computers | Offer the same check in our robots |

## Always on

### Limits table and speed caps

Every robot has a table of limits: speed, turn rate, acceleration, joint speed, grip force and the space it may use. The project lead, who leads the project, signs the table. The gateway checks each command against it, and the robot's own stack holds its own limits too. The allowed speed is the lowest of four: what the robot's code allows, its test level (the speed step it has earned in clean test runs), what its stopping distance allows, and what the project lead allows. Speeds start very low and rise only after clean tests.

**Where it runs:** One constants file on the desktop, used by the gateways. A second set sits in each robot's own controllers.

**How it works**

1. Read the limits from the robot's own code.
2. Tighten them with the values measured in tests.
3. Take the lowest of code, test level, stopping distance and the project lead's value.
4. Start each robot at the creep level.
5. Go up one level only after a calibration at the new level, the needed clean runs in a row and the project lead's click.
6. Go down one level after a person's stop or an unwanted contact.
7. In the gateway, cut a speed down to the cap. For the rover, lower speed and turn rate together, so that no wheel has to turn faster than it can. Refuse a target outside the allowed space, such as the drone's flight box.
8. In the motor board, watch for a stalled motor, a wheel turning the wrong way and overspeed. Each one switches the motors off until re-arm.

**Rules**

- The limits live outside the model. No model can change them.
- A test runs at most one level above the approved one.
- After a touch or a person's stop the agent does not try again by itself. An obstacle that clears is no such stop.
- Each step up needs 10 clean runs in a row, with no false "done". One run is one short task. The demo runs at the lowest one or two levels.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Ground speed cap | mule 0.4 m/s and 1.0 rad/s; rover 0.3 m/s and 0.75 rad/s | guess |
| Ground levels | 0.1, 0.2, 0.3, 0.4 m/s; the rover stops at 0.3 | guess |
| Arm levels | 10, 25, 50 % of joint speed | guess |
| Drone cap in the gateway | 0.8 m/s across, 0.4 m/s up or down | guess |
| One direct agent step | 2 s, 0.3 m, 45 degrees | guess |
| Clean runs per level | 10 |  |
| Drone's flight box | 0.5 m inside the walls, 0.75 m below the ceiling, 0.5 m or more up | guess |
| Hand driving speed | 0.1 m/s and 0.3 rad/s; arm 10 %, 5 degrees per press; drone 0.25 and 0.2 m/s | guess |
| Stalled motor | duty 0.6 or more, under 0.3 rad/s for 0.5 s | guess |
| Wheel turning the wrong way | 0.6 rad/s or more for 0.1 s | guess |
| Wheel too fast | 1.3 times its cap for 0.2 s | guess |

**When something fails**

| If | Then |
| --- | --- |
| The agent sends a command over the cap | The gateway cuts it down and tells the agent what was really sent. |
| A motor stalls | The motor board switches the motors off. The operator must re-arm. |

**It is done when:** A test that sends commands over each limit shows that the robot never goes past it.

**Still open**

- The top speeds are start values. The project lead signs each step up.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [nav2_velocity_smoother](https://github.com/ros-navigation/navigation2) | Caps speed and acceleration on the desktop | 1.3.14 | Apache-2.0 | the desktop, no GPU | Set max_velocity to 0.4 m/s and 1.0 rad/s, and acceleration to 0.5 up and 1.0 down (m/s2) |
| [diff_drive_controller](https://github.com/ros-controls/ros2_controllers) | Second cap, on the robot | 4.43.1 | Apache-2.0 | the rover and mule computers | In its YAML file: 0.4 m/s and 1.0 rad/s; +0.5 and -1.0 m/s2; +1.5 and -1.5 rad/s2. On Jazzy the deceleration must be zero or negative |
| [joint_trajectory_controller](https://github.com/ros-controls/ros2_controllers) | Stops an arm move that leaves its path | 4.43.1 | Apache-2.0 | the rover computer | Path tolerance 0.1 rad and goal_time 0.5 s. The joint speed cap, at most half of the motor's maximum, goes into the robot model (URDF) and the ros2_control limits |
| [rosbot-firmware](https://github.com/husarion/rosbot-firmware) | Example of motor fault checks | v2.5.0 | Apache-2.0 | its own board; we only port the logic to the Pico 2 | Port its stall and fault checks to our motor board, with the limits listed here |
| [PX4](https://github.com/PX4/PX4-Autopilot) | The drone's own speed limits | v1.18.0 | BSD-3-Clause | the drone's Holybro Kakute H7 flight controller | Builder sets MPC_XY_VEL_MAX, MPC_VEL_MANUAL and MPC_XY_CRUISE 1.0, MPC_Z_VEL_MAX_UP and _DN 0.5, MPC_TILTMAX_AIR 20, MPC_ACC_HOR 2, MPC_LAND_SPEED 0.6. SYS_VEHICLE_RESP and MPC_XY_VEL_ALL stay negative, or PX4 rewrites the caps |
| [linorobot2_hardware](https://github.com/linorobot/linorobot2_hardware) | The motor board code that holds the second wheel limit | jazzy branch | Apache-2.0; it pulls in LGPL-2.1 and LGPL-3.0 parts (copyleft, flag) | a Raspberry Pi Pico 2 in each ground robot, with a chip marked A3 or A4, never A2 | Cap each wheel at 1.2 times the allowed speed and add the fault checks |
| [ar4_ros_driver](https://github.com/Annin-Robotics/ar4_ros_driver) | Joint range limits on the arm's own board | main branch | MIT | the arm's Teensy and the rover computer | Fork it: add range limits for the first three joints, read from encoders on their output shafts |
| [feetech_ros2_driver](https://github.com/ros-physical-ai/feetech_ros2_driver) | Grip force limit | 0.2.2 in apt; we need main | BSD-3-Clause | the rover computer | Set max_torque_limit to about 50 % and protection_current above the squeeze current |

### Only one robot moves at a time

Two moving robots can hit each other, so only one may move. The Executive gives out one motion lease, which is permission to move. A drone that holds a hover does not need it; taking off and landing do. An arm that moves on a parked rover needs it too. A stop never needs it. There is a second lease for the mule's deck: while the rover works over the deck, the mule may not move.

**Where it runs:** In the Executive on the desktop. Each gateway checks that its robot holds the lease.

**How it works**

1. A robot asks for the motion lease before it moves.
2. Grant it only when the last holder has released it.
3. Never make a stop, a hold or a landing wait for it.
4. Before a ground robot moves under a hover, check that the drone's hover time covers the move plus 30 s.
5. Keep ground paths out of the circle (1.0 m radius) where the drone may land.
6. If the drone lands without a plan, stop the ground robot at once through its gateway.
7. Let the ground robot go on only when the drone is landed and disarmed, or the pilot has it, and the project lead resumes.
8. While the deck lease is held, block all mule motion. Only the project lead can free a stuck deck lease.

**Rules**

- The deck lease never runs out by itself. It stays through a STOP ALL.
- A landed drone and a robot in a handoff are never asked to make way.
- While it holds a box, the gripper opens only with the deck lease held and the arm in place. After End a person takes the box out with the power off.
- While a person step on the floor is open, nobody gets the right to move. It is given again only after the person presses Done or Can't in the app, with everybody off the floor.
- The project lead can free a stuck right to move in the app, once that robot is latched and seen standing still.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Robots moving at once | 1 |  |
| Landing circle | 1.0 m radius | guess |
| Extra hover time | 30 s | guess |
| Gap from path to circle | footprint plus 0.3 m | guess |
| Move to make way | creep speed, 1.0 m at most | guess |

**When something fails**

| If | Then |
| --- | --- |
| The drone must land while the mule moves | The landing goes on. The Executive stops the mule. |
| A robot does not confirm that it released the lease | The lease counts as held, and nobody else moves. |

**It is done when:** The log never shows two robots moving at once.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [nav2_costmap_2d (keepout filter)](https://github.com/ros-navigation/navigation2) | Keeps ground paths out of the drone's landing circle | 1.3.14 | Apache-2.0 and BSD-3-Clause | the desktop, no GPU | Publish a mask with the circle of 1.0 m radius |

### Three controls on every real robot

Whenever an AI model drives a real robot, three things must be in place. First: a person can watch the robot and stop it. Second: the robot holds when the link to the model is lost. Third: the limits are enforced in code outside the model. They come from Anthropic's Usage Policy, and Hive applies them to every vendor's model. A simulated robot does not need them.

**Where it runs:** A checklist in onboarding. The parts themselves are on the desktop and on each robot.

**How it works**

1. Test the stop: press STOP ALL and the physical stop, or use the pilot's remote, and see the robot stop.
2. Test the lost model: let the agent program replay one fixed drive with no model behind it, kill the program and see the robot hold. Then no model drives a robot before this test.
3. Test the limits: send commands over each cap and see them cut or refused.
4. Write each result into the robot's onboarding record.
5. If one of the three fails, the robot does not go live.

**Rules**

- They hold for every model from every vendor.
- No robot goes live with one of them missing.

**When something fails**

| If | Then |
| --- | --- |
| One control cannot be shown | Onboarding records a gap, and the robot stays off missions. |

**It is done when:** All three were tested on the real robot, and the results are in its onboarding record.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [tc netem (iproute2)](https://github.com/iproute2/iproute2) | Cuts and delays the link during the tests |  | GPL-2.0 | the desktop only | One script per fault, on the desktop only |

### Say what a robot cannot do

Hive must not hide a problem. Each robot's own software reports faults, old sensor data and refused commands. The gateway copies these reports to the desktop. A skill is a named action, such as drive to a goal or pick. A check beside the agent turns these reports into "this skill is not available now, because ...". The app shows the same reason to the operator. Missing or old data counts as "cannot", never as "fine".

**Where it runs:** The reports start in each robot's own software. The gateway, the check and the app are on the desktop.

**How it works**

1. Each driver on the robot reports its health. The motor board reports its state and the cause of a stop.
2. The drone reports its mode, health bits and events such as "Kill engaged".
3. The gateway copies the reports to the desktop and adds the link and latch state.
4. Treat robot data older than 3 s as stale.
5. Turn each fault into "skill not available now", with a reason code and a short text.
6. If the state is unknown, stale or missing: refuse.
7. A refused command names the limit it hit.
8. A health fault is reported, not tried again.
9. The app keeps a standing list of what version 1 cannot do.

**Rules**

- Never show an unknown stop state as "not stopped".
- Hive installs no health program on a robot.
- The standing list says: no drone obstacle stop, no safety-rated part, the kill switch is firmware, the arm's gears may slip.
- Picked to fill a gap: the arm reports four faults of its own: ARM_STALL, ARM_OVERLOAD, ARM_HOT and ARM_SHUTDOWN. The block of the arm says when. The arm never backs off by itself.
- Picked to fill a gap: Hive passes such a fault on as MOTOR_FAULT, with the arm's own word as the detail. The Executive then holds the robot and asks the project lead.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Robot data counts as stale | 3 s | worked out |

**When something fails**

| If | Then |
| --- | --- |
| A driver publishes no health | Onboarding records a gap. The desktop still sees when its data gets old. |
| The link is down | The stop state shows as unknown. |

**It is done when:** Unplug a sensor on the bench: the app names it, and the skills that need it are refused with that reason.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [diagnostic_updater](https://github.com/ros/diagnostics) | Publishes each driver's health on /diagnostics | 4.2.7 | BSD-3-Clause | the rover and mule computers, as part of their own stacks | Add one health report per driver in the robot's own software |
| [diagnostic_msgs](https://github.com/ros2/common_interfaces) | The message type of the health reports | 5.3.8 | Apache-2.0 | nothing extra | None |
| [MAVSDK](https://github.com/mavlink/MAVSDK) | Reads the drone's mode, health and events | 4.7.0 | BSD-3-Clause | the desktop, no GPU | Read HEARTBEAT, SYS_STATUS, battery state and events, and put them on the gateway's feed |
