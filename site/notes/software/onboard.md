# Onboarding: notes for every block

The website shows the flowchart, what to do and what is pending: https://bhavya007-17.github.io/project-hive/#software/onboard. This page keeps the details: how a block works, its rules, its numbers and what happens when it fails.

How sure a number is: **checked** (read in a data sheet or in the CAD), **worked out** (it follows from checked numbers), **guess** (replace it as soon as somebody knows better), **measure it** (nobody knows it yet).

## Prepare

### Build the test plan and rehearse it

The Composer, the program that reads a robot's code and describes the robot, hands over a list of facts that only a live robot can confirm. A program turns that list into an ordered test plan. The plan says what each test measures, which robot or sensor measures it, how far it may move and what a person must do. The plan is run once on the simulated robot, to check the order. Simulated values are thrown away. The plan must exist before the review, because one click approves the bundle and the plan together.

**Where it runs:** Hive desktop (Linux), CPU, inside the Composer service on 127.0.0.1:8789. The twin runs on the same desktop.

**How it works**

1. Read the work list. Each entry links to one fact in the robot description.
2. Turn each entry into a test with a tier: 1 is live with no motion, 2 is a small bounded motion, 3 is the full skill on a stand-in target.
3. Order the tests by phase: no motion, then rover, mule, drone, derived values, full-skill tests, results and final approval.
4. Put speed and stopping tests before every other motion test.
5. Check the observer: a robot may measure another one only after its own sensor mount is measured.
6. Mark a test "deferred: needs \<robot, sensor\>" when the partner is not there yet.
7. Add the person steps: clear the lane, stand at the stop, fly as safety pilot, place the test box.
8. Rehearse the plan on the Gazebo twin. Throw the simulated values away.
9. Compute the plan hash, a fingerprint that changes if any part of the plan changes.

**Rules**

- No AI model makes the plan. Code makes it.
- Every live test runs when the robot is added, never during a mission.
- A simulated value never enters a robot description.
- A failed test is never retried by a program. Only a person can have it run again, at the final approval.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Time for one full fleet calibration | about 2 hours | guess |
| Work items for version 1 | 23 (the station item is dropped) | worked out |

**When something fails**

| If | Then |
| --- | --- |
| The rehearsal stops or runs in the wrong order | The team fixes the plan before a person reviews it. |
| A partner robot is not there yet | The test is deferred and joins the partner's own plan. |

**It is done when:** Every work-list entry is a planned test or a deferred test, and the plan has a hash.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [Gazebo with ros_gz](https://github.com/gazebosim/ros_gz) | Runs the simulated robot for the rehearsal | 1.0.25 | Apache-2.0 | Linux desktop, ROS 2 Jazzy | We add the robot model and the test world. Its values never enter the robot description. |
| [launch_testing](https://github.com/ros2/launch) | Runs the rehearsal as an automatic test | 3.4.13 | Apache-2.0 | Linux desktop, ROS 2 Jazzy, CPU | We write one test that starts the twin and checks the order of the steps. |

### A person reviews the bundle

A person reads what the Composer found before anything moves. The bundle is the Composer's whole result for one robot. It shows every fact with its evidence, every match of the robot's code to a known part, every skill granted or blocked, and every gap, a fact that Hive needs but could not confirm. The person settles what the programs could not. One click, "Reviewed: calibration may move the robot", approves the bundle and the test plan together. This is not the final approval.

**Where it runs:** A person at the browser app. The Composer service on the Hive desktop stores the record.

**How it works**

1. Open the review in the Composer tab. The panes are in a fixed order, and each gets a "viewed" mark.
2. Check facts, with the cited source lines beside them.
3. Confirm or reject each L2 match. L2 is a partial match that counts only when a person confirms it. After a yes, the Composer runs its set-up again and rebuilds the bundle, the test plan and both hashes. Look at what changed before you go on.
4. Settle conflicts that are not about a limit. For limits the lower value already wins.
5. Decide where the two code-reading models disagree.
6. Approve the body prompt, the text that tells the agent about its body. Opt in to AI-written glue code, if there is any.
7. Read the gaps, the streams, the join record (how to reach and command the robot), the remote-control list (one entry per manual control in the app) and the hints from uploaded documents. A hint is never a fact. It only adds a check to the work list.
8. Check or enter the stated safety margins: value, unit, the limit it applies to, who set it and when. A margin may only make a limit stricter.
9. Check any change to the team's list of fixed starting values.
10. Click "Reviewed: calibration may move the robot".
11. The program stores the reviewer's name, the time, the bundle hash, the plan hash, every input hash and the output version.

**Rules**

- No robot moves for calibration before this click.
- A person types only keys, network addresses and safety margins, never a measurement.
- Any change to an input voids the approval.
- The bundle never shows a secret, only "present" and a short hint.
- An unsafe setting is closed only by the robot's owner.
- The click comes last. It covers the bundle and plan as rebuilt after the last L2 answer or correction.
- Picked to fill a gap: there is no login, so the name is a label for the record, not security.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Clicks that approve the bundle and the plan | 1 |  |

**When something fails**

| If | Then |
| --- | --- |
| An input changes after the review | The approval shows as void and the review is done again. |
| A blocking gap stays open | Only the skills that need that fact stay blocked. |
| The reviewer says no to one item | That item becomes a gap and blocks only its skills. The bundle and plan are built again, and the reviewer looks once more. |
| The reviewer rejects the whole bundle | The run closes with the reason. The robot is added again with better files. |

**It is done when:** The approval log holds one record with the reviewer, the time, the bundle hash and the plan hash.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [Shiki](https://github.com/shikijs/shiki) | Colors the cited source lines | 4.8.2 | MIT | Browser | Nothing in its code. We load only the languages we show. |
| [TanStack Table](https://github.com/TanStack/table) | The fact and gap tables with their filters | 9.3.7 | MIT | Browser, React | Nothing in its code. We define the columns. |
| [react-resizable-panels](https://github.com/bvaughn/react-resizable-panels) | Facts on the left, evidence on the right | 4.28.0 | MIT | Browser, React | Nothing in its code. |
| [@codemirror/merge](https://code.haverbeke.berlin/codemirror/merge) | Read-only code pane | 6.13.0 | MIT | Browser | Nothing in its code. We set it to read-only. Its GitHub copy is archived because the project moved to this address. |

### The robot joins the network

The robot gets a fixed name, a fixed address and its own gateway on the desktop. The gateway is the only program that talks to the robot. Joining needs one person step on the robot: the Wi-Fi password. Nothing from Hive is installed there. At the end Hive stores a join record, which says how to reach and command this robot.

**Where it runs:** Hive desktop, CPU: the Composer service and hive-gw@\<id\>. The access point holds the passwords. A person works at the robot.

**How it works**

1. Person: read the robot's Wi-Fi hardware address (MAC) from its console or label. Enter it with the robot id, for example rover-01, in the join view.
2. Desktop: write a fresh Wi-Fi password bound to that MAC on the access point, a fixed address in dnsmasq, and the (MAC, IP) pair in the firewall.
3. Person: type the network name hive-lab and that password into the robot, once. Over SSH, also set its ROS domain id and name prefix and turn Wi-Fi power save off.
4. Robot: join and receive its address.
5. Desktop: start hive-gw@\<id\>. It looks for the robot at its IP address only and listens to no multicast.
6. Gateway: read the robot once, read-only: graph, parameters, message types, /robot_description and /tf_static.
7. Gateway: run the clock probe: about 10 quick questions to one robot program, keeping the fastest answer. The result must be SYNCED.
8. Desktop: check the link: round-trip spread, stream rates and loss, and signal at the access point. The drone also gets its pre-flight network check.
9. Composer: write the join record. Its one list of fields is in the join record block.

**Rules**

- Hive installs nothing on a robot, not even a test tool.
- Only the gateway sends to the robot. The Composer reads through it.
- While the command entry point, the security answer (keys, or "none" in version 1) or the list of other command sources is missing, Hive reads the robot but does not command it.
- A robot that is not SYNCED cannot be armed.
- The robot id stays the same when the robot is added again.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Join time that a test must show | under 5 s, with no restart of another gateway | worked out |
| Addresses | rover 10.42.0.11, mule 10.42.0.12, drone 10.42.0.13 |  |
| ROS domain ids | rover 11, mule 12, drone 13 |  |
| Worst-case clock error for SYNCED | under 20 ms (measured offset plus half the round trip) | guess |
| Lease time of an address | 12 h | worked out |

**When something fails**

| If | Then |
| --- | --- |
| The MAC is wrong or the Wi-Fi radio was changed | The password does not work. A person enters the new MAC; the access point, address and firewall entries are updated. |
| The clock is not SYNCED | Arming is refused until the probe says SYNCED. |
| The robot's own command timeout is off | Hive refuses to move the robot until its owner turns the timeout on. |
| No clock answer comes back within 40 ms for 15 s | The clock state is UNKNOWN. Arming is refused, but the clock is not called wrong. |

**It is done when:** The join record is stored, the clock is SYNCED and the link check has a result.

**Still open**

- The university has not yet given permission for the access point.
- No network test has run yet.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [domain_bridge](https://github.com/ros2/domain_bridge) | Carries the robot's topics from its own ROS domain to the Hive bus | 0.5.0 | Apache-2.0 | Linux desktop, ROS 2 Jazzy, CPU | We use it as a library inside our gateway program, with two ROS 2 contexts, and rename each topic into /\<ns\>/. |
| [rmw_fastrtps_cpp (Fast DDS)](https://github.com/ros2/rmw_fastrtps) | The ROS 2 transport on both sides of the gateway | 8.4.6 | Apache-2.0 | Linux desktop, ROS 2 Jazzy | We write one XML profile per robot that lists its IP as the only peer. |
| [tf_namespace_bridge](https://github.com/husarion/tf_namespace_bridge) | Source of the logic that adds the robot's name to its coordinate frames | 0.1.0 | Apache-2.0 | Linux desktop, ROS 2 Jazzy, CPU | It always adds the prefix, even when it is already there. We port its logic into the gateway and let frames that already have the prefix pass through. |
| [MAVSDK](https://github.com/mavlink/MAVSDK) | Reads the drone's parameters, failsafes and heartbeats | 4.7.0 | BSD-3-Clause | CPU; the drone's own MAVLink router on UDP 14550 | Nothing in its code. Our drone gateway wraps it. The Composer never opens its own MAVLink link. |
| [OpenWrt](https://github.com/openwrt/openwrt) | Runs the access point | 25.12.7 | GPL-2.0 (runs on the access point only) | OpenWrt One access point | Configuration only: network hive-lab, client isolation on, the "key" option left empty. |
| [hostapd](https://w1.fi/hostapd/) | Checks each robot's own password against its MAC | as shipped in OpenWrt | BSD-3-Clause | Part of OpenWrt | Configuration only: one password entry per robot, bound to its MAC. |
| [dnsmasq](https://thekelleys.org.uk/dnsmasq/doc.html) | Gives each known MAC its fixed address and nothing to unknown ones | 2.91 (Ubuntu 24.04 updates) | GPL-2.0 or GPL-3.0 (desktop tool, does not spread to Hive code) | Linux desktop | One file: /etc/dnsmasq.d/hive-robot.conf. |
| [nftables](https://git.netfilter.org/nftables/) | Desktop firewall: accepts a robot only on its own MAC and IP | 1.0.9 (Ubuntu 24.04) | GPL-2.0 (system tool) | Linux desktop | We write the rule set. |
| [chrony](https://github.com/mlichvar/chrony) | Keeps the robot's clock in step with the desktop | 4.5 | GPL-2.0 (system tool) | Linux; on the robot it is part of the robot's own setup | Configuration only. |
| [Lowest-round-trip clock filter (Hive code on rclpy)](https://github.com/ros2/rclpy) | Keeps only the fastest of about 10 clock readings and rejects any slower than 40 ms | rclpy 7.1.13 | Apache-2.0 (rclpy) | Linux desktop, ROS 2 Jazzy, CPU | We write the filter. rclpy only hands us the reply with its source timestamp. |

### Live robot matches the description?

Code can be read wrongly, and a robot can run something other than the code we were given. So a program compares the live robot with the expected graph: the list of nodes, topics, rates and allowed senders made from the code. This is how a part that the Composer missed comes to light. A difference becomes a gap. It is never ignored.

**Where it runs:** Hive desktop (Linux), CPU, inside the Composer service on 127.0.0.1:8789. The graph is read inside the robot's gateway, hive-gw@\<id\>.

**How it works**

1. Take the graph that the gateway read from the robot.
2. Compare nodes, topics, message types and delivery settings (QoS) with the expected graph.
3. Compare who publishes on each topic with the allowed list. An unknown sender of movement commands is an extra command source.
4. For the drone, listen for heartbeats from any other ground station.
5. Compare live parameters with the ones from the files.
6. Compare the drone's firmware version with the one given at intake.
7. Write each difference, linked to the fact it touches.
8. Show only the differences in the app.

**Rules**

- Every entry in the expected graph links to a fact in the robot description.
- Hive is the only ground station. Another one can hide a lost link, because PX4 counts any ground station's heartbeat.
- The check is read-only.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Hive's own ground station id | system 245, component 190 |  |

**When something fails**

| If | Then |
| --- | --- |
| An unknown node or topic is found | It is listed as a gap, and a person sees it. |
| Another program sends movement commands | It is reported as an extra command source. No motion test starts until that program is gone, or is declared and reviewed. Tests without motion go on. |

**It is done when:** Every live part is either in the expected graph or in the gap report.

**Still open**

- Whether graph-monitor can run inside the gateway is not tested.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [rclpy](https://github.com/ros2/rclpy) | Reads nodes, topics, senders and delivery settings | 7.1.13 | Apache-2.0 | Linux desktop, ROS 2 Jazzy, CPU | We write the comparison. No ready-made tool compares a description with a running robot. |
| [rosgraph_monitor (graph-monitor)](https://github.com/ros-tooling/graph-monitor) | Source of ready checks on the live graph | 0.2.3 (last commit 2026-11-02) | Apache-2.0 | Linux desktop, ROS 2 Jazzy, CPU | We build our comparison on it. Its checks must run on what the gateway reads, because no other program may talk to the robot. |
| [ros2_snapshot](https://github.com/CNURobotics/ros2_snapshot) | Gives a file format for the expected graph and the live one | 0.0.7 | Apache-2.0 | Linux desktop, ROS 2 Jazzy, CPU | We borrow its models and add a link from each entry to its fact. |
| [MAVSDK](https://github.com/mavlink/MAVSDK) | Reports heartbeats, parameters and the firmware version of the drone | 4.7.0 | BSD-3-Clause | CPU; the drone's own MAVLink router on UDP 14550 | Nothing in its code. Our drone gateway wraps it. The Composer never opens its own MAVLink link. |

## Test standing still

### Test everything that needs no motion

Before a robot moves, Hive checks everything that can be checked standing still. All robots that are present can do this at the same time, because nothing moves. The tests show that each stream is live, that its time stamps make sense and that the robot accepts a command. A camera is also checked for real color, because the drone must be the one that sees red.

**Where it runs:** Hive desktop (Linux), CPU, inside the Composer service on 127.0.0.1:8789. Streams are read from the Hive bus through the robot's gateway.

**How it works**

1. Measure rate, age and size of every stream and compare them with its stream card (the Composer's sheet on how to read that sensor stream).
2. Read the live parameters. Check that the robot's own command timeout is on and read the drone's failsafes.
3. Check color or mono on real frames. Three equal channels mean mono, even when the driver calls it color.
4. Send a zero command and check that the robot accepts it.
5. Compare the capture time on each message with its arrival time.
6. Watch for a jump in that difference between 30 s windows.
7. Check that the camera's lens values are present, and compare them with the LiDAR. They come from the driver.
8. Leave the drone's footprint for later. The rover's LiDAR measures it, and that LiDAR's own mount is known only after the rover's motion tests.

**Rules**

- No motion, so no motion lease is needed.
- Hive reads the robot's parameters. It does not write them.
- A robot whose own command timeout is off does not move.
- No printed target in version 1.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Stamp jump that raises a flag | over 10 ms between 30 s windows, or any stamp from the future | guess |
| Worst-case clock error for SYNCED | under 20 ms (measured offset plus half the round trip) | guess |
| Stream rate may differ from its card by | 10 % on average over 30 s, with no gap over 3 frame periods | guess |

**When something fails**

| If | Then |
| --- | --- |
| A stream is missing or too slow | The fact is not confirmed. The skills that need the stream do not pass. |
| The robot's command timeout is off | The gap "unsafe setting" is opened. Hive refuses to move the robot until its owner turns the timeout on. |
| The lens values do not fit the LiDAR | It becomes a gap. Version 1 has no way to measure lens values, because it uses no printed target. |
| The time stamps jump, or a stamp lies in the future | The app shows a warning, and the robot cannot be armed. |
| The drone's failsafe settings do not fit | Hive refuses to fly the drone. The robot's builder changes the settings. |

**It is done when:** Every no-motion item is passed, failed or deferred, with a value and a time.

**Still open**

- The color check with equal channels has not been tried yet.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [greenwave_monitor](https://github.com/NVIDIA-ISAAC-ROS/greenwave_monitor) | Measures the rate and delay of each topic against the expected rate | 1.0.0 | Apache-2.0 | Linux desktop, ROS 2 Jazzy, CPU | Configuration: the expected rate per topic comes from the stream cards. It runs on the desktop's Hive bus. |
| [Equal-channel color check (Hive code on OpenCV)](https://github.com/opencv/opencv) | Tells a real color picture from a gray one with three equal channels | 4.x from Ubuntu; newest is 5.1.0 | Apache-2.0 | CPU | We write the check and point the camera at something colored. |
| [Stamp-jump filter (Hive code on rclpy)](https://github.com/ros2/rclpy) | Keeps the smallest delay per 30 s window and flags a jump | rclpy 7.1.13 | Apache-2.0 (rclpy) | Linux desktop, ROS 2 Jazzy, CPU | We write it, in the program that receives the streams. |
| [Lowest-round-trip clock filter (Hive code on rclpy)](https://github.com/ros2/rclpy) | Keeps only the fastest of about 10 clock readings and rejects any slower than 40 ms | rclpy 7.1.13 | Apache-2.0 (rclpy) | Linux desktop, ROS 2 Jazzy, CPU | We write the filter. rclpy only hands us the reply with its source timestamp. |
| [MAVSDK](https://github.com/mavlink/MAVSDK) | Reads the drone's failsafe parameters | 4.7.0 | BSD-3-Clause | CPU; the drone's own MAVLink router on UDP 14550 | Nothing in its code. Our drone gateway wraps it. The Composer never opens its own MAVLink link. |
| [rosbag2 with MCAP storage](https://github.com/ros2/rosbag2) | Records the run | 0.26.11 | Apache-2.0 | Linux desktop, ROS 2 Jazzy, CPU, disk | Nothing in its code. We choose the topics and add the run id. |

### People get the floor ready

Every motion test needs people. A step card in the app says what to do, with a picture or a live view and two buttons: "Done" and "Can't". Missions use the same cards. One named person stands at the physical stop for every test that moves a real robot. For the drone a safety pilot holds the radio transmitter, and the transmitter always wins.

**Where it runs:** People in the lab, with the browser app.

**How it works**

1. Carry the robot to its test place by hand.
2. Clear the test lane and confirm that it is clear.
3. Enter the name of the person at the physical stop.
4. For ground and arm steps, hold the hold-to-run button. Letting go stops the robot.
5. For drone steps, the safety pilot confirms "pilot ready". A tether or net is fitted for the first hover.
6. Swap the drone's battery between steps when needed.
7. For full-skill tests, place the light test box or a soft obstacle.
8. Press "Done", or "Can't" to skip the step.

**Rules**

- No real robot moves in a test without a named person at the physical stop.
- Every drone step has a safety pilot. The radio transmitter wins.
- Nobody types a measured value.
- Manual driving of a control stays off until its own small motion test has passed.
- Picked to fill a gap: the soft obstacle is an empty cardboard box about 0.4 m high, so that the LiDARs of both ground robots see it.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| People at the physical stop per motion test | 1, named |  |

**When something fails**

| If | Then |
| --- | --- |
| The person presses "Can't" | The test is skipped, and so are the tests that depend on it. |
| The person lets go of the button | The gateway stops the step. |

**It is done when:** The app has the name of the person at the stop and a "Done" for each step.

## Test small moves

### Move in small, capped steps

Now the robot moves for the first time under Hive. Code runs each step. No AI model drives. The first tests measure speed and stopping, because every later test needs them. Each step starts at creep speed, a slow speed that a person sets once per body type, and goes up in steps. It never goes above the limit in the robot's own code.

**Where it runs:** Hive desktop, CPU: the Composer's runner and the robot's gateway. The robot runs only its own software.

**How it works**

1. Ask the Executive for the motion lease, the right to move, as composer:calibration:\<robot\>. Wait if a mission runs.
2. Send each step to the robot's gateway in test mode, with the agent's model off. POST /v1/calibration_steps. The gateway makes the motion and ends it at the goal, a cap, a released button or a stop.
3. Ground robots: drive 0.2 m at low speed. Check that odometry moved the same way.
4. Spin and drive a straight line. Compare the wheel encoders with the LiDAR.
5. Raise the speed step by step. Measure top speed, acceleration, stopping distance and reaction delay.
6. Arm: move one joint 5 degrees at low speed. Open and close the empty gripper. Look for a stall flag.
7. Drone: hover at 0.5 m, move 0.5 m, hold and land. Stop if the position estimate is lost.
8. Show each step live in the app: its cap, the time and distance left, the live values and a stop button for this robot.
9. Compare each step with a fresh observation, not with the command. When a step passes, the hand-drive button for that move is switched on.
10. Record every step under a run id. Give the lease back at the end.

**Rules**

- Three controls apply: a person can watch and stop the robot, the robot holds when the link is lost, and code outside any model enforces the limits.
- Only one robot moves at a time. A hovering drone does not count as moving.
- No mission starts while a calibration run holds the lease. A running mission is not interrupted.
- The lower value wins: creep speed or the code's own limit.
- Every step has a hard cap on distance or time.
- STOP ALL goes straight to every gateway, also during calibration.
- Every gateway starts locked. Before the first step, and after every stop, the operator presses Re-arm and the checks must pass.
- Picked to fill a gap: the drone holds its position with OpenVINS on its front depth camera. No flow sensor is added.
- Picked to fill a gap: speed is measured only up to the limit that the project lead has signed, not up to what the robot could do. That fits into a short lane.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Size of a small motion step | 10% to 20% of the speed limit, or creep speed while the limit is unknown | guess |
| First ground step | 0.2 m | guess |
| First arm step | one joint, 5 degrees | guess |
| First drone steps | hover at 0.5 m, move 0.5 m | guess |
| Desktop command timeout | 0.5 s | worked out |
| Creep speed, rover and mule | 0.1 m/s and 0.3 rad/s | guess |
| Creep speed, arm | 10 % of arm speed; one joint, at most 5 degrees per press | guess |
| Creep speed, drone | 0.25 m/s across, 0.2 m/s up or down | guess |
| Speed steps, rover and mule | 0.1, 0.2, 0.3, 0.4 m/s with 0.3, 0.5, 0.75, 1.0 rad/s; the rover stops at the third step | guess |
| Speed steps, arm | 10, 25, 50 % of arm speed | guess |
| Speed steps, drone | 0.25, 0.5, 0.8 m/s across; 0.2, 0.3, 0.4 m/s up or down | guess |

**When something fails**

| If | Then |
| --- | --- |
| The link drops | A ground robot is stopped by its own command timeout. The drone lands by its own failsafe settings. Hive refuses to fly it if those settings do not fit. |
| STOP ALL is pressed | The run is suspended. It goes on only when the project lead says so. |
| A test fails | Its skill is taken away, and the tests that depend on it are skipped. |
| The lane is too short for top speed | The robot is capped at the highest speed that was measured. |

**It is done when:** Every planned step has a recording and a result, and the lease is given back.

**Still open**

- The drone's failsafe values have not been tried in the simulator yet.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [twist_mux](https://github.com/ros-teleop/twist_mux) | Lets one command source through at a time, by priority, on the desktop | 4.5.0 in apt | Apache-2.0 | Linux desktop, ROS 2 Jazzy, CPU | Configuration only: its inputs are /hive/\<ns\>/cmd_vel_nav, cmd_vel_agent and cmd_vel_manual, each with a 0.5 s timeout. |
| [nav2_velocity_smoother](https://github.com/ros-navigation/navigation2) | Smooths velocity commands and caps speed and acceleration in front of the ground robots | 1.3.14 | Apache-2.0 | Linux desktop, ROS 2 Jazzy, CPU | Configuration only: the caps come from the limits table and the reviewed test plan. |
| [nav2_collision_monitor](https://github.com/ros-navigation/navigation2) | Slows or stops a ground robot near an obstacle, during tests too | 1.3.14 | Apache-2.0 | A LiDAR stream; runs as part of the ground robot's own software (working answer) | Configuration only: zones, sources and the measured footprint. Hive does not install it; the robot's builder does. |
| [robot_calibration](https://github.com/mikeferguson/robot_calibration) | Gives ready spin and roll-out steps for a ground robot, checked against a wall | 0.10.0 in apt | Apache-2.0 | Linux desktop, ROS 2 Jazzy; laser, odometry, IMU; a wall about 3 m wide | We take its spin and roll-out steps and send them through our gateway, so the caps and the stop apply. |
| [domain_bridge](https://github.com/ros2/domain_bridge) | Carries the test command to the robot's own command input | 0.5.0 | Apache-2.0 | Linux desktop, ROS 2 Jazzy, CPU | We use it as a library inside our gateway program, with two ROS 2 contexts, and rename each topic into /\<ns\>/. |
| [MAVSDK](https://github.com/mavlink/MAVSDK) | Sends the drone's small steps | 4.7.0 | BSD-3-Clause | CPU; the drone's own MAVLink router on UDP 14550 | Nothing in its code. Our drone gateway wraps it. The Composer never opens its own MAVLink link. |
| [ros2_controllers: joint_trajectory_controller](https://github.com/ros-controls/ros2_controllers) | Moves one arm joint by 5 degrees | 4.43.1 | Apache-2.0 | On the robot, as part of its own software | Nothing. Hive only calls it, if the arm's own software has it. |
| [rosbag2 with MCAP storage](https://github.com/ros2/rosbag2) | Records every step in one file | 0.26.11 | Apache-2.0 | Linux desktop, ROS 2 Jazzy, CPU, disk | Nothing in its code. We choose the topics and add the run id. |
| [PlotJuggler](https://github.com/PlotJuggler/PlotJuggler) | Plots commanded speed against measured speed for each test step | 3.17.2 (Jazzy) | MPL-2.0 | Hive desktop, CPU only, Ubuntu 24.04 with ROS 2 Jazzy | Nothing in its code. We save one layout for each test. It opens recordings or the gateway's topics on the desktop, never a robot directly. |

### Did the skill pass its test?

The Composer gives a robot every skill that its code supports, but only "pending test". Here each skill proves itself. Skills that touch things, like picking, need a full run on a stand-in target with a person watching. A skill that fails is taken away. No skill enters a mission untested.

**Where it runs:** Hive desktop, CPU: the Composer's runner and the robot's gateway in test mode. The robot runs its own software.

**How it works**

1. Take the next pending skill and its safe test.
2. Check that the tests it depends on have passed.
3. Ground robots: drive to a goal 0.5 m away in the open, then stop for an obstacle.
4. Rover arm: pick up a light test box that a person placed.
5. Rover and mule: load the box onto the mule, after picking and driving have passed.
6. Mule: carry is tested like driving to a goal. It has no lifting skill.
7. Drone: take off, fly to a point, land, and stream color video.
8. Compare the result with a fresh observation.
9. Record passed, failed, skipped or deferred, with the step that decided it.

**Rules**

- Three controls apply: a person at the stop, a hold on lost link, limits in code.
- A failed test is not retried by a program. Its skill is taken away.
- A skill that is still pending its test is never used in a mission.
- Calibration never adds a skill.
- There is no payload limit. If the arm cannot lift something, it says so.
- The calibration run calls the same skill code that the agent uses later, with the AI model off, through the gateway in test mode.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Test goal for driving | 0.5 m in the open | guess |
| Clean runs that count as a pass | 1 run | guess |
| Test box | 127 mm cube, about 0.24 kg | worked out |

**When something fails**

| If | Then |
| --- | --- |
| A skill fails | It is taken away, with the failed step in the record. This needs no new approval. |
| A test needs a robot that is not there yet | It waits and runs when that robot is added. |

**It is done when:** Every granted skill is passed, taken away or deferred.

**Still open**

- The proof that the gripper holds a box is chosen: a stall, the jaw gap and the effort. Its numbers wait for the bench.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [Nav2](https://github.com/ros-navigation/navigation2) | Drives a ground robot to the 0.5 m goal | 1.3.14 | Apache-2.0 | Linux desktop, ROS 2 Jazzy, CPU, LiDAR and odometry | Configuration from the robot description: footprint, limits, topics, and enable_stamped_cmd_vel: true. |
| [nav2_collision_monitor](https://github.com/ros-navigation/navigation2) | Stops the robot for the soft obstacle | 1.3.14 | Apache-2.0 | A LiDAR stream; runs as part of the ground robot's own software (working answer) | Configuration only: zones, sources and the measured footprint. Hive does not install it; the robot's builder does. |
| [MoveIt 2](https://github.com/moveit/moveit2) | Plans arm motion without collisions | 2.12.4 | BSD-3-Clause | Linux desktop, ROS 2 Jazzy, CPU | Configuration from the arm's 3D model and joint limits. |
| [MoveIt Task Constructor](https://github.com/moveit/moveit_task_constructor) | Chains the stages of a pick | 0.1.8 | BSD-3-Clause | Linux desktop, ROS 2 Jazzy, CPU | We write the pick stages for our gripper and box. |
| [MAVSDK](https://github.com/mavlink/MAVSDK) | Flies the drone's test steps | 4.7.0 | BSD-3-Clause | CPU; the drone's own MAVLink router on UDP 14550 | Nothing in its code. Our drone gateway wraps it. The Composer never opens its own MAVLink link. |
| [rosbag2 with MCAP storage](https://github.com/ros2/rosbag2) | Records each skill test | 0.26.11 | Apache-2.0 | Linux desktop, ROS 2 Jazzy, CPU, disk | Nothing in its code. We choose the topics and add the run id. |

### Work out the measured values

Programs turn the recordings into numbers. A robot measures itself where it can: its speeds, its sensor mounts and the delays between its streams. Some things need another robot, for example the rover's LiDAR measures the mule's size and the height of its deck. Every number is stored with its source, the run it came from and how well it fits. Nobody types one in.

**Where it runs:** Hive desktop (Linux), CPU, inside the Composer service on 127.0.0.1:8789. It reads the recordings from disk.

**How it works**

1. Rover LiDAR mount: the floor plane gives height, roll and pitch. Motion gives heading and position.
2. Wrist camera mount: line up the camera picture with the LiDAR cloud while the arm stands at known joint angles.
3. Time offsets: find the same spin in odometry, LiDAR and camera, and compare the times.
4. Mule footprint and height: the parked rover's LiDAR sees the mule move, with and without a load. It also measures the drone's footprint while the drone stands on the floor with its motors off.
5. Mule deck position and height: the rover's LiDAR first, then its wrist camera, while the mule stands still.
6. Drone camera mount: from the drone's own software or a method that needs no second robot.
7. Rover footprint for each arm position: from its 3D model and joint angles. The drone's depth camera only confirms it.
8. Work out the home base size from the footprints plus a stated margin, and the position error of each robot's odometry.
9. Write each value as "measured" or "observed live", with the run id, the fit error and the version of the robot that measured it.
10. Also measure the box with the rover's sensors, and write a color calibration record for the drone's camera.

**Rules**

- A value measured by another robot counts only if that robot's own sensor mount is already measured.
- If the measuring robot is calibrated again, the values that rest on it become stale.
- Calibration only adds sources. It never rewrites one.
- Mounts are measured, not typed in. No printed target in version 1.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Kinds of source this step may write | 2: observed_live and measured |  |
| Largest error of a sensor mount | 2 cm and 1 degree | guess |
| Largest error of a time offset | 20 ms | worked out |
| Largest error of the outline and deck height | 2 cm outline; 1 cm for the deck height and the side that docks | guess |
| Largest error of the wheel scale | 2 % | guess |

**When something fails**

| If | Then |
| --- | --- |
| The drone and the rover each need the other to be measured first | The rover's footprint comes from its 3D model and joints, so neither has to wait. |
| Wheel encoders overstate the distance because the wheels slip | The distance is checked against the LiDAR. |
| A value cannot be measured | It stays a gap. No default value is filled in. |

**It is done when:** Every value in the plan has a number, a source, a run id and a fit error, or stays a gap.

**Still open**

- None of the measuring methods is tested on a real robot.
- Whether the drone's camera mount can be found without the rover is not checked in depth.
- The exact LiDAR and camera models are not confirmed.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [Open3D plane fit](https://github.com/isl-org/Open3D) | Finds the floor in a point cloud, and the outline of a robot standing on it | v0.20.0 (2026-09-16) | MIT | CPU | We write the measuring script around its floor-plane fit and clustering. |
| [direct_visual_lidar_calibration](https://github.com/koide3/direct_visual_lidar_calibration) | Lines up the wrist camera with the LiDAR, without a printed target | last commit 2026-01-02 | MIT by its README; there is no LICENSE file (flag). The optional SuperGlue weights are non-commercial (flag). | CPU, a LiDAR and a camera | We leave SuperGlue out and give it a first guess from the arm's joint angles. |
| [Autoware time_delay_estimator](https://github.com/autowarefoundation/autoware_tools) | Finds the delay from a command to the robot's response | 0.8.0 (2026-10-20) | Apache-2.0 | Linux desktop, ROS 2 Jazzy, CPU | We port the method. It is made for a car's pedals and steering, and ours reads speed commands and odometry. |
| [robot_calibration](https://github.com/mikeferguson/robot_calibration) | Finds wheel size, track width and gyro scale from the spin and roll-out runs | 0.10.0 in apt | Apache-2.0 | Linux desktop, ROS 2 Jazzy; laser, odometry, IMU; a wall about 3 m wide | We feed it our recorded runs and read out the scales. |
| [tf2_ros](https://github.com/ros2/geometry2) | Computes the camera's pose from the arm's joints | 0.36.23 | BSD-3-Clause | Linux desktop, ROS 2 Jazzy, CPU | Nothing. |
| [rosbag2 with MCAP storage](https://github.com/ros2/rosbag2) | Holds the recordings that are analysed | 0.26.11 | Apache-2.0 | Linux desktop, ROS 2 Jazzy, CPU, disk | Nothing in its code. We choose the topics and add the run id. |
| [PlotJuggler](https://github.com/PlotJuggler/PlotJuggler) | Plots a recording, so a person can see why a measured value looks wrong | 3.17.2 (Jazzy) | MPL-2.0 | Hive desktop, CPU only, Ubuntu 24.04 with ROS 2 Jazzy | Nothing in its code. We save one layout for each kind of measurement. Our own programs still work out and store the values. |

### Test waits for another robot

Robots arrive at different times. Some tests need two of them, for example loading a box onto the mule. Such a test waits here. Its skill stays "granted, pending test", and the Executive plans no skill in that state. When the missing robot is added, the test joins that robot's own plan.

**Where it runs:** Hive desktop (Linux), CPU, inside the Composer service on 127.0.0.1:8789.

**How it works**

1. Store the test as "deferred: needs \<robot, sensor\>".
2. Show it in the work list with the skills it holds back.
3. Keep the skill "granted, pending test".
4. When the missing robot is added, put the test into its plan.

**Rules**

- A test never moves into a mission. It runs when the partner is added.
- The Executive plans no skill that is still pending.
- The partner's final approval also shows the new version of the first robot. One click covers both, and each robot gets its own record.
- Until that click the first robot stays live on its old version, without the waiting skill.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Rover base expected | March 2027 |  |

**When something fails**

| If | Then |
| --- | --- |
| The partner robot never comes | The skill stays unusable, and the app shows why. |

**It is done when:** Each deferred test names the robot or sensor that it waits for.

## Approve

### Tighten limits, remove failed skills

Now the test results change the robot's description. Limits go down to what was measured, and failed skills disappear. This runs without a person, because it only makes the robot more careful. The result is the next version of the description, with a fresh agent package.

**Where it runs:** Hive desktop (Linux), CPU, inside the Composer service on 127.0.0.1:8789.

**How it works**

1. For each limit, keep the lower of the code's value and the measured one.
2. Set the allowed speed from the measured stopping distance, the reaction delay and a stated margin.
3. Take away each skill that failed, with the step that failed.
4. Replace starting margins, such as settle times, with measured ones.
5. Write the next version of the description.
6. Build the agent package again: skill cards, limits table, a motion card with the measured moves, and worked examples taken from the test recordings.
7. Show old and new values side by side, with the rule that changed each one.

**Rules**

- Calibration never adds a skill and never goes above the code's own limit.
- A change that only tightens needs no second review.
- Only calibration writes measured values. The Executive reads cards and limits and never writes them.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Allowed speed | the lowest of: code limit, the project lead's cap, speed step reached, highest tested speed at which all 5 stops ended 0.05 m or more from a cardboard box | guess |
| Depth of the stop zone | speed x worst reaction delay + worst braking distance + 0.05 m | guess |

**When something fails**

| If | Then |
| --- | --- |
| A measured value is higher than the code's limit | The code's limit stays. |
| A limit was never measured | The robot stays at creep speed for the skills that need it. |

**It is done when:** The next version of the description exists, and every change names its rule and its test.

### Final approval of one version

A person now sees what calibration changed: the reviewed version beside the calibrated one. One person with Hive access approves, and no other approval follows. The approval covers exactly one version. It is tied to a hash, a fingerprint of the files, so nobody can change the files afterwards without the approval becoming void.

**Where it runs:** A person at the browser app. The Composer service on the desktop keeps the log.

**How it works**

1. Open "Results": each measured value beside the value from the code, with source, run id and fit error.
2. Read which limits were tightened and which skills were taken away.
3. Read what is still deferred or open.
4. Open the recording of a test when a result looks odd.
5. Click the final approval.
6. The program writes the name, the time, the bundle hash, every input hash and the version into the approval log.
7. The hash of the agent package goes into the same log.

**Rules**

- One person with Hive access is enough. There is no other approval.
- An approval covers one version. Any change to an input voids it.
- The agent may not start before its package hash is in the log.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| People who give the final approval | 1 |  |

**When something fails**

| If | Then |
| --- | --- |
| The person does not approve | The robot does not go live. The person names tests to run again, which needs no new review, or closes the run with a reason. Then the robot is added again. |
| A file changes after the approval | The approval shows as void. |

**It is done when:** The approval log holds the hash of the calibrated version and of the agent package.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [@codemirror/merge](https://code.haverbeke.berlin/codemirror/merge) | Shows the reviewed and the calibrated version side by side | 6.13.0 | MIT | Browser | Nothing in its code. We set it to read-only. Its GitHub copy is archived because the project moved to this address. |
| [Lichtblick](https://github.com/lichtblick-suite/lichtblick) | Plays back a test recording | 1.32.1 | MPL-2.0 (flag: changes to its own files must stay open) | Browser | Nothing in its code. Caddy serves it from the desktop under /lichtblick/, and the app opens it with a link to the recording. |
| [Caddy](https://github.com/caddyserver/caddy) | Serves the app and the recording player from the desktop | v2.11.9 | Apache-2.0 | CPU only | Nothing in its code. We write one route for /lichtblick/. |

### Start the robot's agent

The robot changes from "calibrating" to "live". The desktop starts the robot's own agent, the program with the AI model that decides each step. It loads the approved package and nothing else. From now on the Executive may plan with this robot. Because a model now drives a real robot, the three controls are a condition for every move.

**Where it runs:** Hive desktop. The agent listens on 127.0.0.1: port 8801 rover, 8802 mule, 8803 drone. Its AI model runs elsewhere.

**How it works**

1. Check the signed sheet of the three controls: a person can watch and stop, the robot holds on a lost link, code enforces the limits. Without it the robot does not go live.
2. Check that the hash of the agent package is in the approval log.
3. Start hive-agent@\<id\> on the desktop with the approved package.
4. Wait for the agent's first heartbeat. Without it the robot does not go live.
5. The Composer service sets the state to live. No other program changes it.
6. The Executive reads the robot list from the Composer service, and the skill cards and limits from the approved package.
7. Show the robot as live in the Fleet tab.

**Rules**

- Three controls apply from now on: a person can watch the robot and stop it, the robot holds when the link to the model is lost, and code outside the model enforces the limits.
- The Executive plans only robots that are live.
- The robot's own software is not changed.
- A skill that is pending or paused is never planned.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Restart after a crash | 2 s, at most 3 times in 300 s | guess |

**When something fails**

| If | Then |
| --- | --- |
| The package hash is not in the approval log | The agent does not start. |
| The clock is not SYNCED | The robot cannot be armed. |
| The agent sends no heartbeat after its start | The robot does not become live, and the app shows why. |

**It is done when:** The agent sends its heartbeat, and the Executive lists the robot as live.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [systemd](https://github.com/systemd/systemd) | Starts the agent, watches it and restarts it after a crash | as shipped in Ubuntu 24.04 | LGPL-2.1 (system tool) | Linux desktop | We write the unit file hive-agent@.service. |

## Watch for changes

### Did the robot change later?

An approval is worth nothing if the robot has changed since. Hive looks for a change at two moments: when someone uploads new code, and when the robot starts. A changed file makes every fact that came from it stale. The skills that rest on those facts are paused, and the others keep working.

**Where it runs:** Hive desktop (Linux), CPU, inside the Composer service on 127.0.0.1:8789. The live part is read by the robot's gateway.

**How it works**

1. Compute the hash of every input file and compare it with the approved ones.
2. When the robot starts, compare its live graph with the expected graph.
3. For the drone, compare the firmware version it reports with the approved one.
4. Follow the map from each changed file to the facts that came from it. Mark them stale.
5. Find the skills that use a stale fact.
6. No change: the robot stays live.
7. A change: pause those skills and write a drift report.

**Rules**

- Only the skills that rest on a stale fact are paused.
- There is no extra check before each mission in version 1.
- A new Wi-Fi radio changes the robot's MAC, so the join entries must be updated.
- Every change of a robot's code sends that robot through the whole path again: Composer, calibration and final approval. There is no shorter way for development.
- New robot code reaches Hive once a week per robot, as a release. Every release runs all tests again.

**When something fails**

| If | Then |
| --- | --- |
| The robot changes while it is running and nobody uploads the code | Hive sees it at the robot's next start. |

**It is done when:** Every start and every upload ends in "no change" or a drift report.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [CycloneDX](https://github.com/CycloneDX/specification) | The list format for the packages in the input, so that a changed package shows up | 1.7.2 (2026-09-17) | Apache-2.0 | CPU | Nothing. We write our package list in this format. |
| [rosgraph_monitor (graph-monitor)](https://github.com/ros-tooling/graph-monitor) | Source of the checks on the live graph when a robot starts | 0.2.3 (last commit 2026-11-02) | Apache-2.0 | Linux desktop, ROS 2 Jazzy, CPU | The same comparison as at onboarding, run on what the gateway reads. |
| [MAVSDK](https://github.com/mavlink/MAVSDK) | Reports the drone's firmware version | 4.7.0 | BSD-3-Clause | CPU; the drone's own MAVLink router on UDP 14550 | Nothing in its code. Our drone gateway wraps it. The Composer never opens its own MAVLink link. |

### Changed skills are paused

The robot is still known, but some of its skills rest on facts that are no longer true. The Executive refuses to plan those skills. The way back is always the same: add the robot again. The Composer, calibration and the final approval all run again. Nothing is patched by hand.

**Where it runs:** Hive desktop (Linux), CPU, inside the Composer service on 127.0.0.1:8789. A person clicks in the browser app.

**How it works**

1. Mark the skills as paused in the robot's record. The approved package itself does not change.
2. Show the stale facts and the paused skills in the drift view.
3. The Executive refuses any plan that needs a paused skill.
4. A person clicks "Add again" and gives the new code.
5. The Composer, calibration and the final approval run again. The robot keeps its id.

**Rules**

- A paused skill is never planned.
- The other skills keep working.
- The full run is repeated, with a new final approval.
- Only sensor mounts and footprints may be kept from the last run, if the change does not touch them and a person confirms each one in the review.
- Speeds, stopping, delays and skill tests are always done again.
- Robot code reaches Hive as a release, once a week per robot. Between releases the team tests changes in the twin and on the bench, without Hive driving the robot.

**When something fails**

| If | Then |
| --- | --- |
| Nobody adds the robot again | The skills stay paused. |
| A task is using the skill when it is paused | The agent stops the robot in the way that fits its body and ends the task with this reason. The Executive then recovers as after any failed task. |

**It is done when:** Each paused skill names the changed fact, and the robot goes live again only after a new final approval.
