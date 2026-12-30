# Robot agents: notes for every block

The website shows the flowchart, what to do and what is pending: https://bhavya007-17.github.io/project-hive/#software/agent. This page keeps the details: how a block works, its rules, its numbers and what happens when it fails.

How sure a number is: **checked** (read in a data sheet or in the CAD), **worked out** (it follows from checked numbers), **guess** (replace it as soon as somebody knows better), **measure it** (nobody knows it yet).

## Take the task

### Accept or refuse the goal

Each robot has one agent program on the Hive desktop. The Executive sends it a goal over plain HTTP on the same computer. The agent checks that this body can do the goal, that the goal can be proved, and that it has no other goal running. Status then flows back as server-sent events (SSE), a one-way stream over HTTP.

**Where it runs:** Hive desktop, one agent process per robot, on 127.0.0.1 only. Started by systemd as hive-agent@\<robot\>.

**How it works**

1. The Executive sends PUT /v1/attempts/{attempt_id} with a hive.goal/v1 message to the robot's own port: rover 8801, mule 8802, drone 8803. An attempt is one try of one task; its id is never used twice.
2. A strict message model checks every field. An unknown field is an error, so a typing mistake cannot slip through.
3. If the same attempt id arrives again with the same content, the agent returns the record it already has. Different content gets HTTP 409.
4. The goal is a task, or an observe request: look at something to confirm another robot's work. An observe request returns what was seen, never a verdict.
5. Check the body: every skill the goal needs is granted, not paused and not pending a test.
6. Check the goal: its success test comes from the fixed list, such as found, held, on, at or in, and this body can observe it or ask for the view.
7. Check the state: no other live attempt, not in manual mode, no stop latched (a stop that no person has re-armed yet), mission_epoch current (a number that goes up at every suspend).
8. Answer 201 with 'submitted', or 'rejected' plus the reason. Write the answer to the agent's record first.
9. Open the event stream for the Executive: hello, status, proof, heartbeat and bye. The heartbeat carries mode, the live attempt and its step, the rights it holds, hover time left, model state, how its models did in their check, and skills that are off.
10. On a cancel, record it, stop the robot and reply with HTTP 202 within 1 second. The reply is canceling, canceled or already_terminal.
11. After every reconnect the Executive sends PUT /v1/session: its own run number (executive_epoch), the suspend counter (mission_epoch), the attempt it expects and whether the mission is suspended.

**Rules**

- One live attempt per robot. A second one is rejected as busy.
- A lost connection means 'unknown', never 'failed'.
- Text seen in a camera image or sent by a robot is data. It is never an instruction.
- The agent listens only on the desktop itself. Robots and laptops cannot reach it.
- A goal that needs a permit (a right the Executive lends, such as the right to move) it does not have yet waits as input_required, with a question of kind awaiting_grant.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Agent ports | 8801 rover, 8802 mule, 8803 drone, 8804 kept for the station |  |
| Heartbeat | every 1 s; stale after 3 s | guess |
| Cancel is acknowledged within | 1 s | worked out |
| Restart limits | watchdog 10 s; 3 restarts in 300 s | guess |

**When something fails**

| If | Then |
| --- | --- |
| The goal needs a skill this body does not have | Reject at once and name the missing skill. |
| The goal has no test that can be proved | Reject it and say which part cannot be checked. |
| The agent process dies | systemd restarts it. The new process marks the running action unknown, looks again and reports. |

**It is done when:** The Executive has "submitted" or "rejected" with a reason, and the record holds the same answer.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [FastAPI](https://github.com/fastapi/fastapi) | Serves the goal, cancel, answer, grant, session and event addresses. | 0.168.4 | MIT | Desktop CPU | Write the /v1 addresses, a check on the Host and Origin headers, and the event stream with replay from the journal. |
| [Uvicorn](https://github.com/Kludex/uvicorn) | Runs the FastAPI app as a web server, with one worker. | 0.58.0 | BSD-3-Clause | Desktop CPU | Set the host to 127.0.0.1, one port per robot and one worker. |
| [Pydantic](https://github.com/pydantic/pydantic) | Checks each message against a strict model. |  | MIT | Desktop CPU | Write the hive.goal, status, proof, heartbeat and grant models, each with extra="forbid". |
| [HTTPX](https://github.com/encode/httpx) | The Executive uses it to call the agent and read its event stream. | 0.29.0 | BSD-3-Clause | Desktop CPU | Write a small client that reconnects with Last-Event-ID. |
| [systemd](https://github.com/systemd/systemd) | Starts the agent, watches it and restarts it. |  | LGPL-2.1-or-later and GPL-2.0 |  | Write the unit file hive-agent@.service with a watchdog and a restart limit. |

### Take a fresh snapshot

Before each decision the agent builds a new snapshot. It holds the robot's own state, the task, what was tried and a small part of the shared map. Every value carries its source and its age. The snapshot is different for each body, because each body senses different things.

**Where it runs:** Hive desktop, inside the robot's agent process.

**How it works**

1. Wake up on an event: new goal, action ended, a monitor (agent code that watches the running action) or a reflex tripped, a path conflict, or a message from the Executive.
2. All bodies: task and its success test, retries used and what was tried, shared-map lines, the last 3 to 5 results (asked against measured), a short summary of earlier steps, and stream health.
3. Drone text: mode, armed, landed; position with its validity and dead-reckoning flags; speed, yaw, altitude; last setpoint against reached; failsafe flags; reflex events.
4. Drone picture: one color frame, about 640 by 480. On request: a full-size crop, the down camera, position history, a map view.
5. Rover text: base pose and speed; last command against measured; nearest obstacle in 8 directions; arm tip pose; gripper width, stalled, reached; reflex and path events.
6. Rover pictures: the wrist frame marked MONOCHROME, and a top-down LiDAR drawing of 6 by 6 m with a metric grid, heading arrow, goal and other robots.
7. Mule text: pose and speed; command against measured; wheel-slip flag; nearest obstacle in 8 directions; what the shared map says is on the deck, who saw it and how long ago; path events.
8. Mule picture: only the top-down LiDAR drawing. It has no camera. On request: the scan as text, or a wider drawing.
9. Mark every value with source and age. Leave out a value that is too old and write 'unknown'.
10. Shrink each picture once and save it as JPEG. The conversation with the model keeps only the pictures of the last two snapshots; an older step shrinks to one line.
11. Put the snapshot in the last user message, after the fixed prefix.

**Rules**

- No value without a source and an age.
- The agent senses only through its own robot. Everything about other robots comes from the shared map.
- For a grasp or a proof, stop first, then take the picture.
- No battery data goes into the snapshot.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Rover and mule drawing | 6 m square, about 512 by 512 pixels | guess |
| New text and pictures per step | about 3,500 tokens | worked out |
| Whole step | 12,000 to 20,000 tokens | worked out |
| Models read such top-down maps correctly | 87 to 93 %, from one paper |  |
| Extra wake-up while moving | every 2 to 5 s | guess |

**When something fails**

| If | Then |
| --- | --- |
| A stream is stale | Write unknown for its values. The gate refuses moves that need them. |
| A picture is older than the last movement | Wait for a new frame before asking the model. |

**It is done when:** One text block and one or two pictures exist, all newer than the last movement, each value with source and age.

**Still open**

- Which streams each robot really publishes is known only when its stack is built.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [rclpy](https://github.com/ros2/rclpy) | Reads the robot's published streams on the desktop. | 7.1.13 | Apache-2.0 | Desktop CPU, ROS 2 Jazzy | Write one observer node per robot. It subscribes only to the streams in the package. |
| [OpenCV](https://github.com/opencv/opencv) | Decodes camera frames, shrinks them once, and draws the top-down LiDAR picture. | 4.11.0 | Apache-2.0 | Desktop CPU | Write the drawing: metric grid, arrow, goal, robots and planned paths. ROS 2 image tools use Ubuntu's older OpenCV 4, so keep them out of this process. |
| [compressed_image_transport](https://github.com/ros-perception/image_transport_plugins) | Carries camera frames as JPEG over Wi-Fi. | 4.0.7 | BSD-3-Clause | Desktop CPU | Subscribe only to the compressed topics. The publisher is part of the robot's own stack. |
| [laser_geometry](https://github.com/ros-perception/laser_geometry) | Turns a flat laser scan into points for the drawing. | 2.7.2 | BSD-3-Clause | Desktop CPU | Nothing |
| [tf2](https://github.com/ros2/geometry2) | Puts poses and scans into one frame at the time they were captured. | 0.36.23 | BSD-3-Clause | Desktop CPU | Use each robot's own frame prefix, such as rover_01/. |
| [Nearest-obstacle sector filter](https://github.com/opencv/opencv) | Splits the scan into 8 directions and keeps the nearest hit in each. The arithmetic is our own code; OpenCV draws the result. | 4.11.0 | Apache-2.0 | Desktop CPU | Write the sector filter and leave out points on the robot's own body. |

### What this agent knows about its body

The Composer writes one package per robot and a person approves it. It is everything the agent may believe about its body. A small program turns it into the fixed first part of the model's prompt, so all robots run the same agent code with a different package.

**Where it runs:** Hive desktop. Read-only files for the agent; only the Composer writes them.

**How it works**

1. At start, compute the SHA-256 hash of the package and look it up in the approval log. No match means the agent does not start.
2. Load the eight parts: identity, body facts with sources, body prompt, tools, limits table, data streams, refusals, and the short card for the Executive.
3. Build one tool per granted skill: name, input and output shape, preconditions, effect (read, move, grip or stop), timeout, limit rows and the proof it needs.
4. Load the retry menu for each skill: the kinds of approach it may try, and how big a change counts as a new try.
5. Turn it all into a fixed prompt prefix: tools, body prompt, facts, limits, motion card (how the robot really moved in calibration) and one to three worked examples from calibration.
6. Keep that prefix unchanged for the whole session, so the model service can cache it. No clock and no snapshot goes inside it.
7. Give the same limits table to the gate. The gate reads the table, never the prompt.

**Rules**

- The package never changes while the agent runs.
- A paused skill stays in the list, but the runtime refuses it.
- The agent never claims an ability that is not in the package.
- The limits version is written down with every gate check.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Package parts | 8 |  |
| Worked examples in the prompt | 1 to 3 | worked out |

**When something fails**

| If | Then |
| --- | --- |
| The hash is not in the approval log | The agent does not start, and the app shows why. |
| A skill is paused while it runs | The runtime stops the action and reports it. |

**It is done when:** The agent runs with a hash that a person approved, and the model and the gate read the same limits.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [Pydantic](https://github.com/pydantic/pydantic) | Checks the package file against its shape at start. |  | MIT | Desktop CPU | Write the package model with one class per part. |
| [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) | Gives each skill a standard tool description: name, input shape and output shape. MCP is the Model Context Protocol. | 2.4.1 | MIT | Desktop CPU | Generate the tool list from the package. No hand-written tool per robot. |

## Decide

### Model picks one next action

The model gets the fixed package prompt and the fresh snapshot. It answers with one action: run a skill, make a short direct move, look again, say it is unsure, or claim the step is done. It answers through a tool call with typed values, never free text. The robot stands still, or hovers, while the model thinks.

**Where it runs:** Program on the Hive desktop. The model runs on Virginia Tech ARC servers, reached over the campus network.

**How it works**

1. At session start, check that the pinned model name is still listed and run three fixed test steps. If they fail, hold and report 'degraded'. If ARC changed the model behind the name but the test steps pass, carry on and tell the project lead.
2. Take a request slot: at most 4 requests at once per agent, and at most 2 to one model.
3. Send the fixed prefix, the snapshot text and the pictures. Stream the answer, allow up to 16,000 output tokens, and leave the library's own retries off.
4. Start Hive's own clock when the request leaves. At 90 seconds mark the step slow. At 3 minutes treat the model as quiet.
5. Read the answer as one tool call with typed values. An answer that cannot be read counts as failed, and the model is asked again with a new snapshot.
6. At a grasp, release, place or done, take three answers and go on only if they agree. Only two requests may run on one model at once, so the third follows. Skip this where code already proves the result.
7. Prefer a skill. Use a short direct move only for small corrections.
8. Write the choice, the reason, the model name and the time taken to the journal. Then pass the action to the gate.

**Rules**

- One action per snapshot. Then stop, look and decide again.
- No backup model. If the model is gone, the robot holds.
- No agent model runs on the team's RTX 3060.
- A new model starts only after the project lead chooses it.
- Never force a tool in the request. The tool choice must stay on auto while the model's thinking is on.
- Picked to fill a gap: the rover and the mule start with the model's max thinking level, because they stand still while it thinks and the best published score was measured there. The drone starts with high, because it hovers. The timed tests may change both.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Expected time per step | 30 to 60 s, up to 3 min | worked out |
| First answer word on DeepSeek's own service | 19.67 s at high thinking, 27.96 s at max |  |
| Requests in flight | 4 per agent, 2 per model |  |
| Output allowance | 16,000 tokens, streamed | worked out |
| Tasks finished on a real TurtleBot: best model against people | 40 % against 95 % |  |

**When something fails**

| If | Then |
| --- | --- |
| The answer cannot be read | Count it as a failed call, not as a failed try. Ask again with a new snapshot. |
| The three answers disagree | Go to unsure. |
| The pinned model is gone or its test steps fail | Hold, report degraded and wait for the project lead. |

**It is done when:** One action with typed values is in the journal and has gone to the gate.

**Still open**

- The real speed of the ARC service under load is not measured.
- Images together with tools on the ARC service are not tested.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [Pydantic AI](https://github.com/pydantic/pydantic-ai) | Sends the request, declares the tools and reads the typed answer. | 2.84.0 | MIT | Desktop CPU | Write our own thin loop on top. Set the ARC address, DeepSeek's reasoning field, streaming and zero retries. |
| DeepSeek-V4.1-Flash | Decides the next action, and looks at the pictures in the same call. | checkpoint 1214 on ARC | MIT (weights) | ARC's GPUs; none of ours | Nothing in the model. We write the prompt and pin the exact model name. |
| [AnyIO](https://github.com/agronholm/anyio) | Hive's own deadline around each streamed call, and the request slots. | 4.16.0 | MIT | Desktop CPU | Set the 90 second and 3 minute marks. |

### Is the action inside the limits?

The gate stands between the model and the robot. It is ordinary code with no model in it. It shrinks a number that is too large and tells the model which cap acted. It refuses anything that is wrong in kind, such as a place inside a wall or in a keep-out zone. If something is unknown, old or missing, it refuses.

**Where it runs:** Hive desktop, in the robot's body server. The lease and the latch are checked again in the gateway, a separate process.

**How it works**

1. Is the skill granted, not paused, and do the values fit its shape, with a known unit and frame?
2. Does this robot hold the motion lease, the single permit to move? Is it in automatic mode, with no stop latched?
3. Is the snapshot newer than the end of the last movement, and is every needed value fresh?
4. Shrink to the cap: speed, turn rate, acceleration, joint speed, time, distance and step size.
5. Predict the end pose and the area swept on the way. Refuse if it comes too near a wall or a thing that the robots have seen, goes where nobody has looked yet, enters a keep-out zone or crosses another robot's planned path.
6. Check the nearest obstacle in the direction of travel against the stopping distance plus margin.
7. Drone: still in Offboard mode, position valid, target far enough from the walls, the ceiling and the things that the robots have seen, and inside the altitude band.
8. Arm: joints inside their range minus margin, tip inside the work box, and the rover base not driving.
9. Mule: no camera and a partly blind rear. Refuse reversing or turning in place unless the map shows that area clear. The same check applies when the rover reverses.
10. Return sent, clamped with the cap, refused with the reason, or stopped. Write one log line for each check.

**Rules**

- Unknown, stale or missing always means refuse.
- A clamped action is sent, and the model is told the cap.
- A refusal does not count as a failed try. Two refusals in a row mean unsure.
- A direct drive command: at most creep speed, 2 seconds, 0.3 m and 45 degrees.
- A direct drone step: at most 0.5 m and 30 degrees.
- A direct arm step: at most 2 cm and 10 degrees.
- The project lead alone raises a cap, after 10 clean runs at the current speed level with no false done.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Rover and mule direct drive | creep speed, 2 s, 0.3 m, 45 degrees | guess |
| Creep speed, base | 0.1 m/s and 0.3 rad/s | guess |
| Drone step | 0.5 m and 30 degrees | guess |
| Drone creep | 0.25 m/s across, 0.2 m/s up or down | guess |
| Arm step | 2 cm and 10 degrees | guess |
| Arm creep | 10 % of arm speed | guess |
| Drone's distance to seen walls and ceiling | 0.5 m from a wall, 0.75 m under the ceiling | guess |
| Clean runs before a cap goes up | 10 |  |
| Gate time | well under 10 ms | worked out |
| Direct moves in a row without progress before "unsure" | 3 moves | guess |

**When something fails**

| If | Then |
| --- | --- |
| The action is refused | Send the reason and the bound back to the model with a new snapshot. |
| Refused twice in a row | Go to unsure. |
| The lease ends during a move | The robot's gateway, a program on the Hive desktop, stops the robot. |

**It is done when:** Every action has one log line: sent, clamped, refused or stopped, with the bound and the limits version.

**Still open**

- All cap values are starting guesses until calibration measures them.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [Pydantic](https://github.com/pydantic/pydantic) | Checks the shape, unit and frame of each value. |  | MIT | Desktop CPU | Generate the models from the package. |
| [nav2_map_server](https://github.com/ros-navigation/navigation2) | Holds the map and the keep-out mask that the gate reads. | 1.3.14 | Apache-2.0 and BSD-3-Clause | Desktop CPU | Write the keep-out mask for home base, the drone's start spot and the walls. |
| [Nav2 keepout filter](https://github.com/ros-navigation/navigation2) | Blocks marked cells of the map, so the path planner obeys the same zones as the gate. | 1.3.14 | Apache-2.0 and BSD-3-Clause | Desktop CPU | Configure it in the costmap file and publish our mask. |
| [MoveIt 2 planning scene](https://github.com/moveit/moveit2) | Checks arm joints and arm collisions before a move. | 2.12.4 | BSD-3-Clause | Desktop CPU | Needs the arm description and its collision shapes. |
| [Pinocchio](https://github.com/stack-of-tasks/pinocchio) | Works out where the arm tip will be, for the joint, step and work-box checks. | 4.1.0 | BSD-2-Clause | Desktop CPU | Load the arm description and write the work-box check. |

### Move aside for another robot

One path checker on the desktop watches all planned paths. When a moving robot would run into an idle one, the mover pauses first. The idle robot then steps aside by code, without asking a model. The Executive passes the permit to move from one robot to the other, so only one robot ever moves.

**Where it runs:** Hive desktop: one shared path checker, and the agent of the idle robot.

**How it works**

1. Every robot publishes its path before it moves. No path, no move.
2. The checker runs about twice a second. It slides each robot's footprint plus a margin along its path, about 20 seconds ahead.
3. On a conflict the moving robot pauses and both agents report it.
4. The Executive takes the motion lease from the mover and gives it to the idle robot.
5. Code picks the nearest free place outside all paths. The move goes through the gate like any other.
6. When the idle robot has stopped there, the Executive gives the lease back and the first robot goes on.
7. A robot in the middle of a task does not move aside. It only reports.
8. After two such moves for one conflict, report stuck to the Executive.

**Rules**

- These never move aside: a robot under manual control, a stopped robot, the pair in a handoff, a landed drone.
- The mover pauses before the idle robot starts.
- Moving aside does not count as a failed try.
- Part of version 1: it is ready before the whole mission runs. Still, only one robot moves at a time.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Check rate | about 2 per second | guess |
| Look ahead | about 20 s | guess |
| Moves aside per conflict | at most 2 | worked out |

**When something fails**

| If | Then |
| --- | --- |
| There is no free place | The mover plans another way, or the Executive changes the order. |
| The idle robot may not move | The mover plans around it. |

**It is done when:** The two paths no longer cross, the idle robot stands still, and the first robot has the permit again.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [Nav2 planner](https://github.com/ros-navigation/navigation2) | Plans the path to the free place. | 1.3.14 | Apache-2.0 | Desktop CPU | Call it with the paths of the other robots marked as blocked. |
| [Nav2 costmap](https://github.com/ros-navigation/navigation2) | Shows which places are free after the other paths are marked. | 1.3.14 | Apache-2.0 and BSD-3-Clause | Desktop CPU | Mark the swept paths plus margin in the map. |

### No model answer for 3 minutes

The agent depends on a model on the campus network, which can be slow or gone. Hive counts from the moment the request is sent. After 3 minutes without a complete answer the model counts as quiet. There is no backup model.

**Where it runs:** Hive desktop, in the robot's agent process.

**How it works**

1. At 90 seconds show the step as slow in the app. Do nothing else.
2. At 3 minutes without a complete answer, thinking included, cancel the request.
3. Rover and mule: stay stopped. The arm keeps holding what it holds.
4. Drone: do not wait that long in the air. After 2 minutes of hover it lands and reports. That ends the task, and a new flight needs a new "Pilot ready".
5. Take a fresh snapshot and ask the same model once more.
6. An answer comes: go on as normal.
7. Still quiet after another 3 minutes: report degraded, stay in the hold and wait for the project lead.

**Rules**

- No backup model, no backup key.
- An outage does not count as a failed try.
- The robot never moves on an old answer.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Slow | 90 s | worked out |
| Quiet | 3 min with no complete answer |  |
| Ask again | once |  |
| Drone hover | 2 min per step, then land |  |

**When something fails**

| If | Then |
| --- | --- |
| The campus network is down | Same rule for every robot. The mission is suspended when the repeat stays quiet too, or when the planner is silent for 3 minutes. |
| An answer arrives after the cancel | Throw it away. |

**It is done when:** The robot is stopped or landed, and the app shows degraded or the loop runs again.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [AnyIO](https://github.com/agronholm/anyio) | Runs the clock around the model call and cancels it. | 4.16.0 | MIT | Desktop CPU | Set the marks at 90 s and 3 minutes. |

## Act

### Run a skill

A skill is a tested piece of code that does one whole job. The model chooses the skill and its goal; the code does the steering. Wheeled robots use Nav2, the standard ROS 2 navigation package. The arm uses MoveIt, the standard ROS 2 arm planner. The drone uses position steps sent through PX4, its flight software.

**Where it runs:** Hive desktop: Nav2, MoveIt and the drone gateway. Only the gateway talks to the robot.

**How it works**

1. Check the skill's preconditions again, just before it starts.
2. Rover and mule: ask Nav2 for a path, check that path against the keep-out zones and other robots, publish it, then follow it.
3. Rover and mule: publish the path again at least once a second. If something blocks it, ask for a new path and check that one too. Nav2's own recovery moves are not used, because they would go around the gate.
4. Rover mapping lap: at the start of a mission, drive around the arena so shared perception can build the map. Code lists the open edges of the map, the agent picks one, and this skill drives there, again and again until none is left.
5. Rover pick: stop at a standoff, collect LiDAR for a few seconds, remove the floor, group the points and fit a rectangle to the box top.
6. Rover pick: compare the short side plus twice the clearance with the gripper opening. Then line the rover up with one side of the box (within about 6 degrees and 7 mm), reach in from the front with level jaws, look with the wrist camera, correct, and close.
7. Rover place: plan to the mule's deck, open the gripper, move back, and leave the arm still for the look.
8. Drone take-off: check the pilot and failsafe settings, stream the current position, switch to Offboard mode, arm, then climb in capped steps. PX4's own Takeoff mode is not used, because it ends in Hold.
9. Drone search: the drone is told "look for it in this room". It can be any room. The drone gets no corners, no size and never the place of a box. It sees the walls with the front camera and the floor with the down camera, and works out from them and from its own tracking where it is. The model looks around with both cameras, flies over what looks red and checks it from above. Code only keeps the record of what was seen. When the whole room was seen without a find, report no box.
10. Drone landing: fly to its start spot and command Land.
11. Watch the action in code all the time. Stop it on a timeout, a tripped monitor, a lost lease or a cancel.
12. Report how it ended. This is only a claim; the look that follows decides.
13. Mule docking: from about 0.3 m, creep nose first toward the rover's front, where its arm is, until the gap is about 70 mm, measured with the mule's own LiDAR.

**Rules**

- Every accepted goal must be safe to finish with no link.
- The rover arm does not move while the base drives.
- Drone: never PX4 Hold mode. Holding is a stream of position setpoints.
- Drone: at most 2 minutes of hover per step, then land.
- A mode change Hive did not order means a person took over. The agent stops commanding.
- Before take-off, read the pilot radio and failsafe settings. Refuse to fly if one is wrong. Hive never writes them.
- A safety pilot with a radio transmitter stands by at every flight.
- After a takeover, only an action in the app hands control back. The agent then plans again from fresh data.
- If the Executive goes silent, the robot goes on only until its right to move runs out, 3 s at most. Then it holds and reports.
- A right that was revoked, given back or ran out never counts again under the same id. A late renewal gets HTTP 409, because another robot may have the right to move by then.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Path published again while driving | at least once a second, and after every new plan | worked out |
| Drone setpoints | 20 per second | worked out |
| Drone hover | at most 120 s per step |  |
| Search rounds | 2, then no box |  |
| PX4 setpoint-loss limit | 1.0 s, then Land | worked out |
| Arm segment | about 0.5 s | worked out |
| Pilot radio settings needed | COM_RC_IN_MODE 0, NAV_RCL_ACT 3 (Land), COM_RCL_EXCEPT 0 | worked out |
| Lost-command settings needed | COM_OBL_RC_ACT 4 (Land), COM_OF_LOSS_T 1 s | worked out |
| Lost ground-station settings needed | NAV_DLL_ACT 3 (Land), COM_DL_LOSS_T 5 s, COM_DLL_EXCEPT 0 | worked out |
| Other settings needed | COM_HOME_EN 0, MAN_OVERRIDE_SPD above 0 (default 1; 0 lets any stick movement take over, below 0 switches it off), kill and mode switches assigned | worked out |

**When something fails**

| If | Then |
| --- | --- |
| No path exists | End with PATH_BLOCKED and the blocking place. |
| The box is wider than the gripper | Refuse before the arm moves, with both widths. |
| The drone loses its setpoints for 1 second | PX4 lands by itself. |
| A person takes over | Stop the skill and report manual override. |
| The gateway program freezes | Its position targets stop, and PX4 lands the drone after 1.0 s. The missing heartbeat is a second trigger, about 7 seconds after the freeze. |
| The drone's position source drops out | PX4 descends and the drone may drift. The safety pilot takes over. |

**It is done when:** The action has ended, by itself or by a stop, and the robot is still or hovering.

**Still open**

- The arm (SO-ARM-102, whose ROS 2 driver has only run with simulated motors), the gripper and the drone are not built. Their configurations wait for the first bench tests.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [Nav2 planner and controller](https://github.com/ros-navigation/navigation2) | Plans a path and follows it. | 1.3.14 | Apache-2.0, with some LGPL-2.1 parts | Desktop CPU | One configuration file per robot. Call ComputePathToPose and FollowPath from our code, not NavigateToPose. |
| [Nav2 costmap layers](https://github.com/ros-navigation/navigation2) | Marks obstacles from the LiDAR and widens them by the robot size. | 1.3.14 | Apache-2.0 and BSD-3-Clause | Desktop CPU | Set the footprint, the obstacle and inflation layers, and the LiDAR topic for each robot. |
| [MoveIt 2](https://github.com/moveit/moveit2) | Plans arm moves without collisions. | 2.12.4 | BSD-3-Clause | Desktop CPU | Write the arm configuration. Add the box and the mule deck as collision objects. |
| [MoveIt Task Constructor](https://github.com/moveit/moveit_task_constructor) | Builds the pick and place sequence for a reach from the front with level jaws. | 0.1.8 | BSD-3-Clause | Desktop CPU | Write one pick task and one place task for the fitted box. |
| [ros2_controllers](https://github.com/ros-controls/ros2_controllers) | Run the arm path and the gripper. They are part of the rover's own stack. | 4.43.1 | Apache-2.0 | Rover's own computer | Turn on the command timeout, which is off by default for arm paths. Send segments of about 0.5 s. |
| [MAVSDK](https://github.com/mavlink/MAVSDK) | Sends drone position setpoints, take-off, arm and Land. | 4.7.0 | BSD-3-Clause | Desktop CPU | Write the drone gateway around it: our setpoint loop at 20 Hz, our limits and our stop latch. |
| [py_trees_ros](https://github.com/splintered-reality/py_trees_ros) | Runs skills made of several parts, such as pick. | 2.6.0 | BSD-3-Clause | Desktop CPU | Write one small tree per composite skill. |
| [rclpy](https://github.com/ros2/rclpy) | Starts, watches and cancels single robot actions. | 7.1.13 | Apache-2.0 | Desktop CPU, ROS 2 Jazzy | Write one action client per granted skill, generated from the package. |
| [Floor removal (Open3D segment_plane, RANSAC)](https://github.com/isl-org/Open3D) | Finds the floor plane in the LiDAR points and removes it. | 0.20.0 | MIT | Desktop CPU | Set the distance tolerance from recorded lab scans. |
| [Patchwork++](https://github.com/url-kaist/patchwork-plusplus) | Removes an uneven floor, if the plane fit is not enough. | 1.4.1 | BSD-2-Clause | Desktop CPU | Use only if the plane fit fails on the lab floor. |
| [Clustering (Open3D cluster_dbscan)](https://github.com/isl-org/Open3D) | Groups the remaining points into objects and keeps box-sized groups. | 0.20.0 | MIT | Desktop CPU | Set the group distance and the box size range. |
| [Rectangle fit (OpenCV minAreaRect)](https://github.com/opencv/opencv) | Fits the smallest rectangle to the box top: center, yaw and short side. | 4.11.0 | Apache-2.0 | Desktop CPU | Feed it the top-layer points projected onto the floor plane. |
| [PX4](https://github.com/PX4/PX4-Autopilot) | The drone's flight software. It holds the drone at each position setpoint and lands it. | 1.18.0 | BSD-3-Clause | The drone's flight controller | The team sets the failsafe settings. Hive only reads them. |
| [mavlink-router](https://github.com/mavlink-router/mavlink-router) | Passes MAVLink messages between the desktop and the flight controller. |  | Apache-2.0 | The drone's onboard computer | The team sets one UDP port for the desktop and one serial port for PX4. |
| [parallel_gripper_controller](https://github.com/ros-controls/ros2_controllers) | Opens and closes the gripper, and reports a stall. Part of the rover's own stack. | 4.43.1 | Apache-2.0 | Rover's own computer | Set the gripper joint, the stall speed and the stall time. |
| [frontier_exploration_ros2 (its C++ library only)](https://github.com/mertgulerx/frontier_exploration_ros2) | Gives the agent the list of places where the map still has open edges. | 1.6.2 | Apache-2.0 | Desktop CPU | Link only the core library and leave its own node out, because that node sends goals straight to Nav2 and around the gate. |

### Run a short direct move

Some corrections are too small for a skill: the last half meter to a box, lining up with the mule, a small shift of the drone. The model may drive the robot itself for these, in short capped pieces. Each piece ends by itself. The model never streams motor values.

**Where it runs:** Hive desktop. The agent's body server makes the move; the robot's gateway sends it.

**How it works**

1. Rover and mule: drive(speed, turn, time). Our code sends that speed many times a second until the time is up, then sends zero.
2. Mule: no camera, so the model steers by the LiDAR drawing. Most mule moves should be skills.
3. Drone: fly_step(x, y, z, yaw). The gateway moves the position setpoint to the new point and keeps streaming it.
4. Rover arm: arm_step(x, y, z, turn). It goes out as one short arm path, with the base standing still.
5. Before the first command and all through the move, check that the lease is alive and the mode is automatic.
6. Stop early if a monitor trips, an obstacle is too close or a cancel arrives.
7. End the move at its own time limit even if nothing else happens, then go and look.

**Rules**

- Skills first. Direct moves are for short corrections.
- One move, then stop and look.
- The robot always stops when the time is up.
- Many direct moves with no progress mean unsure.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Wheels | creep speed, 2 s, 0.3 m, 45 degrees | guess |
| Drone | 0.5 m and 30 degrees | guess |
| Arm | 2 cm and 10 degrees | guess |
| Command life without renewal | 1 to 2 s | guess |
| Direct moves in a row without progress before "unsure" | 3 moves | guess |

**When something fails**

| If | Then |
| --- | --- |
| The agent process dies during a move | Wheels: commands stop, and the robot stops by its timeouts. The drone gateway holds position, for at most 2 minutes, then lands. |
| The robot moved much less than asked | The look shows it. The next snapshot carries both numbers. |

**It is done when:** The robot stands still or hovers, and the measured move is recorded next to the asked one.

**Still open**

- The cap values are start values until calibration.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [rclpy](https://github.com/ros2/rclpy) | Publishes the capped speed on the agent input of the wheel chain. | 7.1.13 | Apache-2.0 | Desktop CPU, ROS 2 Jazzy | Write a small timed publisher that always ends with zero. |
| [MAVSDK](https://github.com/mavlink/MAVSDK) | Streams the drone position setpoint. | 4.7.0 | BSD-3-Clause | Desktop CPU | Write the drone gateway around it: our setpoint loop at 20 Hz, our limits and our stop latch. |
| [joint_trajectory_controller](https://github.com/ros-controls/ros2_controllers) | Follows the short arm path. Part of the rover's own stack. | 4.43.1 | Apache-2.0 | Rover's own computer | Set its command timeout and path tolerance. |

### Reflex chain in front of the wheels

Every wheel command for the rover and the mule goes through the same chain, whether it comes from a person, Nav2 or the model. The first parts run on the desktop. The last obstacle check and the last timeout run on the robot itself, so they work even when Wi-Fi drops. The drone and the arm do not use this chain.

**Where it runs:** Desktop: twist_mux, velocity_smoother and gateway. Robot's own stack: collision_monitor and wheel controller. Hive installs nothing there.

**How it works**

1. Three inputs arrive on the desktop: manual, Nav2 and agent. twist_mux lets one through, and manual wins.
2. An input that is silent for 0.5 seconds drops out. If all are silent, twist_mux sends nothing.
3. velocity_smoother limits how fast speed and turning may change. When its input stops, it repeats the last command until its own timeout, then ramps down to zero.
4. The robot's gateway checks the stop latch (a stop stays on until a re-arm). It applies the last limits to every source, manual and navigation included: the speed level's cap (wheels: 0.1 to 0.4 m/s), the creep cap and the refusal to reverse blind. It is the only program that writes to the robot, 20 times a second.
5. The command crosses Wi-Fi to the robot's own autonomy input as a time-stamped speed message. The robot's own command picker (mux) chooses between it and the robot's other inputs.
6. On the robot, collision_monitor compares the LiDAR with zones around the body, and slows or stops the wheels.
7. The wheel controller has its own timeout. No fresh command means zero speed.
8. Drone: no such chain. The gateway keeps each setpoint away from the walls that the robots have seen. There is no obstacle stop in the air.
9. Arm: no such chain. It has joint limits, step limits, a work box and its own timeout.

**Rules**

- One command source at a time.
- Manual commands go through the obstacle stop too.
- The gateway is the only writer to a robot.
- twist_mux does not send a zero when it goes silent, so the later timeouts must work.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Input timeout | 0.5 s each | worked out |
| Gateway rate | 20 per second | worked out |
| Smoother timeout | 0.5 s (the default is 1.0 s) | worked out |
| LiDAR timeout on the mule | 0.3 s (the default is 2.0 s) | worked out |
| Stop zone at creep | footprint plus 0.05 m | guess |
| Wheel controller timeout | 0.5 s (its default) | checked |
| Link counts as lost | 1.0 s without data from the robot | worked out |

**When something fails**

| If | Then |
| --- | --- |
| Wi-Fi drops | The robot stops by its own timeout, and its obstacle stop still works. After 1.0 s the gateway latches a stop, and only the operator can release it. |
| LiDAR data gets old | collision_monitor stops the wheels. |
| The chain trips | The agent gets a trip event. Two in a row mean unsure. |

**It is done when:** An obstacle placed in the path stops the wheels, for manual and agent commands alike, also with Wi-Fi cut.

**Still open**

- The sizes of the zones are start values. Tests on the real robots can change them.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [twist_mux](https://github.com/ros-teleop/twist_mux) | Picks one of the three speed inputs by priority. | 4.5.0 | Apache-2.0 | Desktop CPU | Write a file per robot with three inputs, 0.5 s each, manual highest. |
| [Nav2 velocity smoother](https://github.com/ros-navigation/navigation2) | Limits acceleration, and sends zero when its input goes silent. | 1.3.14 | Apache-2.0 | Desktop CPU | Set CLOSED_LOOP, the speed and acceleration limits, and velocity_timeout to 0.5 s. |
| [Nav2 collision monitor](https://github.com/ros-navigation/navigation2) | Stops or slows the wheels when the LiDAR sees something inside a zone. | 1.3.14 | Apache-2.0 | Robot's own computer | Set stop and slow zones from the robot's footprint, and the LiDAR timeout. It ships with the robot's own stack. |
| [diff_drive_controller](https://github.com/ros-controls/ros2_controllers) | Turns the speed into wheel speeds and stops on old commands. | 4.43.1 | Apache-2.0 | Robot's own computer | Set wheel size, limits and the 0.5 s timeout. Part of the robot's own stack. |
| [domain_bridge](https://github.com/ros2/domain_bridge) | Library inside each gateway. It carries topics between the desktop bus and the robot's own bus. | 0.5.0 | Apache-2.0 | Desktop CPU | Use it as a library in the gateway and rename topics to start with the robot name, such as /rover_01/. |

## Check

### Stop and see what really happened

A finished command proves nothing. After every action the robot stops, waits a moment and looks. Code compares the asked move with the measured one and runs the perception tools the task needs. What it sees goes to the shared map as an observation, with the robot, the sensor and the time.

**Where it runs:** Hive desktop. Light tools run on the CPU. The detector runs in shared perception on the desktop's RTX 3060.

**How it works**

1. Wait until the robot is still and has settled. The drone holds its hover point.
2. Take data captured after the action ended. Older frames are thrown away.
3. Compare asked with measured: distance, turn, arm tip, gripper width.
4. Rover: read gripper width and stall, look through the wrist camera, and check obstacles.
5. Mule: compare wheel travel with the LiDAR match, to notice slipping wheels.
6. Drone: check position validity, drift from the hover point, and the color frame.
7. Run the tools the step needs: color_mask, lift_to_3d, lidar_box_fit, top_face_rect, gripper_state, deck_occupancy, region_empty or detect.
8. Each tool returns ok, unknown or refused, with a reason, the capture time, the age and a link to the picture or points.
9. Send observations to the shared map. Send only what was seen, never what was commanded.

**Rules**

- A result code is never proof.
- Stop first, then take the frame.
- The agent writes observations, never wishes.
- A tool that cannot judge says unknown. It does not guess.
- Picked to fill a gap: the agent's color check works in HSV, like the red filter of shared perception, so both judge red in the same way.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Settling time after an action | not set; measured in calibration | guess |

**When something fails**

| If | Then |
| --- | --- |
| A stream is stale | Return unknown and hold. |
| Asked and measured differ a lot | Mark drift or slip, and show both numbers in the next snapshot. |

**It is done when:** Data captured after the action exists, each result has a time and an observation id, and the shared map has them.

**Still open**

- The thresholds wait for recorded frames from the lab.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [Color mask (OpenCV, HSV)](https://github.com/opencv/opencv) | Marks red pixels. Red needs two hue ranges, a color-strength floor and a brightness floor. | 4.11.0 | Apache-2.0 | Desktop CPU | Set the thresholds on recorded lab frames. |
| OmDet-Turbo | Finds boxes by name in a camera frame. Shared perception runs it; the agent asks for it. |  | Apache-2.0 | Desktop RTX 3060 | Nothing in the model. Called through shared perception. |
| [Floor removal (Open3D segment_plane, RANSAC)](https://github.com/isl-org/Open3D) | Finds and removes the floor plane. | 0.20.0 | MIT | Desktop CPU | Set the tolerance on recorded scans. |
| [Clustering (Open3D cluster_dbscan)](https://github.com/isl-org/Open3D) | Groups points into objects, for box fit and deck check. | 0.20.0 | MIT | Desktop CPU | Set the group distance and size range. |
| [Rectangle fit (OpenCV minAreaRect)](https://github.com/opencv/opencv) | Fits the top of the box in the wrist picture or in the points. | 4.11.0 | Apache-2.0 | Desktop CPU | Use the known top height to turn pixels into meters. |
| [slam_toolbox](https://github.com/SteveMacenski/slam_toolbox) | Gives the LiDAR-matched pose that the slip check compares with the wheels. | 2.8.5 | LGPL-2.1 | Desktop CPU | Nothing here; shared perception owns the map. |
| [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) | Gives every tool result one typed shape. | 2.4.1 | MIT | Desktop CPU | Define hive.tool_result/v1 as the output shape. |
| [PCL](https://github.com/PointCloudLibrary/pcl) | The same point tools in C++, if the Python version is too slow. |  | BSD-3-Clause | Desktop CPU | Use only if needed. |

### Is the task proved?

Models often say done when it is not true. So code decides, with data captured after the action ended. Each kind of task has its own list of checks. If the data is not enough, the answer is unproven, which is not the same as failed.

**Where it runs:** Hive desktop, in the robot's agent process.

**How it works**

1. Take the success test from the goal, such as held(box, gripper) or on(box, mule deck).
2. Drop every observation captured before the action ended plus the settling time, and every one that is too old.
3. Found: at least two fresh views from different places, a red area on a box-sized shape in the depth data (a detected box supports it but is not needed), the right size from depth, a small enough position error, and exactly one red candidate.
4. Picked: the gripper stalled wider than its empty closed width, the wrist picture shows the box, and the old spot on the floor is empty.
5. Loaded: after release the arm moves back, and the rover's wrist camera sees the box on the deck. The drone looks only if that is not enough.
6. Lost box: if the deck is empty at home base, the box fell off on the way. The Executive sends the drone to search, and pick, load and carry repeat.
7. If this body cannot see the result, the Executive asks another robot to look. That robot sends back what it saw, and the same check runs on it.
8. Delivered: the drone's color camera sees the red box inside home base.
9. Arrived: the measured pose is within tolerance of the goal, and the robot stands still.
10. Drone: take the proof frames, fly back and land first. The slow judging happens on the ground.
11. Write a hive.proof/v1 record with each check, its value, its threshold, where the threshold comes from, and the verdict.

**Rules**

- Only code can say proved.
- No model can turn unproven into proved.
- Every observation is newer than the end of the action.
- Unproven leads to another look. It does not use up a try.
- The box detector may support "found" but never blocks it.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Views needed for found | 2 or more, from different places |  |
| False "done" in a public drone test | about half of the failures in 1,010 simulated flights |  |
| Full judging time | about 170 s, longer than the 120 s hover | worked out |

**When something fails**

| If | Then |
| --- | --- |
| Two red candidates | Unproven. Look again from another place. |
| The gripper cannot report a stall | Use the one held check that this gripper supports. |
| The box is seen on the floor after a pick | Failed. Go to the retry question. |

**It is done when:** A proof record exists with a verdict and the ids of fresh observations.

**Still open**

- The proof that a box is held is chosen: a stall, the jaw gap and the effort. Its numbers wait for the bench.
- Thresholds wait for lab data.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [Red-in-box check (OpenCV color mask)](https://github.com/opencv/opencv) | Checks for red inside the detected box. Exposure and white balance are locked on the drone camera. | 4.11.0 | Apache-2.0 | Desktop CPU | Set thresholds from lab frames at the take-off spot. |
| [Depth size gate](https://github.com/opencv/opencv) | Rejects red things that are not box-sized. Written by us on aligned depth. | 4.11.0 | Apache-2.0 | Desktop CPU | Write the size check from the depth frame and the camera values. |
| [Position-error gate](https://github.com/opencv/opencv) | Needs the 95 % error radius under half the distance to the next box. Written by us; OpenCV supplies only the matrix maths. | 4.11.0 | Apache-2.0 | Desktop CPU | Write the check on the covariance from shared perception. |
| [parallel_gripper_controller](https://github.com/ros-controls/ros2_controllers) | Reports gripper position and stall. Part of the rover's own stack. | 4.43.1 | Apache-2.0 | Rover's own computer | Needs a gripper that reports position. Set the stall speed and time. |
| [Pydantic](https://github.com/pydantic/pydantic) | Holds the proof record in one strict shape. |  | MIT | Desktop CPU | Write the hive.proof/v1 model. |

### A second model may veto

Code checks can be fooled, so a second model looks at the same pictures. It answers a simple yes or no question, such as 'is the box on the deck?'. A no turns proved into unproven. A yes changes nothing.

**Where it runs:** Called from the Hive desktop. d3-mini runs on Virginia Tech ARC, GPT-6 Sol behind HokieAI.

**How it works**

1. At every commit point (grasp, release, place, done), send the proof picture and one yes or no question to d3-mini, the small veto model on ARC, the university's computing service.
2. Read its score in three bands: veto, unsure and pass.
3. Until about 50 labeled pictures exist for a check, the first no only means: take a fresh look.
4. A second no on a fresh view is a veto.
5. At done, also send the pictures to GPT-6 Sol through HokieAI, the university's AI service.
6. A veto or an unsure changes the verdict to unproven, and the agent goes to unsure.
7. If nobody objects and this was the last step, the task is done. If not, go on with the next step.
8. Drone: for "found", the small model looks while the drone hovers. At done, both models look only after it has landed, because the full check takes longer than it may hover. If the check rejects done, the drone flies again.

**Rules**

- The judge can only take a proof away.
- The judge is a different model from the one that decides.
- A judge that does not answer means unproven.
- No other model steps in for it.
- The veto also runs where code already proved the result and the three answers were skipped.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Labeled pictures before the score counts | about 50 per check |  |
| Missions with a wrong veto | 57 %, if 10 % of its answers over 8 checks are a wrong no | worked out |
| Full chain at done | about 170 s | worked out |

**When something fails**

| If | Then |
| --- | --- |
| The judge says no once, early on | Look again from a fresh view. |
| The judge says no twice | Unproven. Go to unsure. |
| The judge does not answer | Treat it as unproven and hold. |

**It is done when:** Each commit point has a stored answer from the judge next to its proof.

**Still open**

- The bands need our own labeled pictures.
- HokieAI does not say whether its API takes pictures. The first real call shows it.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| d3-mini | Answers yes or no about a picture, with a score. |  | Apache-2.0 | ARC's GPUs; none of ours | Write one question per check. Set the bands on our own labeled pictures. |
| GPT-6 Sol through HokieAI | Second look at done. |  | Closed model, used as a service |  | Write a small client. HokieAI shows the address (Endpoint URL) and the key when the API project is made. |
| [HTTPX](https://github.com/encode/httpx) | Sends the picture and the question. | 0.29.0 | BSD-3-Clause | Desktop CPU | Write one small client per service, with our own deadline. |

## Finish

### Is there a new idea left to try?

When something fails, the agent may try again, but not forever. Code offers a short menu of approaches for each reason. It counts each try by its kind and its rough settings, so a tiny change does not pass as a new idea. There is no time limit. The agent stops when it has no new idea.

**Where it runs:** Hive desktop, in the robot's agent process.

**How it works**

1. Name the reason: path blocked, grasp failed, object not found, object lost, and so on.
2. Turn the failed try into a signature: the kind of approach plus rough bins, such as the face gripped, the yaw range and the side.
3. Count it. A signature is spent after 2 failures. After the third failed try of one step the task goes back to the Executive, with the list of what was tried.
4. Path blocked: plan around the failed spot, take a detour, come from the other side, make short moves, or ask for a fresh view.
5. Grasp failed: take another face or angle, move the base, or look first. If that look shows the box gone, report "object lost", not "grasp failed".
6. Object not found: take a new viewpoint, or ask for another robot's view.
7. Show the model the menu with the spent entries crossed out and a short list of what happened.
8. If it proposes a spent idea, refuse once with the summary. A second spent idea, or the words 'no new idea', ends the task as failed.
9. Set the counts back to zero only when a step of the task is proved, and only once per step.

**Rules**

- These do not count as tries: a gate refusal, a wait, moving aside, a model outage, an unproven result, and a move cut by a short Wi-Fi gap. After such a gap the agent looks first, then goes on.
- The same try is allowed again only if it made measured progress or has failed just once.
- After a safety stop or a manual takeover the agent never retries by itself.
- A broken sensor or motor is reported at once.
- Something physically impossible fails at once.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Same thing | spent after 2 failures |  |
| Failed tries of one step | 3, then back to the Executive |  |
| Time limit | none |  |
| Same grasp: gripper turn within | 45 degrees | guess |
| Same path failure: within | 0.5 m | guess |
| Same view: within | 0.5 m and 45 degrees | guess |
| Stuck timer: no event for | 600 s, then it only reports "stuck" | guess |

**When something fails**

| If | Then |
| --- | --- |
| Nothing on the menu is left | Report failed with the full list of what was tried. |
| A wait never ends | One long backstop timer reports the robot as stuck. |

**It is done when:** The next try is new or still allowed, or the task has failed with a full list of tries.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [SQLite](https://github.com/sqlite/sqlite) | Keeps the counts, so a restart does not forget them. |  | Public domain |  | Write one table for tries and one for counts. |
| [Nav2 keepout filter](https://github.com/ros-navigation/navigation2) | Blocks a small disc at the spot where the path failed, so the new path goes elsewhere. | 1.3.14 | Apache-2.0 and BSD-3-Clause | Desktop CPU | Publish a mask with the disc and remove it when the step is proved. |

### Unsure: look, hover or creep

Being unsure is a normal state with its own rules. Code decides when it starts; the model can also say it. The robot may do safe things to learn more, but it may not grasp, release, place or claim done. If looking does not help, it asks the Executive.

**Where it runs:** Hive desktop, in the robot's agent process.

**How it works**

1. Start when one of these is true: more than one candidate; a key fact seen once, by one robot or too long ago; result unproven; sources disagree; position too uncertain; two blocks in a row; three answers disagree; this body cannot check the goal.
2. Write down the question: what is known, what is unknown, and what would settle it.
3. Rover: stop, turn the wrist camera, or creep to a better viewing distance.
4. Mule: stop, wait for more LiDAR, or creep where the map is clear. Ask for another robot's view, since it has no camera.
5. Drone: hover and look, or fly one small step for a new angle. At most 2 minutes per step.
6. Ask the shared map for another robot's view if this body cannot see it.
7. If a look settles it, go back to the normal loop.
8. If not, hold and send input_required with a question of kind unsure, the candidates, what was tried and what would help.
9. Wait for the answer. Ground robots hold. A flying drone hovers for at most 2 minutes, then lands at its start spot.
10. The answer clears things up or says retry: take a fresh snapshot and go on. It says give up: report failed with UNRESOLVED_UNCERTAINTY.

**Rules**

- Allowed: look, turn the camera, hover, creep.
- Not allowed: grasp, release, place, claim done.
- Looking again does not count as a failed try.
- A question has no time limit. The robot just stays safe.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Drone hover | 2 minutes per step, then land |  |
| Time limit on a question | none |  |
| Too old as proof of a task: color, "on", "in zone" | over 300 s; "held" needs a gripper reading under 1 s old; a stored "red" does not expire | guess |
| Too old: a box position used for planning | over 600 s; then scan again first | guess |
| Too old: a robot's own pose or state | over 3 s | guess |
| Too uncertain: one-sigma error of a box position | over 0.13 m | guess |

**When something fails**

| If | Then |
| --- | --- |
| Two boxes look equally likely | Send both candidates with pictures to the Executive. |
| No other robot can look | Ask the person through the Executive. |

**It is done when:** Either a fresh look settled the question, or the Executive has a clear question and the robot is holding.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [HTTPX](https://github.com/encode/httpx) | Asks shared perception for another view. | 0.29.0 | BSD-3-Clause | Desktop CPU | Write the call for an extra look. |
| [Position uncertainty gate](https://github.com/numpy/numpy) | Starts unsure when the covariance, a measure of position error, is above its bound. Written by us; NumPy does the maths. |  | BSD-3-Clause | Desktop CPU | Write the check and take the bound from the constants list. |

### Report done, or failed with the reason

Every accepted goal ends in one clear result. Done always carries the proof record. Failed carries a fixed reason code, the evidence, what was tried and a suggestion, so the Executive can recover without guessing. The robot stays in a safe hold after it reports.

**Where it runs:** Hive desktop, from the agent to the Executive over HTTP and SSE on the same computer.

**How it works**

1. Bring the robot to a safe state: wheels stopped, arm holding, drone landed or on its way to its start spot.
2. Done: send completed with the hive.proof/v1 record, which names the checks, observation ids, robot, sensor, time and package hash.
3. Failed: pick one reason code from the fixed list.
4. If the Executive could still help, do not fail yet: send input_required with a question of kind retriable. It answers retry or give up.
5. Canceled is its own ending. It is neither done nor failed.
6. Add what was tried with its evidence, what is known, what is missing and a suggestion. The code alone tells the Executive who may try again.
7. Write the result to the journal first, then send it on the event stream.
8. If the Executive was not listening, it reconnects and gets the missed events by their number.
9. Give back the motion lease when the robot is still. Then wait for the next goal.

**Rules**

- Never report done without a proof record.
- Say what is not known.
- The Executive owns facts that need more than one robot, such as the finished handoff.
- Reason codes: PATH_BLOCKED, OBJECT_NOT_FOUND, GRASP_FAILED, OBJECT_LOST, LIMIT_WOULD_BE_EXCEEDED, SKILL_NOT_GRANTED, SKILL_PAUSED, PRECONDITION_MISSING, STALE_SENSOR, LINK_LOST, PROOF_FAILED, MANUAL_OVERRIDE, SAFETY_STOP, MODEL_OUTAGE, UNRESOLVED_UNCERTAINTY, TIMEOUT, BUDGET_SPENT, BATTERY_LOW.
- TIMEOUT means that one move or skill reached its own time limit and its result is not clear. It never means that a task took long. The project lead decided that a task has no time limit.
- Three more codes: MOTOR_FAULT, NO_SAFE_STATE (sent before anything else) and RECORD_FAILED. The shared list gives each code one recovery class.

**When something fails**

| If | Then |
| --- | --- |
| The Executive is not connected | Keep the result in the journal and send it after the reconnect. |
| The robot cannot reach a safe state | Report that first, as its own reason. |

**It is done when:** The Executive has stored one final result for the attempt, with proof or with a reason.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [FastAPI](https://github.com/fastapi/fastapi) | Sends the result as an event and answers a status question by attempt id. | 0.168.4 | MIT | Desktop CPU | Write the status and proof events, numbered for replay. |
| [Pydantic](https://github.com/pydantic/pydantic) | Keeps the result in one strict shape. |  | MIT | Desktop CPU | Write the result model and the fixed list of reason codes. |

### The agent's own record

Each agent writes what it did to its own database file. The chat with the model is not the memory; this record is. After a crash the agent reads it, looks at the world again and tells the Executive where things stand. The same record feeds the replay view.

**Where it runs:** Hive desktop, one SQLite file per robot plus MCAP files on disk.

**How it works**

1. Write before acting: goal, step number, chosen action and package hash.
2. Write after acting: result code, measured move and observation ids.
3. Write one line per gate check, with the cap that acted and the limits version.
4. Number every event. The Executive can ask for all events after the last one it saw.
5. After a restart: mark a running action as unknown, start a new run number, and stay still. Read the rights it held from this record, and name them in the first message.
6. Look at the world again, then report the state to the Executive.
7. Record the robot's streams of every run in an MCAP file, a common robot log format, and link it by time.
8. Write each call to a model as one line in the mission folder: what the model saw, its pictures, its answer and the times.

**Rules**

- The record is written before the robot moves.
- After a restart, an action that was running is unknown, not done and not failed.
- Only the agent writes its own record.
- After its own restart the agent reports what it was doing and waits. It never goes on by itself.

**When something fails**

| If | Then |
| --- | --- |
| The disk is full or the write fails | Do not move. Report it. |
| The agent restarts while a box is held | Hold, look again and report. Never open the gripper. |

**It is done when:** After a forced restart the agent reports the right goal, step and try counts without moving.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [SQLite](https://github.com/sqlite/sqlite) | Holds goals, steps, events and try counts. |  | Public domain |  | Write the tables and a small module. Write to disk before each action. |
| [rosbag2 with MCAP storage](https://github.com/ros2/rosbag2) | Records the robot's streams during a run. | 0.26.11 | Apache-2.0 | Desktop disk | List the topics to record for each robot. |
