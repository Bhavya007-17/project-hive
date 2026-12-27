# Executive: notes for every block

The website shows the flowchart, what to do and what is pending: https://bhavya007-17.github.io/project-hive/#software/executive. This page keeps the details: how a block works, its rules, its numbers and what happens when it fails.

How sure a number is: **checked** (read in a data sheet or in the CAD), **worked out** (it follows from checked numbers), **guess** (replace it as soon as somebody knows better), **measure it** (nobody knows it yet).

**Built and tested** on 26 December 2026. The code is not in this repository yet: it is added as soon as everyone who wrote part of it has agreed to the Apache-2.0 license. Its tests pass on Windows and in Ubuntu 24.04. It has not met a real robot, a real agent or a real gateway yet.

## Read the goal

### Read the goal typed in chat

A mission starts with one sentence from the operator, such as "bring the red box to home base". The Executive opens a mission and keeps the words as they were typed. It keeps object words as category, color and size. It never makes up an object id: shared perception finds the object later. Messages typed during a mission also arrive here. They are guidance to the planner and never go straight to a robot.

**Where it runs:** Hive desktop (Linux), CPU, inside the Executive service on 127.0.0.1:8788. The browser reaches it through Caddy at 127.0.0.1:8780, path /api/exec/\*.

**How it works**

1. Refuse the request if its Origin is not the front door (http://127.0.0.1:8780 or http://localhost:8780), or if its Host is not 127.0.0.1 or localhost with this port.
2. Take the goal at POST /api/exec/missions and open one mission. Version 1 runs one mission at a time. Ask shared perception to make the mission folder and start the recorders, then open the mission log in that folder.
3. Keep the object as words: category, color and size. A phrase is lowercase letters, at most six words, with no digits, so no coordinate can travel in it.
4. During a mission, take messages at POST /api/exec/mission/messages and label them "guidance to the planner".
5. Write the goal or the message to the mission log.
6. Hand the words on, so that facts can be gathered for them.

**Rules**

- One goal from the operator, and no commands after it.
- An operator message goes through planning and approval. It never goes straight to a robot.
- No login in version 1. The app asks the operator's name once per session and stamps it on approvals.
- Two routes made for the fake fleet (the old app's stand-in robots), the simulator's true positions and the plain reset, are refused whenever real agents are connected, in the simulation twin too. The check does not rest only on what the fleet says about itself.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Longest object phrase | 6 words and 32 characters, no digits | checked |
| Mission goals per plan | at most 4 | checked |
| Executive port | 127.0.0.1:8788 |  |
| Longest operator message | 500 characters | checked |

**When something fails**

| If | Then |
| --- | --- |
| A web page from another site calls the Executive | The request is refused, on every method. |
| No robot is live | The goal is kept, and the plan check says what Hive cannot do. |

**It is done when:** The mission exists, the words are in the mission log, and the app shows the mission.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [FastAPI](https://github.com/fastapi/fastapi) | Serves the mission routes | 0.168.4 | MIT | CPU only | Add two checks on every route: refuse a foreign Origin, and refuse a foreign Host. |
| [Starlette TrustedHostMiddleware](https://github.com/Kludex/starlette) | Request filter: drops any request with a foreign Host header | the one FastAPI installs | BSD-3-Clause | CPU only | Nothing in its code. We pass the allowed hosts: 127.0.0.1 and localhost. |
| [Caddy](https://github.com/caddyserver/caddy) | The one front door; passes /api/exec/\* to the Executive | v2.11.9 | Apache-2.0 | CPU only | Nothing in its code. We write the Caddyfile with the routes. |

### Gather facts, robot cards and limits

The planner may only plan with things that are true now. So the Executive first collects four things: what shared perception knows, what each approved robot can do, the limits of each robot, and how each robot is doing at this moment. It reads all of them and changes none of them. The snapshot carries version numbers, so that an approval can be tied to exactly these inputs.

**Where it runs:** Hive desktop (Linux), CPU, inside the Executive service on 127.0.0.1:8788. rclpy spins in its own thread; shared perception answers over the desktop-only ROS 2 bus (domain 42, LOCALHOST).

**How it works**

1. Read the skill cards from the Composer, read-only, through a CardReader. Keep only robots whose state is live, not reviewed or calibrating.
2. From each card read: skill id, robot id, card version, package hash, grant state, input schema, conditions before, during and after, proof, motion class, contact flag, shared resources, timeout and expected time, limit references.
3. Read the limits table with its version and the calibrated flag of each row.
4. Ask shared perception over /hive/world/query for the objects in the goal (find_object), and for poses and zones (get_robot_pose, get_zone). Each fact carries its age and who saw it; each answer carries the store version (the newest log entry it has read) and the map session (the id of this mission's map).
5. Follow the change topic /hive/world/changes. If a sequence number is missing, call /hive/world/since to catch up.
6. Read each agent's heartbeat: mode, current attempt, state of each skill, yield state, model state.
7. Drop skills that are still waiting for a test, that failed it, or that drift detection has paused.
8. Rebuild the planner's context from scratch for this call. If it is over the token budget of the model, refuse it. Never cut it short.

**Rules**

- The Executive reads cards, limits and world facts. It never writes them.
- No skill enters a mission untested.
- Plan only robots that the Composer approved and made live.
- Picked to fill a gap: the planner's prompt may hold 32,000 tokens to start with. DeepSeek-V4.1-Flash reads up to 1 million, but a short prompt is answered sooner.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Planner context in the built code | 9,216 input tokens of 12,288 | checked |
| Heartbeat of an agent | every 1 s |  |
| Heartbeat counts as stale after | 3 s | guess |
| Pass mark for 1,000 world queries | event loop lag under 50 ms | guess |

**When something fails**

| If | Then |
| --- | --- |
| A heartbeat is older than 3 s | That agent counts as silent and gets no new task. |
| The context is over the token budget | The planner call is refused with a clear message. |
| An object is not known yet | The plan starts with a search. The Executive does not make up an id. |

**It is done when:** Every input to the plan has a version or an age, and none is older than its limit.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [rclpy](https://github.com/ros2/rclpy) | Calls shared perception's services /hive/world/query, get_view, can_see, free_spot and since, and reads the topic /hive/world/changes | 7.1.13 (Jazzy) | Apache-2.0 | ROS 2 Jazzy, CPU only | We write a WorldReader. rclpy starts with FastAPI and spins in its own thread; answers are handed to asyncio with loop.call_soon_threadsafe. The venv needs --system-site-packages. |
| [Pydantic](https://github.com/pydantic/pydantic) | Checks the shape of each card and each fact | 2.14.3 | MIT | CPU only | We write the card and fact models. |

### The closed list of checks

Hive needs one exact language for "done". A predicate is a short statement that code can check, such as on(box, mule-01/deck). The list is closed: the planner can only use statements from it, and a task is proved only by them. Each check has three possible results: proved, failed or unproven. Unproven never counts as failed, and it never counts as done.

**Where it runs:** Hive desktop (Linux), CPU, inside the Executive service on 127.0.0.1:8788. The list is a versioned Python module that the agents load too.

**How it works**

1. Place and pose: mapped(zone, min_coverage), pose_known(robot, max_sigma_xy, max_sigma_yaw), at(robot, pose_ref, tol), facing(robot, sensor, target, min_expected), still(robot).
2. Drone: airborne(drone) reads MAVLink EXTENDED_SYS_STATE.landed_state = 2. landed(drone, zone) needs value 1 and a pose inside the zone.
3. Objects: located(object, max_sigma), color(object, c), class(object, cls), bound(detection, cluster), refound(object, robot).
4. Relations: held_by(object, gripper), on(object, surface), in_zone(entity, zone), empty(region), clear(zone, except).
5. System: arena_ok(rules_id) and saved(mission).
6. Each use has these fields: pred, args, negate, fresh {after, max_age} and prover (self, executive or observer).
7. To evaluate one, take only evidence captured after the anchor event (the one named in fresh.after, such as the release of the box) plus the stream's delay, and younger than max_age.
8. Void the evidence if a robot later moved near that object or touched it.

**Rules**

- Only facts with status observed can prove. Predicted, stale and contested facts never do. Declared counts only for zones and the robot registry.
- Use capture time, not receive time.
- "Empty" and "clear" count only where can_see predicted enough coverage. can_see is a forecast of what a sensor would get from a pose, not a look.
- The acting robot proves its own checks. The Executive proves handoff and mission checks. It writes proofs, never world facts.
- A goal is a list where all checks must hold. There is no "or" in version 1.
- Shared perception answers mapped, empty and clear through its service /hive/world/coverage: share seen, free or not, and what stands there.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| World checks and system checks | 17 and 2 | worked out |
| M-age-relation: oldest proof for on, in_zone, held_by, color | 300 s | guess |
| M-age-telemetry | 3 s | guess |
| M-delay-stream: delay of a stream | 1.0 s to start, then measured | guess |
| M-gate-refind | 99 %, chi-square 9.21 for 2 degrees of freedom | checked |
| M-at-tol: arrival | Nav2 default 0.25 m and 0.25 rad | checked |
| M-dwell-lidar: LiDAR look for a proof | 2 to 3 s | worked out |
| M-pts-min: LiDAR points on a box | 30 | worked out |
| M-px-min: smallest box in a color proof | 12 pixels across | guess |
| M-at-tol-drone: drone has arrived within | 0.25 m across, 0.2 m in height, 10 degrees | guess |
| M-coverage: share of the reachable floor seen | 95 % | guess |
| M-pad: margin around the drone's start spot | 0.10 m | guess |
| M-sigma-pose and M-sigma-yaw: a robot's place counts as known | error at most 0.15 m and 2 degrees | guess |
| M-still, M-still-yaw, M-still-time: standing still | under 0.005 m/s and 1 degree a second, for 1 s | guess |
| M-on and M-on-overlap: the box lies on the deck | gap at most 0.03 m, at least 90 % of the box over the deck | guess |

**When something fails**

| If | Then |
| --- | --- |
| A check stays unproven | The Executive plans a look. It does not call the task failed or done. |
| A margin (one of the M- numbers of this block), the list or a proof check changes | Approvals that used the old version are void. |

**It is done when:** Every success condition in a plan uses a name from this list, with a prover and a maximum age.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [Pydantic](https://github.com/pydantic/pydantic) | Holds the list as strict types, with a JSON schema | 2.14.3 | MIT | CPU only | We write hive.check/v1. |

## Make the plan

### Planner model writes the plan

One call to a planner model on Virginia Tech's ARC service turns the goal into a plan in JSON. The plan has two parts. The goal contract says what must be true at the end, using only checks from a closed list. The task graph says which tasks run and which wait for others. Nothing in the answer is trusted: code checks all of it next. The model names targets and relations. It never writes a coordinate or a motor command.

**Where it runs:** Hive desktop (Linux), CPU, inside the Executive service on 127.0.0.1:8788. The model runs on ARC at Virginia Tech, not on the RTX 3060.

**How it works**

1. Build the prompt: the goal words, the snapshot, the closed list of checks, and the findings of the last check if this is a repair.
2. Send one request to https://llm-api.arc.vt.edu/api/v1/chat/completions, with temperature 0.2. The answer is streamed, with room for 16,000 tokens, thinking included. Hive's own clock ends the call after 3 minutes.
3. Ask for JSON that fits the plan schema. If ARC does not accept json_schema, the planner's slot (its model settings) is set to json_object, and the validator does the whole check.
4. Read the disposition: plan, clarify, reject or answer.
5. For a plan, read the goal contract (at most 4 goals) and the task graph (at most 16 tasks per stage).
6. Plan up to the next look that changes the picture. Add a preview of the stage after it, so that it can be approved up front.
7. Add person steps as prompt cards, for example "place the mule" or "swap the drone battery".
8. Record the model, endpoint, prompt version, thinking setting, time and tokens. In the same form as the calls of the agents, in the mission folder.

**Rules**

- One planner model in its own slot. No second model behind it.
- The planner names targets and relations, never numbers.
- The model answers with hive.plan_draft/v1. Code picks the robots and turns it into hive.plan/v1, which the project lead approves.
- A planned task is one of: a robot task, an observe task (a look) or a person step.
- The ARC key lives in one file that only the project lead's account can read. It reaches the Executive as a systemd credential, never through the browser.
- The rule-based "Baseline" planner stays only as a test fixture.
- The demo fits in 4 stages: map, find and tie, fetch and bring, prove. Repeats after a failure, such as a lost box, do not count as stages. They have their own budgets.
- Picked to fill a gap: DeepSeek-V4.1-Flash plans, with its normal high thinking, until the planner test on ARC shows a better one.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Temperature | 0.2 | checked |
| Output limit in the built code | 3,072 tokens | checked |
| Timeout per call in the built code | 60 s | checked |
| Tasks per stage | at most 16 | checked |
| Stages per mission | at most 4; may be too few | checked |
| ARC limit without streaming | 8,000 output tokens, else HTTP 413 | checked |
| ARC calls in flight for the planner | 4, and 2 per model | guess |
| Time per planning call, one old run | about 2.0 s and 2.3 s with gpt-oss-120b on Groq |  |
| PARTNR benchmark, Llama-3.1-70B | 0.73 success with perfect skills, 0.30 with learned ones; people 0.93 |  |
| Pass mark for goal accuracy | about 90 % | guess |

**When something fails**

| If | Then |
| --- | --- |
| The answer is not valid JSON or fails the check | One repair call with the findings. If it still fails, the mission stops with a planner error and the operator sees why. |
| ARC gives no answer for 3 minutes | The mission is suspended and the robots hold. There is no backup model. |

**It is done when:** The answer parses, fits the schema and is stored with its planner record.

**Still open**

- ARC does not document structured output. Its server software (Open WebUI) passes response_format on; whether each model obeys it waits for the ARC test.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| gpt-oss-120b | Also takes the planner test |  | Apache-2.0 | Runs on ARC; nothing on the desktop GPU | Nothing. It is tested on Hive's own set of 40 to 60 commands. |
| GLM-5.3 | Also takes the planner test |  | glm-5.3, a custom license (flag: read it first) | Runs on ARC; nothing on the desktop GPU | Nothing. Same test. |
| DeepSeek-V4.1-Flash | Plans, until the planner test shows a better one |  | MIT | Runs on ARC; nothing on the desktop GPU | Nothing. Same test. |
| [HTTPX](https://github.com/encode/httpx) | Sends the planner request to ARC | 0.29.0 | BSD-3-Clause | CPU only | We add two asyncio limits around every call: 4 in flight, and 2 per model. |
| [Pydantic](https://github.com/pydantic/pydantic) | Defines the plan pages and refuses unknown fields | 2.14.3 | MIT | CPU only | We rewrite the goal and task models and build the lists of allowed robots and skills from live data. |
| [systemd LoadCredential](https://github.com/systemd/systemd) | Hands the campus key to the Executive without showing it to the browser | the one that comes with Ubuntu 24.04 | LGPL-2.1 or later, with some GPL-2.0 parts; it does not affect Hive's code | Ubuntu | Add a LoadCredential line for the key file to the Executive's service file. |

### Is the goal clear and in scope?

The planner's answer starts with one of four dispositions: plan, clarify, reject or answer. If the goal is unclear, Hive asks one question and offers choices. If Hive cannot do it or cannot prove it, Hive says so in plain words. In version 1 the goals in scope are the red-box delivery and small variants of it: another color or object name, another drop zone, the same robots.

**Where it runs:** Hive desktop (Linux), CPU, inside the Executive service on 127.0.0.1:8788.

**How it works**

1. If the disposition is plan, pass the goal contract and the tasks on to the check.
2. If it is clarify, show the question with at most 4 choices, and wait. The operator's reply goes back in at POST /api/exec/mission/clarify.
3. If it is reject, tell the operator what Hive cannot do or cannot prove, and why.
4. If it is answer, show the answer in the chat. No task runs.
5. If shared perception finds more than one object that fits the words, ask which one is meant.

**Rules**

- A clarify, reject or answer reply can never carry tasks.
- Hive says what it cannot do. It does not guess.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Clarify rounds per mission | at most 3; one more ends the mission as blocked | checked |
| Choices offered with a question | at most 4 | checked |

**When something fails**

| If | Then |
| --- | --- |
| The goal is still unclear after 3 questions | The mission ends as blocked, with the reason. |
| No robot can prove the end state | The goal is refused with that reason. |

**It is done when:** The goal is either a plan to check, or the operator has a question, a refusal or an answer on screen.

### Can the robots do every step now?

A model alone is not a trustworthy planner, so code checks the plan. It walks through the tasks in order and applies the "before" and "after" conditions from the skill cards to the current facts. Every condition must be met by the world or by an earlier task. Every end state must have a robot that can prove it. The same check runs three times: after planning, at approval and right before a task is sent.

**Where it runs:** Hive desktop (Linux), CPU, inside the Executive service on 127.0.0.1:8788.

**How it works**

1. Check the structure: unique task ids, known dependencies, no loops, goals unchanged since the first approval.
2. Check that every predicate name and argument type is in the closed list.
3. Check that every skill is granted, tested and not paused, on a robot that is live.
4. Project the plan: start from current facts, apply each task's conditions, and find any "before" condition that nothing achieves.
5. Check that some robot can prove each success condition: its stream may see that property, and can_see says the view works.
6. Check the limits: reach, altitude, speed and time.
7. Before sending, check again on fresh data: heartbeat, body conditions, not latched (no stop waits for a person's re-arm), not under manual driving, drone preflight passed.
8. If something fails, send the findings back for one repair. A failure that remains is shown with its refusal class (the kind of refusal, as the robot's card names it).

**Rules**

- The check is code. No model decides that a plan is valid.
- No skill that is still waiting for its test is planned.
- Only one moving task at a time. Sensing without motion may run beside it.
- A flight needs a drone that passed its preflight check. The gateway joins the parts of the check into one flag in the drone's feed, with the reason when it is false.
- Picked to fill a gap: our own projection code, grown from the built validator.py. A plan holds at most 16 tasks in a stage and the checks are a closed list, so a planning library brings more conversion code than it saves.
- Picked to fill a gap: the drone's preflight check passes only if PX4's safety settings equal the approved set (the gateway names the wrong one), no fence is loaded in PX4, the pilot's radio is healthy and the kill switch is off.
- Picked to fill a gap: it also needs: position tracking runs, PX4 says it can arm, link and clock are good, and the pilot has pressed "pilot ready".

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Repairs per plan | 1 | checked |
| Times the check runs | 3: after planning, at approval, before sending | worked out |
| Published reason for the code check | o1-preview: 97.8 % on Blocksworld, 52.8 % on the disguised version |  |

**When something fails**

| If | Then |
| --- | --- |
| A robot loses a skill during the mission | Its unsent tasks fail the check, and the Executive recovers by reason. |
| A condition fails right before sending | The task is not sent. The Executive plans a look or a new plan. |
| The one repair does not fix the plan | The mission stops and the operator sees every finding. |

**It is done when:** The check returns no errors, or the operator sees exactly which step cannot be done and why.

### Pick a robot for each task

Each task gets one robot. Code keeps only the robots whose cards and live state allow the task, and then uses a fixed order to choose. In the first demo there is no real choice: only the drone sees color, only the rover picks things up, and only the mule carries. The step still matters, because it writes down why each other robot was ruled out.

**Where it runs:** Hive desktop (Linux), CPU, inside the Executive service on 127.0.0.1:8788.

**How it works**

1. Group the tasks that must stay on the same robot (one binding).
2. For each group, drop robots without the skill, robots that are not healthy, and robots that cannot reach the place. Keep the reason for each.
3. If the operator named a robot, use it. The check reports it if that robot cannot do the task.
4. Otherwise prefer the model's suggestion if it can do the task, then a robot that is still unused, then the lowest robot id.
5. For a look, use can_see to choose a robot that would see the target.
6. Run the check once more with the chosen robots.

**Rules**

- Code picks the robot. The model can only suggest one.
- The one-mover rule is not enforced here. The lease manager does that.

**When something fails**

| If | Then |
| --- | --- |
| No robot can do a task | The task has no robot, the plan is not valid, and the operator sees the reason for each robot. |

**It is done when:** Every robot task has exactly one robot and a written reason.

### The operator approves the plan

No robot gets a task before a person approves the plan. The operator sees the goal in words, the tasks, the robot for each task, the checks and the limits. The operator also sets the approval envelope: a dial that lists which kinds of later change may run without asking again. The approval is tied to a fingerprint of everything it was based on. If one of those things changes, the approval no longer counts.

**Where it runs:** A person in the browser, in the Mission tab. The Executive on the Hive desktop checks and stores the approval: POST /api/exec/mission/approval (one route for approve, edit and reject).

**How it works**

1. Show the plan card: goal contract in words, tasks, robots, reasons, limits, card versions, and the preview of the next stage.
2. The operator sets the envelope dial, then approves, edits or rejects. The operator's name for this session is stamped on the decision.
3. Compute the approval digest: SHA-256 over the plan as canonical JSON (RFC 8785), so that every program gets the same value. Only the Executive computes it; the app sends it back unchanged.
4. On approval, compare the plan version and the digest with what the operator saw. Then pick robots and check again on the world as it is now.
5. If anything changed, refuse the approval and plan again.
6. Pin the goals. Later plans cannot change them.
7. Compute the digest of the live inputs again before each task is sent.

**Rules**

- The digest covers: the goals and tasks with their robots; each robot's package hash, which covers its card and limits; the margins; the list of checks; the zones with the source "declared", such as home base. No other zone counts, because the others change with the work: the search area, the drone's landing spot, the area around a parked robot.
- It also covers: the planner model and prompt; the agent model slots; the envelope rules. It holds the rules of the floor layout check, not the result, because that check runs after the approval. The result must be proved before the drone's matching flight.
- A changed card, limit, margin or list of checks voids the approval. Robots hold and the operator is asked.
- A calibration change that only tightens limits keeps the approval and is logged. So does an ARC model swap that passes its canary test.
- An approval waits without a time limit. Ground robots hold.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Digest | full SHA-256, 64 hex characters | worked out |
| Longest hover while a drone waits for an answer | 120 s, then it flies back to its start spot and lands |  |

**When something fails**

| If | Then |
| --- | --- |
| The world changed since the plan was made | The approval is refused with HTTP 409 and the plan is made again. |
| The operator rejects the plan | Nothing from it is sent. Rejecting the first plan ends the mission. After a rejected change the work waits, and Hive asks the lead how to go on. |
| A drone is in the air and nobody answers | It hovers for up to 2 minutes, then flies back to its start spot and lands. |

**It is done when:** The log holds the plan version, the digest, the envelope and the name of the person who approved.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [rfc8785](https://github.com/trailofbits/rfc8785.py) | Writes the plan as canonical JSON, the text that the digest is computed over | 0.1.4 | Apache-2.0 | CPU, Python 3.8 or later | Nothing. Tried on 24 December 2026: it gives the same digest as our Node checker for both plans of the example mission. |

## Do the work

### Is the floor laid out by the rules?

The key moment of the mission is tying the red box the drone sees to one box the rover sees. That works reliably only if the boxes stand far enough apart and are all in one view. So the Executive checks the layout twice: before the drone's binding flight, and again in the drone frame that is used for the binding. If the layout is wrong, a person fixes it.

**Where it runs:** Hive desktop (Linux), CPU, inside the Executive service on 127.0.0.1:8788. It asks shared perception for boxes, views and free space.

**How it works**

1. Count: exactly 6 box clusters, each with at least 30 LiDAR points, and 6 box-sized blobs in the drone frame.
2. Gaps: every pair of box centers is at least 0.65 m apart. Fail if the distance is below 0.65 m minus twice its error (sigma). Between that and 0.65 m, ask the operator.
3. Clearance: every box is at least 0.5 m from walls and other objects.
4. Walls: some wall or fixed object is within about 4 m of the search area.
5. No grid: no three boxes in a line with nearly equal gaps, and no row along the rover's approach.
6. One view: a hover pose exists that sees all boxes and the rover's stop point. The drone frame then confirms it.
7. Robots differ: the outlines of rover and mule differ by more than about 15 cm.

**Rules**

- If the first check fails, nothing flies.
- If the check in the drone frame fails, the binding is refused, even if it looked good.
- If only the view fails, first try another hover pose. That is a choice in the plan, not a fault in the layout.
- The spacing gets tighter only after tests in the simulation and then on the real floor show that red was never tied to a wrong box.
- Each box is at least 12 pixels wide in the color picture. With a D455 that means 4.5 m or nearer.
- The second check reads the box count and the smallest gap from the match record, then accepts or refuses the match. "Red" is stored only after it accepts.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Boxes | 6: one red, five gray |  |
| Distance between box centers | at least 0.65 m |  |
| Distance to walls and objects | at least 0.5 m |  |
| Walls within | about 4 m of the search area |  |
| Difference between robot outlines | about 15 cm | guess |
| Unclear band for the gap | twice the error (sigma) of the distance | guess |
| LiDAR points on a box | at least 30 | worked out |
| 127 mm box in the drone's color picture | 12 pixels in the middle, 24 at the lower edge, from 2.25 m up | worked out |
| No grid: fails if three boxes stand in line within, with gaps equal within | 0.10 m and 0.10 m | guess |

**When something fails**

| If | Then |
| --- | --- |
| A box is too close to another one | The mission holds and a person moves the box. Then the check runs again. |
| The gap is too close to 0.65 m to be sure | The operator is asked before anything flies. |
| The drone frame does not show all boxes and the rover | The binding is refused, even if a match was found. |

**It is done when:** arena_ok is proved, with the observation ids it used. The matching flight is not sent without it.

**Still open**

- The count of 30 LiDAR points was worked out for a bigger box. On a 127 mm cube at 3 m it takes about 1.7 s to collect.
- Twelve pixels is not tested, and the depth picture shows such a box only 6 pixels wide. Try both with real pictures.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [rclpy](https://github.com/ros2/rclpy) | Asks shared perception for find_object, get_robot_pose, get_zone and can_see | 7.1.13 (Jazzy) | Apache-2.0 | ROS 2 Jazzy, CPU only | We write the seven checks in the Executive. |

### Lease manager: one mover, one deck

In version 1 only one robot moves at a time. A lease is a right that one task holds for a while and must give back. The Executive owns all leases. There is one motion lease for the whole fleet, and one for the mule's deck, so that nobody drives away while a box is being placed. A drone that hovers holds no motion lease. Stop, hold and land never wait for a lease.

**Where it runs:** Hive desktop (Linux), CPU, inside the Executive service on 127.0.0.1:8788. The robot's gateway on the same desktop also checks the lease before any motion.

**How it works**

1. Read the motion class of the skill: base, arm and flight_transit need the motion lease. hover_hold and none do not. safety never waits.
2. Keep these resources: motion (one holder in the fleet), body:\<robot\>, mule_deck, and home_base:slot\<n\>.
3. Grant with PUT /v1/grants/{grant_id}, body hive.grant/v1: resource, robot, holder, and the end on the desktop's steady clock. No end time means no end; only the deck may have none.
4. Renew a lease with the holder's heartbeat.
5. To take one back, send POST /v1/grants/{grant_id}/revoke. The lease counts as held until the agent's heartbeat no longer lists it. The agent remembers the id and never takes it again, because a renewal may arrive later than its revoke.
6. Give the next moving task the motion lease only after the last holder has released it.
7. When a robot yields, change the order of the tasks and grant motion to the next mover. Robots never pass a lease to each other.
8. For a calibration run, grant motion to the Composer as composer:calibration:\<robot\>, and start no mission until it ends. It asks with POST /api/exec/leases/motion, renews with PUT and gives back with DELETE.
9. Grant the deck to the rover only while the mule reports "holding" and holds no motion lease.

**Rules**

- Only motion takes the one-mover lease. Other robots may sense while they stand still.
- An arm that moves on a parked rover takes the motion lease, until a test shows that the overlap is safe.
- The deck lease never runs out by itself. Only the project lead frees a stuck one, with the Release button in the app.
- No mission starts while a calibration run holds the lease. STOP ALL still reaches every robot.
- While a person step on the floor is open, grant motion to nobody. A stop, a hold and a landing still never wait.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Robots that may move at once | 1 |  |
| Holders of the deck | 1 | worked out |
| Motion lease without a renewal | 3 s; renewed every 1 s with the heartbeat | guess |

**When something fails**

| If | Then |
| --- | --- |
| The holder goes silent | Its attempt becomes unknown. The lease is not given to another robot until the state is clear. A restarted agent names the rights from its own record; an empty list after a restart frees nothing. |
| The handoff breaks while the box is half on the deck | The rover stops and keeps hold of the box. The deck stays locked until the project lead presses Release. |
| The drone must land while a ground robot moves | The landing does not wait for the lease. |
| The holder of the motion lease never reports released, because its agent or its robot is dead | The project lead may free it in the app, but only when that robot's gateway is latched and the robot is seen standing still, or its red button is pressed or its battery is unplugged. A drone must be on the ground. |

**It is done when:** At every moment at most one attempt holds motion, and every grant and release is in the log.

### Send a goal to one robot's agent

The Executive does not tell a robot which moves to make. It sends one goal: what must be true at the end, which skills are allowed, and after how long it counts as slow. The robot's agent decides each step itself. The message goes over plain HTTP inside the desktop, because every agent runs there. Each try has its own attempt id, and an id is never used twice, so a lost answer cannot start the same work a second time.

**Where it runs:** Hive desktop (Linux), CPU, inside the Executive service on 127.0.0.1:8788. The agents run on the same desktop at 127.0.0.1:8801 to 8803.

**How it works**

1. Run the check before sending on fresh data, and compute the approval digest again.
2. Do not send if no app has been open for 10 s, or if the agent already has a live attempt. The agent would answer rejected: busy.
3. Build hive.goal/v1 with a new id, for example m12.r3.t4.a1 (mission, plan version, task, attempt).
4. Write the goal to the mission log before it is sent.
5. Send it with PUT /v1/attempts/{attempt_id} to the agent: port 8801 rover, 8802 mule, 8803 drone. A task and a look use the same call, with kind task or observe.
6. Read the answer: 201 with status submitted, or rejected with a reason code. The same id and body again gives 200 with the same record. The same id with another body gives 409.
7. Follow GET /v1/events: hello, status, proof, heartbeat, bye. After a break, reconnect with Last-Event-ID; the agent replays what was missed or sends a snapshot.
8. After every new connection, send PUT /v1/session with executive_epoch (new at every start of the Executive), mission_epoch (goes up at every suspend), expected_attempt_id and suspended.
9. When an agent asks something, return the reply with POST /v1/attempts/{attempt_id}/answer.
10. To cancel, send POST /v1/attempts/{attempt_id}/cancel. The agent answers within 1 s. This is never the way to stop a robot.

**Rules**

- hive.goal/v1, who and what: attempt_id (mission, plan version and task are inside it), handoff_id, robot_id, kind (task or observe), words, mission_epoch.
- hive.goal/v1, targets: objects, find (class and color, for a thing with no id yet), parts, zones. pose_goal: the pose code picked, with tolerances and the store version.
- hive.goal/v1, conditions: success, pre and hold. Each entry is a hive.check/v1: pred, args, negate, fresh {after, max_age}, prover. All must hold.
- hive.goal/v1, constraints: skills_allowed, keep_out, and needs: the rights the agent must wait for.
- hive.goal/v1, time: slow_after_s only makes the app show the task as slow. It stops nothing. The retry numbers are margins, not fields.
- hive.goal/v1, versions: package_hash, margins_version and the approval digest.
- A goal never carries motion commands, typed coordinates or a callback address.
- An attempt id is never sent again for new work. A lost link makes an attempt unknown, never failed.
- One live goal per robot.
- A lost robot Wi-Fi link is a different signal. It comes from the robot's gateway after 1.0 s, not from the agent.
- If the Executive goes silent, the robot goes on only until its right to move runs out, 3 s at most. Then it holds and reports.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Cancel is acknowledged within | 1 s | worked out |
| An agent counts as silent after | 3 s | guess |
| Retries inside the agent | 2 per signature, 3 per family |  |
| A task counts as slow after | 2 times the expected time from calibration | guess |
| Tries to reconnect | every 1 s | worked out |
| No new task when no app is open for | 10 s |  |

**When something fails**

| If | Then |
| --- | --- |
| The agent rejects the goal | The reason code goes to recovery, which plans again or asks. |
| The answer is lost | Ask GET /v1/attempts/{attempt_id}. Never send new work under the same id. |
| The agent's stream closes or is silent for 3 s | The attempt becomes unknown, never failed, and the mission is suspended: agent_down if a reconnect is refused, agent_silent after 3 s without an event. |
| The agent runs another package version than the approved one | It rejects the goal with package_mismatch. |
| No app is open for 10 s | No new task goes out and the mission is suspended. The Executive also posts a stop to every gateway (cause app_gone), and each robot stays stopped until it is re-armed. |
| The task takes longer than that | The task is shown as slow or stuck and the project lead is alerted. Slowness alone never fails a task. |

**It is done when:** The agent answered submitted for this attempt id, and the goal is in the mission log.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [HTTPX](https://github.com/encode/httpx) | Sends goals and reads the event stream; one client per agent | 0.29.0 | BSD-3-Clause | CPU only | We write the AgentGateway client, with a 3 s silence timer and a new connection after 1 s. |
| [FastAPI](https://github.com/fastapi/fastapi) | Serves the same protocol on the agent's side, with server-sent events | 0.168.4 | MIT | CPU only | We write the Hive control protocol v1 routes. |
| [Pydantic](https://github.com/pydantic/pydantic) | Strict message types: hive.goal/v1, hive.status/v1, hive.proof/v1, hive.grant/v1 | 2.14.3 | MIT | CPU only | We write the types with extra="forbid". They replace hive.task-envelope.v1. |
| [Uvicorn](https://github.com/Kludex/uvicorn) | Web server that runs the FastAPI app of each agent and of the Executive | 0.58.0 | BSD-3-Clause | CPU only | Nothing in its code. We start it on 127.0.0.1 only. |
| [httpx-sse](https://github.com/florimondmanca/httpx-sse) | Reads the event streams of the agents (picked to fill a gap) | 0.4.3 | MIT | CPU only | Nothing in its code. |

### Track every task live

After a goal is sent, the Executive must know at every moment what each robot is doing. It listens to two sources. The agent's event stream says how the task goes and whether the agent is alive. The gateway's feed says whether the robot itself can be reached and whether it is stopped. They stay separate, so that a slow AI model never looks like a lost Wi-Fi link.

**Where it runs:** Hive desktop (Linux), CPU, inside the Executive service on 127.0.0.1:8788. It is a pull-only client; nobody calls it back.

**How it works**

1. Open one long-lived stream per agent: GET /v1/events on port 8801 (rover), 8802 (mule) and 8803 (drone). Events: hello, status, proof, heartbeat, bye.
2. Open one feed per gateway: GET /v1/feed on ports 8811 to 8813, one state event at 1 Hz and on every change. The message "State of one robot" lists its fields.
3. Drop events that were already seen. After a break, reconnect every 1 s with the header Last-Event-ID.
4. Keep a state for each attempt (one try at a task): submitted, rejected, working, input_required, completed, failed, canceled, unknown, plus the proof result: proved, failed or unproven.
5. If a stream closes or stays silent for 3 s, mark the live attempt unknown.
6. After a reconnect, read the snapshot in hello and ask GET /v1/attempts?mission={id}&live=true. Then send PUT /v1/session with executive_epoch, mission_epoch, expected_attempt_id and suspended.
7. Show the agent's own timers; do not run them again: slow at 90 s, model quiet at 180 s, drone hover cap at 120 s.
8. When a model on ARC (the campus AI service) changed, read the canary result in the agent's heartbeat, a short test of the new model. A pass keeps the approval and is logged. A fail marks the robot degraded.
9. Send every change to the app as a pushed event.

**Rules**

- A lost link or a silent agent makes an attempt unknown. Only a "failed" event makes it failed.
- Loss of the robot's Wi-Fi is read from the gateway feed, never from the agent's heartbeat.
- Alerts come only for four things: approval waiting, question waiting, mission blocked, and stop.
- When no app has been open for 10 s, no new task goes out. The Executive also sends a stop to every gateway (cause app_gone) and suspends.
- Before suspending for a latched or lost robot, check whether a planned person step covers that robot now. If so, show "waiting for a person" and go on.
- An agent that restarts in the middle of a task reports and waits. The mission suspends, the task is canceled, and the robot's rights stay held until it gives them back.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Heartbeat | 1 per second | worked out |
| Agent or gateway counts as silent | 3 s | guess |
| Robot link counts as lost | 1.0 s | worked out |
| Slow model step, shown only | 90 s | worked out |
| Model quiet | 180 s |  |
| Drone hover cap | 120 s |  |
| No app open | 10 s |  |

**When something fails**

| If | Then |
| --- | --- |
| The agent process crashes | Its connection closes. A failed reconnect within 1 s confirms it: suspend with agent_down. |
| The agent hangs | After 3 s of silence: suspend with agent_silent. |
| The robot's Wi-Fi drops | The gateway feed says lost after 1.0 s: suspend with link_lost. |
| A gateway stops | Suspend with gateway_down. The gateway comes back latched. |
| The agent restarts | Its hello event shows a new epoch. The attempt becomes unknown. The agent reports what it was doing and waits, and the mission is suspended. |
| No app is open for 10 s | Every gateway is told to stop and latches with app_gone. The mission is suspended. |
| A robot's skill is paused after the plan was approved | The approval no longer counts. No task with that skill goes out, and the project lead is asked: add the robot again, or end the mission. |

**It is done when:** Each live attempt has a state that is younger than 3 s, or it is shown as unknown.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [HTTPX](https://github.com/encode/httpx) | Reads the event streams of the agents and the feeds of the gateways | 0.29.0 | BSD-3-Clause | CPU only | We write the reader loop with a 3 s read timeout and a new try after 1 s. |
| [httpx-sse](https://github.com/florimondmanca/httpx-sse) | Splits the stream into events (picked to fill a gap) | 0.4.3 | MIT | CPU only | Nothing in its code. |
| [FastAPI](https://github.com/fastapi/fastapi) | Pushes the live state to the app with server-sent events | 0.168.4 | MIT | CPU only | We write the event route behind Caddy. |

### Do fresh observations prove it?

An agent can believe it succeeded and be wrong. So "done" is a set of checks on what sensors saw after the action. The Executive reads the facts from shared perception, tests each one and writes a proof record. Each check ends as proved, failed or unproven. The Executive never writes a fact about the world; shared perception is the only writer.

**Where it runs:** Hive desktop (Linux), CPU, inside the Executive service on 127.0.0.1:8788. It asks shared perception over ROS 2 on the desktop only (domain 42).

**How it works**

1. Take the success checks from the goal. Each names its prover: self, executive or observer.
2. Accept the acting robot's own proof for checks about that robot only. Test handoff and mission checks here.
3. Status filter: keep only facts with status observed. Predicted, stale and contested never count. Declared counts only for zones and the robot registry.
4. Freshness filter: the capture time must be after the anchor event (the act that is checked, such as the release) plus the stream's delay. Its age counts from capture to the moment judging starts, and the evidence is then frozen.
5. Motion filter: drop evidence about an object if a robot later touched it or drove into its place. A drone flying over, or the acting robot backing away without contact, voids nothing.
6. Competence filter: a stream proves only what its card says it can see. Only the drone's color stream proves color.
7. Coverage filter: "empty" and "clear" count only where the question "coverage" (/hive/world/coverage) says the whole area was seen.
8. Write the proof record: check, value, observation ids, capture times, margin ids, and who proved it.
9. All checks proved: the task is done. Any check unproven: ask for a look. Any check failed: pass it on with its reason.

**Rules**

- Unproven is not failed, and it is not done.
- A predicted fact is never proof. The box that rides on the mule is predicted, so the mule's arrival never proves delivery.
- Use capture time, not the time of arrival. A stream that only has receive time cannot prove a check with an anchor.
- The Executive writes proof records only, never world facts.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Oldest proof for on, in_zone, held_by, color | 300 s | guess |
| Oldest telemetry | 3 s | guess |
| Results of a check | 3: proved, failed, unproven | worked out |
| Gate for a box that is found again | 99 %, chi-square 9.21, exactly one candidate | checked |
| Stream delay added to the anchor time | 1.0 s to start, then measured at calibration | guess |

**When something fails**

| If | Then |
| --- | --- |
| The wrist camera cannot see the deck | The Executive sends the drone a look task. |
| A check stays unproven after one extra look | The robots hold and the project lead is asked. |
| The facts are contested | A new look settles it. Nothing irreversible starts before that. |

**It is done when:** Every success check of the task has a proof record with observation ids.

**Still open**

- Most margins are starting values until calibration measures them.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [rclpy](https://github.com/ros2/rclpy) | Asks shared perception for beliefs, relations, poses and can_see | 7.1.13 (Jazzy) | Apache-2.0 | ROS 2 Jazzy, CPU only | We write the WorldReader. rclpy spins in its own thread and hands answers to asyncio. |
| [Pydantic](https://github.com/pydantic/pydantic) | Strict type for hive.proof/v1 and the proof record | 2.14.3 | MIT | CPU only | We write the types. |

### Rover to mule handoff as one sequence

Loading the box needs two robots at the same place at the right time. If each acted alone, the mule could drive off while the arm is still over its deck. So the Executive runs the loading as one task with seven steps. The mule comes to the rover, so the rover never drives with the box. A deck lease, a right that one task holds, locks the mule's deck until the box is proved to be on it.

**Where it runs:** Hive desktop (Linux), CPU, inside the Executive service on 127.0.0.1:8788. The agents of the rover and the mule run on the same desktop.

**How it works**

1. Rover: drive to the red box, stop with its left side free and give the right to move back. It stands still until the box is loaded.
2. Mule: take the motion lease (the right to move), stop about 0.3 m from the rover's left side, then creep in nose first to a gap of about 70 mm. Report "holding" with proof and release motion.
3. Rover: take the motion lease, because moving the arm on the parked rover needs it too. Look at the deck, then pick the box and prove that the gripper holds it.
4. Executive: grant mule_deck to the rover's place attempt, only while the mule reports "holding" and holds no motion lease. The rover places the box, lets go and moves the arm clear.
5. Executive: check on(box_k, mule-01/deck) from the rover's wrist picture. If it cannot show it, send the drone an observe task.
6. Rover: release mule_deck and motion, once the proof is there and the arm is clear of the deck.
7. Mule: take the motion lease and carry the box to home base.

**Rules**

- Who frees motion: the robot that holds it gives it back when it stands still: its heartbeat no longer lists it. After a revoke it counts as held until then.
- Who frees mule_deck: the rover, after the proof. A stuck one is freed only by the project lead, with the Release button. POST /api/exec/leases/mule_deck/release.
- The deck lease never runs out by itself, and a lost link does not touch it.
- The mule never moves while the arm may be over its deck.
- A command to release the gripper never proves that the box is on the deck.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Steps | 7 | worked out |
| Rover LiDAR to the mule while placing | 0.8 to 1.5 m | worked out |
| Wrist camera above the box top to see the deck | 0.15 m on paper, in reach of the arm | worked out |

**When something fails**

| If | Then |
| --- | --- |
| The handoff breaks while placing | The rover stops, keeps hold of the box and reports. The Executive decides. |
| The box was released but not seen on the deck | The fact becomes contested. The mule stays, and a fresh look is needed. |
| The box is on the deck but the arm is still over it | The arm must move back before the mule may move. |
| The box is seen on the floor | The rover picks it up again. |
| The deck lease is stuck | The app shows "stuck: needs a person" and the Release button. |

**It is done when:** on(box_k, mule-01/deck) is proved by a frame from after the release with the arm clear, the gripper no longer holds the box, and the rover has released the deck.

**Still open**

- Bench test: the gripper stays closed on a box when the network drops. It is designed to keep its last goal; nobody has tried it yet.
- On paper one rover spot reaches the box on the floor and the deck, with the SO-ARM-102: the box center is 360 to 420 mm in front of the arm's base, on the floor and above the mule's deck (217.9 mm). The LiDAR range from there is not checked.
- The wrist camera's view of the deck works on paper only. If it fails in the CAD model or on the bench, the drone or the rover's LiDAR has to show the box on the deck.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [HTTPX](https://github.com/encode/httpx) | Sends the grants: PUT /v1/grants/{grant_id} and POST /v1/grants/{grant_id}/revoke | 0.29.0 | BSD-3-Clause | CPU only | We write the grant calls in the AgentGateway. |
| [Pydantic](https://github.com/pydantic/pydantic) | Strict type for hive.grant/v1 | 2.14.3 | MIT | CPU only | We write the type: resource, attempt id, epoch, lease expiry. |

### Choose where a robot should stand

Some poses depend on two robots, such as the mule's place beside the rover, or a hover spot from which the drone sees all boxes. One robot cannot choose these alone, and an AI model must not invent coordinates. So shared perception works out possible spots from the map, and code in the Executive picks and reserves one.

**Where it runs:** Hive desktop (Linux), CPU, inside the Executive service on 127.0.0.1:8788. propose_pose runs in shared perception on the same desktop, CPU.

**How it works**

1. Take the relation from the plan, for example "mule beside rover, deck in reach".
2. Call propose_pose(robot, purpose, targets, limits, max_count). Purposes: view, reach, beside, hover_view, face.
3. Get up to k spots, ranked, each with pose, tolerance, view score, clearance, path length, reasons and store version.
4. Take the best spot in code, never with the model, and check its zones.
5. Claim it with write_plan as handoff_spot or look_spot. If another plan holds the spot, the answer names that plan.
6. Put the claimed pose into the goal. The agent drives there.
7. Prove the arrival with a fresh observation: at and facing.
8. Before the mule starts, plan "rover faces home base" to check the mule's start. Skip it when home base is already in view.

**Rules**

- The planner names targets and relations, never numbers.
- The Executive picks: rover park and turn, drone binding, look-again, confirm and arrival hovers, mule loading spot, rover place pose, rover watch pose.
- The agent picks: search path, stand-off, approach, grasp, back-off, yield spot, return to the start spot.
- Shared perception gives as facts: home base, the common frame, the drone's start spot, the mule's slot.
- Ranges come from can_see and reach plus a stated margin with an id.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Time for one propose_pose | about 1 s | guess |
| Time per candidate that this needs | about 3 ms | guess |
| Poses in the demo | about 19 | checked |
| Gap between rover and deck at the loading spot | 70 mm aimed; 50 to 95 mm allowed | worked out |

**When something fails**

| If | Then |
| --- | --- |
| No spot fits | The task cannot run here. It goes to recovery with the reason. |
| The rover moves after the claim | The pose is asked again before the task is sent. |
| The robot arrives but the target is not in view | The facing check stays unproven, and recovery asks for a new spot. |

**It is done when:** One spot is claimed, its source and store version are in the goal, and a fresh observation proves the arrival.

**Still open**

- On paper one loading spot serves the pick and the place with the SO-ARM-102, if the box center stays 360 to 420 mm in front of the arm's base. LiDAR range and wrist view from that spot are not checked. The mule closes this gap.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [rclpy](https://github.com/ros2/rclpy) | Calls propose_pose and writes the claim | 7.1.13 (Jazzy) | Apache-2.0 | ROS 2 Jazzy, CPU only | We write the client. The service itself is new code in shared perception. |
| [Open3D RaycastingScene](https://github.com/isl-org/Open3D) | Used inside can_see: how many points or pixels a sensor would get on the target | 0.20.0 | MIT | CPU only | Nothing in its code. Shared perception writes can_see and a version for many poses at once. |
| [Shapely](https://github.com/shapely/shapely) | Robot footprints from the Composer's cards | 2.2.0 | BSD-3-Clause | CPU only | Nothing in its code. The Composer writes the footprints. |
| [Pinocchio](https://github.com/stack-of-tasks/pinocchio) | Reach of the arm, for the card | 4.1.0 (Jazzy) | BSD-2-Clause | ROS 2 Jazzy, CPU only | Nothing in its code. The Composer computes the reach. |
| [Nav2 costmap (GetCost)](https://github.com/ros-navigation/navigation2) | Footprint check: is the spot free for this robot? | nav2_costmap_2d 1.3.14 (Jazzy) | Apache-2.0 (Nav2 also has LGPL-2.1 parts) | ROS 2 Jazzy, CPU only | Settings only. |

## Fix problems

### Why did it fail, and what now?

A failed grasp, a lost box and a pressed stop button need different answers. Each end status carries a class, a code with its source, a short text and evidence ids. Code reads the class before any AI model is asked. Each class has its own budget for the mission. When the budget is used up, the robots hold and the project lead is asked.

**Where it runs:** Hive desktop (Linux), CPU, inside the Executive service on 127.0.0.1:8788.

**How it works**

1. Class 1, retry in the agent: GRASP_FAILED or PATH_BLOCKED while the agent still has tries. The Executive never sees it.
2. Class 2, the world changed: OBJECT_NOT_FOUND, OBJECT_LOST, or PATH_BLOCKED after the agent's tries. Look, then repeat. Budget 2.
3. Class 3, this robot cannot do it here: LIMIT_WOULD_BE_EXCEEDED, SKILL_NOT_GRANTED, or all tries used up (BUDGET_SPENT, GRASP_FAILED). Give it to another robot whose card fits; else ask the project lead.
4. Class 4, busy or conflict: a robot yields. Change the order of the tasks and give motion to the next mover. Budget 3. If the agents report "stuck" after two such moves for one conflict, ask the project lead.
5. Class 5, safety or person: SAFETY_STOP, MANUAL_OVERRIDE. Suspend. Only the project lead goes on.
6. Class 6, unknown outcome: PROOF_FAILED, TIMEOUT, unknown attempt. Look once more, then ask the project lead. Budget 1.
7. Class 7, robot health: STALE_SENSOR, LINK_LOST, a stalled motor. The project lead decides. A lost link suspends the mission.
8. Class 8, Hive itself: MODEL_OUTAGE, planner error, too much context. The robots hold and the project lead decides.
9. Lost box: search with the drone, then pick, load and carry again. This is one class 2 cycle. An older fact that the box is in the gripper or on the deck does not count any more.
10. Call the planner for classes 2 and 3 only, with the class in the prompt. Give the changed plan to the approval envelope.

**Rules**

- The agent owns retries: 2 for the same approach, 3 for one family of approaches. The Executive never sends an attempt id again.
- A robot that is told to hold must hold. A mule under a deck lease must not drive off when another task fails.
- A budget that is spent means ask, never "try once more".
- Two search rounds without a box end the task as failed, "no box". That is not a success.
- No class 5 failure is ever repaired without the project lead.
- When a lost box is looked for again and no box or two boxes fit, code decides, never the model: the drone looks once more. No box counts as class 2, two boxes as class 6. If it stays unclear, the robots point and confirm: the rover stops in front of the box, and the drone looks at both.
- PRECONDITION_MISSING and BATTERY_LOW are class 2; GRASP_FAILED after all tries and SKILL_PAUSED are class 3; NO_SAFE_STATE is class 5; UNRESOLVED_UNCERTAINTY is class 6; MOTOR_FAULT is class 7; RECORD_FAILED is class 8.
- When a budget is spent or a class always asks, the Executive shows its own question with the reason and the pictures. No agent waits for that answer. The project lead answers in chat, which leads to a changed plan, or presses End.
- The extra looks and the pointing step stand in the approved plan. They need no new approval and do not use up the budget of 1.
- TIMEOUT means that one move or skill reached its own time limit and its result is not clear, so class 6 fits: look once more, then ask. A task itself has no time limit.
- Picked to fill a gap: classes 3, 5, 7 and 8 have no count, because they never repeat by themselves.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Class 2, look and repeat | 2 per mission |  |
| Class 4, change the order | 3 per mission |  |
| Class 6, look again | 1 per mission, then ask |  |
| Tries inside the agent | 2 for the same approach, 3 per family of approaches |  |
| Search rounds before "no box" | 2 |  |

**When something fails**

| If | Then |
| --- | --- |
| The drone cannot fly | The mission stops and the person decides. There is no backup. |
| Delivery is not proved | Go back to where the box was last seen and look again. |
| A failure has an unknown code | It has no class, so the robots hold and the project lead is asked. |
| A task is sent again after a failure | It carries the tries already spent, so the agent's count does not start at zero. |

**It is done when:** Each failure has a class and one of these results: a repair that runs, a new approval, a suspended mission or a question to the project lead.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [nav2_msgs](https://github.com/ros-navigation/navigation2) | Source of the driving error codes, such as NO_VALID_PATH and GOAL_OCCUPIED | 1.3.14 (Jazzy) | Apache-2.0 (Nav2 also has LGPL-2.1 parts) | ROS 2 Jazzy | Nothing in its code. We write a table from its codes to the eight classes. |
| [moveit_msgs](https://github.com/moveit/moveit_msgs) | Source of the arm error codes, such as NO_IK_SOLUTION | 2.6.0 (Jazzy) | BSD-3-Clause | ROS 2 Jazzy | Nothing in its code. Same table. |

### Is the change inside what was approved?

Plans change during a mission: a box is lost, or a view is not good enough. Asking the operator every time is slow, and a drone in the air can wait only two minutes. Never asking is not safe. So code puts each change into a class. If the operator allowed that class at approval, the change runs at once, with a notice and a Stop button. Anything else holds the robots and asks.

**Where it runs:** Hive desktop (Linux), CPU, inside the Executive service on 127.0.0.1:8788.

**How it works**

1. Compare the changed plan with the approved one and with the preview of the next stage.
2. Class "next stage": it matches the preview exactly. On by default.
3. Class "extra look": one more look or observe task, by a robot already in the mission, in an area already in the mission. On by default.
4. Class "repeat after a fresh look": same goal, object, robots, kinds of skill and areas. The operator chooses. It uses the recovery budget.
5. Class "another robot looks": a look moves to another mission robot whose can_see covers it. The operator chooses.
6. A robot is busy or yields: only the order of the tasks may change. This runs without asking while its budget lasts.
7. If the class is on and its budget is not used up, approve in code. The log then shows the name "envelope" and the new plan version instead of a person's name.
8. Show the change in chat with its class, reason, evidence ids, the difference, a Stop button and "Hold and ask me".
9. If the change has no class, or its class is off, hold the robots and ask.

**Rules**

- No class means ask.
- These always ask: a new goal, object, destination or area; a robot or skill that is not in the plan, except for a look; a full new plan; a spent budget.
- These always ask too: a safety or person stop, a robot health fault, a fault in Hive itself, and a grasp, release or place after "unsure".
- Code decides the class. A model never does.
- Code never approves over a person's change. When something that the approval counts has changed since, such as a robot package, the margins or home base, every change of the plan asks and says what changed.
- If an allowed look needs a flight, its "Pilot ready" step comes with it. It is a waiting task and does not suspend the mission.
- The operator sets the dial at each approval. For the first real runs it can start with only "next stage" on.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| World changed: look and repeat | 2 per mission |  |
| Busy or yield: change the order | 3 per mission |  |
| Unknown outcome: look again | 1 per mission, then ask |  |

**When something fails**

| If | Then |
| --- | --- |
| The class is allowed but its budget is spent | The robots hold and the operator is asked. |
| The operator presses "Hold and ask me" | The change stops and waits for an answer. |

**It is done when:** Every change after approval has either an envelope record or a person's approval in the log.

### Who may answer a robot's question?

An agent that is unsure does not guess. It stops and asks. The Executive answers in a fixed order: code from facts, then its AI model if nothing irreversible follows, then the project lead. A model alone never allows a grasp, a release or a place after such a question.

**Where it runs:** Hive desktop (Linux), CPU, inside the Executive service on 127.0.0.1:8788. The model runs on ARC. The project lead answers in the browser app.

**How it works**

1. Read the kind: retriable (may I try again?), unsure, or awaiting_grant (waiting for a lease).
2. If the agent waits for a lease, code grants it when it is free, with PUT /v1/grants/{grant_id}.
3. If a fresh look can settle it, send a look task. Answer when the fact is no longer contested.
4. If the answer commits to nothing irreversible, such as "search the next area", ask the Executive's model. It gets facts and the robot's report, never images.
5. Everything else goes to the project lead at once with an alert: any grasp, release or place, and any question that needs a look at an image.
6. Send the answer with POST /v1/attempts/{attempt_id}/answer: answer_id and kind retry, give_up, clarify or grant_ref.
7. Write who answered: code, model or the project lead.

**Rules**

- No time limit. The mission stays open until the project lead answers or ends it.
- Ground robots hold. A flying drone hovers up to 120 s, then flies back to its start spot and lands.
- The model sees no raw images.
- A model alone never allows an irreversible act.
- Code settles a wait for a right. A look settles which object, an unseen result, facts that disagree, a weak fact, or a goal this body cannot see. The model may say where to search next. The project lead settles more tries, pictures and the rest.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Time limit for an answer | none |  |
| Drone hover while it waits | 120 s, then it lands |  |

**When something fails**

| If | Then |
| --- | --- |
| The project lead does not answer | The robots keep holding. Nothing starts by itself. |
| The look does not settle the question | The question goes to the project lead. |
| The model does not answer for 3 minutes | The mission is suspended. |

**It is done when:** The agent got one answer with its own answer_id, and the log says who gave it.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [HTTPX](https://github.com/encode/httpx) | Sends the answer to the agent and the question to the model | 0.29.0 | BSD-3-Clause | CPU only | We write the answer call in the AgentGateway. |
| [Pydantic](https://github.com/pydantic/pydantic) | Strict types for the question and the answer | 2.14.3 | MIT | CPU only | We write the types. |

### Mission suspended

A stop should not throw the mission away. The robots stop through their gateways, without the Executive. The Executive only sees the stop and changes the state of the mission to suspended, with a reason. It keeps the plan, takes back the right to move and waits for the project lead. The same state is used when the Executive itself restarts.

**Where it runs:** Hive desktop (Linux), CPU, inside the Executive service on 127.0.0.1:8788.

**How it works**

1. See the stop in the gateway feed: latched true with its cause. The app does not have to tell the Executive.
2. Write suspended(reason) to the log. Reasons: stop_all, robot_stop, physical_stop, safety_stop, manual, app_gone, link_lost, agent_down, agent_silent, gateway_down, model_outage, executive_restart, person_step. Also lead_hold ("Hold and ask me") and failure (a broken sensor, motor or Hive part).
3. Throw away planner results that are still on their way.
4. Send a cancel to each live attempt. Mark it unknown if no answer comes. A result that still arrives is written down, but it starts no repair and uses no budget.
5. Tell each agent that the mission is suspended: PUT /v1/session with suspended set to true.
6. Mark waiting tasks interrupted, and close any plan that was not approved yet.
7. Take back every motion lease. It counts as held until the agent reports released. Keep the deck lease as "held, pending a fresh look".
8. Keep the operator's waiting messages for the new plan.
9. Run the safe-hold check: robots still, drone on the ground or landing, load held, state of the box known.
10. After a restart of the Executive: rebuild the state from the log, mark open attempts unknown, ask each agent for their status, check the rover's map session, show a banner and wait.

**Rules**

- The Executive is never in the stop path. A cancel is never the way to stop a robot. It sends only these stops itself: app_gone, when no app has been open for 10 s. Also drone_down, when the drone lands without a plan.
- Nothing starts motion by itself: not after a stop, a re-arm, a reconnect, an agent restart or an Executive restart.
- A suspended mission has no time limit. Only the drone's 120 s hover cap still runs.
- Suspend works even when the planner or a link is down.
- A lost map does not suspend. It ends the mission with map_lost.
- A person step in the approved plan is a waiting task, not a stop. "Done" plus a fresh look continues the same plan. Only an unplanned person step suspends.
- A forced drone landing stops every ground robot. They go on only when the drone is landed and disarmed, or the pilot has it, and the project lead resumes.
- A robot that a planned person step still has to bring in or is working on may be latched, unplugged or off the network. The app shows it as "waiting for a person", and it does not suspend the mission. This holds for the mule from the set-up until it stands re-armed on the square, and for the drone from the start of the battery swap until it is re-armed. A stop of any other robot, and STOP ALL, still suspend.
- A stop for an obstacle that clears by itself does not suspend the mission. The agent tries again. If its tries are used up, it reports "path blocked", and the Executive looks again. A touch or a person's stop still suspends.
- When the campus model stays silent, the agent asks once more after 3 minutes. The mission suspends only when that second request stays silent too. A silent planner suspends it after 3 minutes.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| From the first latched gateway to suspended | under 1 s (test target) | guess |
| Planner silent | 3 minutes |  |
| Executive hangs | 10 s, then systemd restarts it | guess |

**When something fails**

| If | Then |
| --- | --- |
| An agent does not confirm the cancel | The attempt is unknown and its lease counts as held. |
| The rover's map session changed | The mission ends with map_lost. |
| A gateway restarts | It comes back latched with gateway_start, so the robot stays stopped. |

**It is done when:** The reason is in the log, no attempt is live without a known or unknown mark, and no robot holds a motion lease.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [HTTPX](https://github.com/encode/httpx) | Sends the cancels and reads the gateway feeds | 0.29.0 | BSD-3-Clause | CPU only | We write the calls in the AgentGateway. |
| [systemd](https://github.com/systemd/systemd) | Watches the Executive and starts it again if it hangs | the one in Ubuntu 24.04 | LGPL-2.1-or-later, some parts GPL-2.0 (flag). A system service; Hive does not link to it | Linux | We write the unit hive-exec: Type=notify, WatchdogSec=10, Restart=on-failure, RestartSec=2, at most 3 starts in 300 s. |

### The project lead resumes or ends

Only the project lead can continue a suspended mission. During the stop, people may have moved boxes or robots, so old facts can no longer prove anything. Resume therefore starts with a fresh look that needs no motion. Then a new plan is made, and the project lead approves it like the first one.

**Where it runs:** The browser app at the desktop for the person; the Executive service on 127.0.0.1:8788 for the checks.

**How it works**

1. Check that every robot in the next plan is re-armed, in auto mode, with a fresh heartbeat. Leave out a robot that a person step in that plan still has to bring in or power up; it is re-armed inside that step.
2. Check that the map session is the same (every answer of shared perception names it), and that the drone is on the ground or with the pilot.
3. The project lead presses Resume. The project lead's name goes into the log.
4. Treat every fact from before the stop as stale for proof.
5. Take fresh looks that need no motion: robot status, gripper state, a LiDAR scan from the rover and the mule, and any camera that already sees the scene.
6. Put looks that need motion, such as a drone flight, into the new plan.
7. Make a new plan with the same goals, a new revision and new attempt ids.
8. The project lead approves it. Then the robots move.

**Rules**

- Re-arming a robot does not start any work.
- A resume plan is always outside the approval envelope, so the project lead always approves it.
- The resume plan does not use up the recovery budgets.
- Old attempt ids are never sent again.
- If the rover held the deck at the stop, it keeps that same right. After the approval the Executive names the rover's new attempt as its holder. The deck is never free in between.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Approvals needed to go on | 1 new approval |  |

**When something fails**

| If | Then |
| --- | --- |
| One robot is not re-armed | Resume stays disabled. |
| The map session changed | Resume is not possible. The mission ends with map_lost. |
| The fresh look shows another world | The new plan starts from what is seen now. |

**It is done when:** The project lead approved a plan that was made after the fresh look, or pressed End.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [FastAPI](https://github.com/fastapi/fastapi) | Serves the resume route | 0.168.4 | MIT | CPU only | We write the route. |
| [rclpy](https://github.com/ros2/rclpy) | Asks shared perception for fresh facts | 7.1.13 (Jazzy) | Apache-2.0 | ROS 2 Jazzy, CPU only | We write the calls in the WorldReader. |

## Finish

### Mission done, every step proved

The mission is not done when the mule says it arrived. The drone flies a second time and takes a color frame of home base. That one frame must show the red box, on the mule, inside the square. The mission closes only when the drone is back on its start spot, all leases are free and the files are saved.

**Where it runs:** Hive desktop (Linux), CPU, inside the Executive service on 127.0.0.1:8788.

**How it works**

1. The mule stops in the square. in_zone(mule, home_base) proves the mule's task only, not the delivery.
2. The Executive claims a hover spot 1 to 3 m beside home base, not over the mule, and sends the drone.
3. The drone takes the proof frame, flies back to its start spot and lands. The agent's judge models check the frame after landing.
4. Test three checks on one color frame that is newer than the mule's stop: in_zone(box_k, home_base), on(box_k, mule-01/deck) and color(box_k, red).
5. Ask shared perception to save the mission and wait for its list of saved files. Then test the end checks: landed(drone, pad_zone), still for every robot, every lease released, saved(mission).
6. Write the end event and show the report: each step with its proof and frame.

**Rules**

- Only the drone's color view proves the delivery.
- An "absent" report or an old fact never closes a goal.
- A clean run ends with its proof and has no stop, no limit refusal and no question to the project lead.
- Nobody is asked to clear the floor while a drone flies, also when the safety pilot flies it. The page says to wait until it has landed.
- The fixed arm station is not part of version 1. Home base is the destination.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Checks on the delivery frame | 3, from one frame | worked out |
| Drone flights in the demo | 2 | worked out |
| Judge models after landing | about 170 s | worked out |
| Hover beside home base | 1 to 3 m | guess |

**When something fails**

| If | Then |
| --- | --- |
| The box is not on the mule | It goes back to "last seen". The drone searches, then pick, load and carry run again. |
| The box is outside the square | The mule moves and the drone looks again. |
| The drone cannot fly | The mission stops and the person decides. |
| The judges reject the frame | The drone flies again. |

**It is done when:** The three delivery checks are proved from one fresh drone frame, the drone is on its start spot, every robot is still, every lease is released and the mission is saved.

**Still open**

- The drone's real flight time is not measured. The plan holds a battery swap between the search flight and the proof flight.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [rclpy](https://github.com/ros2/rclpy) | Reads the three facts and the drone's landed state | 7.1.13 (Jazzy) | Apache-2.0 | ROS 2 Jazzy, CPU only | We write the calls in the WorldReader. |

### End early with a checklist

A mission can also end without success: the project lead presses End, or the rover's map is lost. Robots may then stand anywhere, and the gripper may hold a box. So the Executive goes through a fixed list. Each point ends as done, needs a person, or unknown. Sensor data decides, not the command that was sent.

**Where it runs:** Hive desktop (Linux), CPU, inside the Executive service on 127.0.0.1:8788.

**How it works**

1. Every robot is stopped, by its heartbeat.
2. Drone in the air: hold, then land at the 120 s hover cap, or the pilot takes over.
3. Arm with a load: hold. Nothing opens the gripper to clean up.
4. Box caught in a handoff: record one of three states: still held; released but contested; on the deck with the arm still over it.
5. Leases: motion is taken back and confirmed. The deck stays held until the rover confirms the release and the arm is seen clear.
6. Live attempts are final or unknown. Waiting tasks are marked skipped. Waiting messages are canceled with a note.
7. Robots stay where they stopped. Their last poses are recorded.
8. Save the mission log, then the map and the world store.
9. Close the recording. If the file was cut short, run mcap recover.
10. Copy the export and command files into the mission folder.
11. Tell the agents that the mission ended.
12. Show a card that asks a person to clear the arena. Then write ended(reason), with the result of each point, as the last event of the mission log. The log stays open until then.

**Rules**

- End is always possible, even when the planner or a link is down.
- Robots do not drive home. Going home is a new mission or a manual drive.
- A stuck deck lease is never cleared by a timer.
- Picked to fill a gap: after End no command opens the gripper. A person puts something soft under the box, presses the rover's red button and takes the box out by hand. The red button cuts the power of the wheels and the arm, so the arm sinks onto its rest and the jaws go loose; the box can drop. It weighs about 0.24 kg.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Points on the list | 14 | worked out |
| Drone hover cap | 120 s |  |

**When something fails**

| If | Then |
| --- | --- |
| A point cannot be proved | It is shown as unknown, and a person checks it. |
| The gripper still holds a box | The list says "needs a person". |

**It is done when:** All 14 points (the steps about open tasks and about saving hold two each) are done, or marked "needs a person" or "unknown", and ended(reason) is in the log.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [MCAP command line tool](https://github.com/foxglove/mcap) | Repairs a recording that was cut short | mcap-cli v0.4.0 | MIT | CPU only | Nothing. We run mcap recover on a file that was cut short. |

### Mission log

If the Executive restarts, it must know what it had already told the robots. So it writes each step into a file before it acts. The state in memory is only a replay of this file. The same events are copied into the recording format, so that a replay shows decisions beside sensor data.

**Where it runs:** Hive desktop (Linux), CPU, inside the Executive service on 127.0.0.1:8788. The file is on the desktop's disk, in the mission folder.

**How it works**

1. Open one SQLite file in the mission folder that shared perception creates. It is separate from the world store's file.
2. Only the Executive writes to it. Rows are added, never changed.
3. Write and commit before acting: a goal before it is sent, a cancel before it is sent, a grant before it is given, a suspend before the replies.
4. Plan events: executive_started, mission_created, plan_proposed, plan_approved.
5. Task events: dispatch_intent, dispatch_receipt, agent_event, grant, revoke, released, proof.
6. Stop events: stop_seen, suspended, rearm_seen, handed_back, resume_requested, fresh_look, replan_approved, ending, ended.
7. Stamp the operator's name on approvals, re-arms, hand-backs, margins, Resume and End.
8. Also publish each event as JSON on the topic /hive/executive/events. The recorder that always runs saves it, so one MCAP file shows both.
9. Serve the list of missions with links to their recordings, and the count of clean runs for each robot at each speed level.

**Rules**

- One writer: the Executive.
- An action that is not in the log did not get permission to start.
- Browser-stored mission history is dropped.
- The recording always keeps keyframes, poses and the map. Raw sensor streams are kept only around events.
- Only the Executive asks for raw data around an event. It hears of failed tasks and of every stop at a gateway.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Files per mission | 1 SQLite file |  |
| Writers | 1 | worked out |

**When something fails**

| If | Then |
| --- | --- |
| The Executive crashes | It rebuilds the state from the file, marks open attempts unknown and stays suspended. |
| The disk takes no row | The mission is suspended and nothing new is sent. The Executive tries the disk again once a second. If the disk does not take the end of the mission within 10 seconds, the end page says that rows may be missing. |
| The recording is cut short | mcap recover saves what is there. |

**It is done when:** After a restart, the replay of the file gives the same mission state as before.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [SQLite](https://github.com/sqlite/sqlite) | Stores the log; one file per mission, WAL mode | the one that comes with Python 3.12 | Public domain | CPU only | We write the table, the event types and the replay into memory. |
| [MCAP Python library](https://github.com/foxglove/mcap) | Writes the events as JSON for replay | 1.7.0 | MIT | CPU only | We write a small copier with a JSON schema. |
| [Lichtblick](https://github.com/lichtblick-suite/lichtblick) | Replays a mission: the events beside map and cameras | 1.32.1 | MPL-2.0 (flag: changed files must stay open) | A browser | Nothing in its code. We write a layout; Caddy serves it at /lichtblick/. |
