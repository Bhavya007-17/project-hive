# Hive app: notes for every block

The website shows the flowchart, what to do and what is pending: https://bhavya007-17.github.io/project-hive/#software/app. This page keeps the details: how a block works, its rules, its numbers and what happens when it fails.

How sure a number is: **checked** (read in a data sheet or in the CAD), **worked out** (it follows from checked numbers), **guess** (replace it as soon as somebody knows better), **measure it** (nobody knows it yet).

**Built and tested** on 26 December 2026. The code is not in this repository yet: it is added as soon as everyone who wrote part of it has agreed to the Apache-2.0 license. Not built: the mission list with replay (after the first demo). The fleet status service is a task of its own.

## Start

### Open the app

The Hive app is one web page that runs everything. A person opens it on the desktop's own screen, or on a laptop through one SSH tunnel (an encrypted link into the desktop). There is no login: a desktop account is what lets a person in, and the whole Hive team gets one. The app asks for the operator's name once per session. The name goes on every important decision as a label for the record. It is not a password.

**Where it runs:** The browser on the Hive desktop. Laptops only for watching and for work on the simulation twin.

**How it works**

1. On the desktop, open http://localhost:8780 in the browser. Real-robot missions and all manual driving happen here, at the desktop's own screen.
2. To watch from a laptop, first run: ssh -N -L 8780:127.0.0.1:8780 -o ServerAliveInterval=2 -o ServerAliveCountMax=3 -o ExitOnForwardFailure=yes \<user\>@\<desktop\>. Then open the same address.
3. Off campus, connect the laptop to the VT VPN first, then use the same command.
4. Type your name when asked. It is stamped on approvals, re-arms, hand-backs, margins and person steps.
5. The app opens on the Mission tab. The other tabs are Fleet, Map (labeled Shared perception) and Composer. Models opens from the gear.
6. The current tab is kept in the web address, so a reload or a link lands on the same view.

**Rules**

- Anyone with a desktop account can drive a robot. Only people who may drive get an account.
- The operator's name is a label for the record, not security.
- A laptop never joins the robots' Wi-Fi network.
- No AI model key ever passes through the browser.
- Picked to fill a gap: any current browser works. The operator uses a current Chrome or Chromium on the desktop.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Address | http://localhost:8780 |  |
| A dead laptop is noticed after | about 6 s (2 s x 3 at both ends) | worked out |
| Browsers with SharedWorker | current Chrome, Edge, Firefox and Safari | checked |

**When something fails**

| If | Then |
| --- | --- |
| The tunnel drops | Only the laptop view goes dark. A manual hold ends by itself, because its keep-alive messages stop. |
| Windows laptop | It can watch through the tunnel and edit code. It runs nothing that talks to a robot. |

**It is done when:** The app is open and the header shows the operator name and a live status.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [OpenSSH](https://github.com/openssh/openssh-portable) | The tunnel from a laptop to the desktop | as shipped with Ubuntu 24.04 | BSD-style (several permissive licenses) | An account on the desktop | In /etc/ssh/sshd_config set ClientAliveInterval 2 and ClientAliveCountMax 3. |
| [React](https://github.com/react/react) | Draws the page | 19.3.0 | MIT | Browser | Nothing in its code. We write the components. |
| [Tailwind CSS](https://github.com/tailwindlabs/tailwindcss) | The dark theme with the coral accent, and the light theme | 4.3.5 | MIT | Build time only | Nothing. The Hive theme in src/styles.css stays as it is. |

### One front door for the app

Hive runs several programs on the desktop: the Executive, the Composer, a status service, the live map feed and one gateway per robot. The browser needs only one address for all of them. Caddy, a small web server, gives that address. It serves the built page and passes each request to the right program. It listens only on the desktop itself, never on the network, and it turns away requests that come from another web site.

**Where it runs:** Hive desktop, CPU, as the systemd service hive-caddy.

**How it works**

1. Listen on 127.0.0.1:8780 only, with plain HTTP/1.1. Its admin interface is a private Unix socket.
2. Filter by origin: a request whose Origin header names another site gets a 403. Every backend applies the same rule and also checks the Host header.
3. / serves the built app. /lichtblick/ serves the map viewer and the mission recordings.
4. /api/exec/\* goes to the Executive on 8788. /api/composer/\* goes to the Composer on 8789.
5. /api/gw/rover-01/\*, /api/gw/mule-01/\* and /api/gw/drone-01/\* go to the robot gateways on 8811, 8812 and 8813.
6. /ws/door2 goes to the live map feed on 8765. Every other /api/\* goes to the fleet status service on 8787.
7. Long streams share one SharedWorker per browser, so at least four of the browser's six connections stay free for short messages such as STOP.
8. systemd starts Caddy last, after the gateways and every other program, and restarts it within 0.5 s if it dies. On shutdown, the robots are stopped first and the gateways close last.

**Rules**

- Nothing listens on the network except SSH, the clock service and the robot links.
- The Caddy configuration changes only between missions.
- Feeds never use one HTTP connection each. They ride the live map WebSocket.
- Picked to fill a gap: the Executive itself checks the Origin and Host headers of every request, and it must do so before it commands a real robot. The built code does neither yet.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Front door | 127.0.0.1:8780 |  |
| Composer port | 127.0.0.1:8789 |  |
| Browser's connection limit on HTTP/1.1 | 6 per site, across all tabs | checked |
| Restart delay | 0.5 s | guess |
| Event stream during a Caddy reload | not cut: 20 of 20 events arrived, reload after event 5 (v2.11.9, plain HTTP/1.1) |  |

**When something fails**

| If | Then |
| --- | --- |
| Caddy dies | The STOP ALL button is dead until it restarts. A manual hold ends by itself, and the physical stops need no software. |
| The map viewer does not work under /lichtblick/ | Serve it as a second site on 127.0.0.1:8781. That adds one tunnel forward. |

**It is done when:** All pages load through 8780, and a request from a foreign site gets a 403 on every route.

**Still open**

- Two bench tests have not run: STOP must never stall with six tabs and the map open, and Lichtblick must work under /lichtblick/ through Caddy.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [Caddy](https://github.com/caddyserver/caddy) | The one front door on 127.0.0.1:8780 | v2.11.9 | Apache-2.0 | CPU only | Nothing in its code. We write the Caddyfile: the routes, the origin rule and stream_close_delay on /ws/door2. |
| [Origin and Host filter](https://github.com/caddyserver/caddy) | Drops requests sent by other web sites, at Caddy and again in every backend | Caddyfile rule | Apache-2.0 (Caddy) | CPU only | We write the rule: allow only http://localhost:8780 and http://127.0.0.1:8780. |
| [Vite](https://github.com/vitejs/vite) | Builds the page into static files; the dev server is for engineers only | 7.3.8 or later | MIT | Node 20.19 or later | Move it to devDependencies. Build with VITE_HIVE_API_URL=/api and VITE_HIVE_EXEC_URL=/api/exec. |
| [FastAPI](https://github.com/fastapi/fastapi) | Runs the Executive, Composer and fleet status programs behind the door | 0.168.4 | MIT | CPU only | Add the Origin and Host check to every program. |
| [systemd](https://github.com/systemd/systemd) | Starts Caddy last and restarts it if it dies | The Ubuntu 24.04 system package | LGPL-2.1 or later. A system tool, not linked into Hive code | Ubuntu 24.04 | We write hive-caddy.service: after all other Hive services, Restart=always, RestartSec=0.5. |

### Header with STOP ALL on every tab

The header is the same on every tab. Its most important part is the STOP ALL button. One press goes straight from the browser to the gateway of every robot at the same time. No AI model and no planner sits in between. The button is labeled as a software stop, because the physical stop on the robot is a separate thing. The header also shows which robot holds the right to move.

**Where it runs:** The browser. The stop goes through Caddy to the gateways on the desktop.

**How it works**

1. Show the tabs, the live status, the mission timer, the operator name and a count of waiting items.
2. Show one "moving" token with the robot that holds it. A hovering drone does not hold it. An arm moving on a parked rover does.
3. On STOP ALL, send POST /api/gw/\<id\>/stop with a stop id to every gateway in parallel.
4. Send it again every 0.2 s to each gateway until that gateway answers 202.
5. Show each robot on its own line: "stop sent", then "stopped (confirmed)" or "not confirmed".
6. Show red after 1 s with no answer, and amber after 1 s with an answer but no proof of standing still.
7. Say "stopped (confirmed)" only when the robot's own speed reading is zero and the link was good when the stop was sent. Check every 0.2 s for up to 5 s.

**Rules**

- STOP ALL never passes through an AI model, the planner or a relay program.
- The app does not tell the Executive to suspend. The Executive sees the latched gateways (stopped until a person re-arms them) and suspends the mission by itself.
- A stop never waits for the right to move.
- The old simulator drawer appears only with the fake fleet and a developer setting. It never shows with the twin or the real robots.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Resend a stop every | 0.2 s until answered |  |
| Red with no answer after | 1 s |  |
| Check for standing still | every 0.2 s, up to 5 s |  |
| Proposed key for STOP ALL | Esc, on every tab; not safe to count on in full screen, where the browser may take the key | guess |

**When something fails**

| If | Then |
| --- | --- |
| A robot does not answer the stop | Its line turns red. The robot's own command timeout stops it when the link is down. A person uses the physical stop. |
| The app or Caddy is dead | Use the red button on a ground robot; it needs no software. For a flying drone the pilot uses the remote. |
| A robot has no software stop of its own | It still stops, because the gateway sends zero speed. The app says "stop sent; no robot-side latch" and shows the robot's own stop state as unknown. |
| STOP ALL is pressed during calibration | All robots stop. The Composer marks the calibration run suspended and waits for the project lead. |

**It is done when:** After a press, every robot line reads "stopped (confirmed)".

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [Caddy](https://github.com/caddyserver/caddy) | Carries each stop to its own gateway | v2.11.9 | Apache-2.0 | CPU only | Nothing in its code. We write the Caddyfile with the routes. |
| [React](https://github.com/react/react) | Draws the header | 19.3.0 | MIT | Browser | Nothing in its code. We write the components. |

### Alerts when a person is needed

A mission can last more than an hour, so nobody will watch the screen all the time. The app calls the operator only when a person is really needed. There are four such moments: a plan waits for approval, a robot asks a question, the mission is blocked, or something stopped. Everything else is shown quietly inside the page.

**Where it runs:** The browser, driven by the same event stream as the Mission tab.

**How it works**

1. When the app opens, ask once for permission to show browser notifications.
2. Filter events: only approval waiting, question waiting, mission blocked, and stop pass.
3. Show a browser notification, play a sound, change the tab title and add a count in the header.
4. Clicking the notification opens the card that needs an answer.
5. Clear the count when the item is answered, in every open window.

**Rules**

- Only four kinds of event make a sound.
- An alert never answers anything by itself.
- The pressed button of the waiting mule and the drone going silent during a planned battery swap are expected. They are shown, but they make no stop alert.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Kinds of alert | 4 |  |

**When something fails**

| If | Then |
| --- | --- |
| The browser blocks notifications | The sound, the tab title and the header count still work, and the page says that notifications are off. |
| A person step waits, or the right to the deck is stuck | Both count as "mission blocked" and alert. Today neither raises an alert. |

**It is done when:** The operator hears and sees each of the four events and lands on the right card with one click.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| Notifications API | The message outside the page | browser standard | Browser standard | Permission from the user; localhost counts as secure | We write the small alert manager. |
| Server-Sent Events (EventSource) | Brings the events | browser standard | Browser standard | Browser | We write one SharedWorker that holds the stream for every open tab. |

## Run a mission

### Mission tab: type a goal, approve

The Mission tab is a chat. The operator types a goal in plain words, such as "deliver the red box to home base". The Executive answers with a question or with a plan card. The card shows every task, its robot, how Hive will prove it, and what cannot be proved. Nothing moves until the operator approves. The operator also sets how much Hive may change later without asking.

**Where it runs:** The browser. The Executive on the Hive desktop (127.0.0.1:8788) keeps the plan and the approval.

**How it works**

1. Type the goal and press Enter. A hint says that version 1 understands an object's kind, color and size only. The box is disabled, with the reason, when the Executive or the planner is down.
2. Answer a clarification card if the goal is unclear.
3. Read the plan card: each task, its robot, its success condition in plain words, the version of each robot card used, and what cannot be checked.
4. For a meeting place, see the target the planner named and the exact spot that code picked, with the reason.
5. Set the envelope dial: the kinds of change allowed without asking, such as an extra look, a repeat after a fresh look, or a previewed next stage. An unknown setting means "always ask".
6. Press Approve, Edit or Reject. The approval is tied to the fingerprint (hash) of this exact plan and carries your name. It also carries the name of the watcher at the physical stop.
7. While a drone is in the air, the card shows how much hover time is left.
8. During a mission, "Send now" and "Queue" send guidance to the planner. It goes through planning and approval, never straight to a robot.

**Rules**

- Nothing moves until a person approves.
- The planner names targets and relations, never numbers. Code picks the numbers.
- A change to a robot card, a limit, a margin or the list of checks voids the approval. A calibration change that only tightens limits keeps it.
- While an approval waits, ground robots hold. A flying drone hovers for up to 2 minutes, then lands.
- The old free-text command log and the Baseline planner button are removed from the app.
- For now only the project lead runs missions, because the key for the campus models is personal. Other people need their own key first, or a project key that the service allows.
- The dial lists only the kinds of change that the Executive defines and enforces.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Hover time while the drone waits | up to 120 s, then it flies back to its own pad and lands |  |

**When something fails**

| If | Then |
| --- | --- |
| The plan changed while the operator was reading | The approval is refused and the new plan is shown. |
| The planner gives no answer for 3 minutes | The mission suspends and the tab says so. There is no backup model. |

**It is done when:** The operator approved one exact plan, and the approval shows the name and the envelope.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [React](https://github.com/react/react) | Draws the chat and cards | 19.3.0 | MIT | Browser | Nothing in its code. We write the components. |
| [Caddy](https://github.com/caddyserver/caddy) | Carries /api/exec/\* to the Executive | v2.11.9 | Apache-2.0 | CPU only | Nothing in its code. We write the Caddyfile with the routes. |

### Mission tab: watch, answer, resume

Once a mission runs, the same tab shows what is really happening. Every task has a proof line: proved, failed or unproven, who saw it, when and with which sensor. When a robot has a question, or a person must do something by hand, a card appears here. After a stop, the mission is suspended, not ended. It goes on only when the operator re-arms the robots and presses Resume.

**Where it runs:** The browser. Data comes from the Executive as one stream of events; the mini-map is fed by the live map feed.

**How it works**

1. Show a strip with the mission's stages, and each task as submitted, working, input required, completed, failed, rejected, canceled, unknown or interrupted. "Unknown" is never shown as "failed".
2. Show the proof line under each task, with a "why?" link that opens the saved camera frame. GET /api/exec/missions/{mission_id}/frames/{observation_id}.
3. For a failure, show the reason class, the evidence, what was tried and how many repeats are left.
4. For a plan change, show one of two cards: "Needs your approval", or "Applied inside your approval" with Stop and "Hold and ask me".
5. In the inbox, show each robot's question with the camera frame, the options and how long the robot has been holding. Show who answered: code, the Executive's model or the operator.
6. Show the rover-to-mule handoff as one sequence with one proof. If the right to the deck is stuck, a Release button frees it.
7. Show person-step cards, such as "Place the drone on its own pad", with Done and Can't. "Pilot ready" before each flight is such a card.
8. After a stop, show "Suspended" with the reason, such as a stop, a lost link, a silent agent or a restart. Resume works only when every needed robot is re-armed. A robot that a later person step brings in, such as the waiting mule, does not count yet. Then Hive looks again, plans again and asks for approval.
9. On End, show the end checklist: robots stopped, drone landed, arm holding its load, box position, records saved, arena handed back.
10. Show a mini-map with the robots, the box and the planned spots.
11. For each step an agent's model took, open a drawer that shows the snapshot the model saw.
12. When a campus model changed and its short test passed, show a quiet notice with the time: "model changed, test passed, approval kept".

**Rules**

- Any grasp, release or place question goes to the operator. The model may answer only reversible ones, from facts and never from images.
- Nothing resumes by itself after a stop, a lost link or a restart.
- The right to the deck never expires by itself while a box may be half on it.
- When no app has been open for 10 s, the Executive sends no new task, suspends the mission and stops every robot.
- A suspended mission has no time limit. It ends only when a person presses End, or when the map is lost.
- The app warns before its last tab closes during a mission.
- If a person presses "Can't" on a planned step, the robots hold, and the project lead picks "Try again" or "End the mission". There is no "Skip", because the next step counts on this one.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Retry budget: the world changed | 2 look-and-repeat cycles |  |
| Retry budget: busy or moved aside | 3 re-orders |  |
| Retry budget: unknown outcome | 1 more look, then ask |  |
| App counts as gone after | 10 s with no open event stream |  |
| Expected mission length | 19 min to 1 h 42 min | worked out |

**When something fails**

| If | Then |
| --- | --- |
| Nobody answers a question | There is no time limit. Ground robots hold; a flying drone lands after 2 minutes. |
| Every app window is closed for 10 s | The Executive suspends the mission and posts a stop to every gateway. |
| The Executive restarts | The tab says "Executive restarted; mission suspended" and counts the tasks whose result is unknown. |

**It is done when:** The mission shows completed with a proof on every task, or ended with the checklist closed.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| Server-Sent Events (EventSource) | One stream of mission events instead of asking twice a second | browser standard | Browser standard | Browser | We write one SharedWorker that holds the stream for every open tab. |
| [FastAPI](https://github.com/fastapi/fastapi) | Sends the events from /api/exec/events | 0.168.4 | MIT | CPU only | Add the routes for resume, end and the mission list, and the proof and reason fields. |
| [React](https://github.com/react/react) | Draws the cards | 19.3.0 | MIT | Browser | Nothing in its code. We write the components. |

### Mission list and replay

Every mission is kept on the desktop, not in the browser. A person opens the list, picks a mission and sees the goal, the plan versions, what each robot did and the proof for each step. If a recording exists, one click opens it in Lichtblick, where the map and the sensor data play back in time.

**Where it runs:** The browser. The log is a SQLite file and the recordings are MCAP files, both on the desktop disk.

**How it works**

1. Ask the Executive for the mission list and show the goal, date, operator, result and length.
2. Open one mission: plan versions, task results, proofs, questions and who answered them.
3. Press Replay to open its recording file (MCAP) in Lichtblick.
4. Move along the timeline. Mission events are in the recording too, so the map and the log stay in step.
5. Mark runs from the simulation twin with a SIM tag.
6. Press "Export run" to save the whole mission as one file.
7. For each step of a robot, open a drawer with what its model saw: the words, the camera picture and the drawing of the LiDAR scan.

**Rules**

- A replay is for people. It never counts as proof in a later mission.
- The mission log is only added to, never rewritten.
- Logs, facts and key pictures are never deleted. When recordings pass 500 GB, the oldest raw buffers go first.
- The mission list and Replay are built after the first demo. Until then a person opens a recording file in Lichtblick by hand.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Built browser list | 20 missions, kept in one browser | checked |
| Disk space of a typical mission | about 1.4 GB kept always, plus 1.8 GB of raw buffers | guess |
| What 500 GB hold | about 150 typical missions; the disk size is an assumption | guess |

**When something fails**

| If | Then |
| --- | --- |
| A recording was cut off by a crash | Repair it with the mcap recover tool. What was written before the crash is kept. |
| There is no recording | The log and the proofs still open; Replay is grayed out. |

**It is done when:** A finished mission opens from the list and plays back in Lichtblick.

**Still open**

- Playing a large file through Caddy has not been tested.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [Lichtblick](https://github.com/lichtblick-suite/lichtblick) | Plays the recording | 1.32.1 | MPL-2.0 (flag: file-level copyleft; no duty while we run it unchanged inside the lab) | Browser with WebGL2; no server GPU | Nothing in its code. Open it with ?ds=remote-file&ds.url=\<address of the MCAP file\>. |
| [rosbag2 with MCAP storage](https://github.com/ros2/rosbag2) | Writes the recordings during a mission | rosbag2_storage_mcap 0.26.11 (Jazzy apt) | Apache-2.0 | Disk space on the desktop | Nothing in its code. We run two recorders: one all the time for small data, one with a rolling 600 MB buffer for cameras and LiDAR. We choose the topics and the length of the event window. |
| [MCAP](https://github.com/foxglove/mcap) | The recording file format, and the library that adds the mission events | Python library 1.7.0 | MIT | CPU only | We add one channel with the mission events. |
| [MCAP command-line tool](https://github.com/foxglove/mcap) | Repairs a recording that was cut off (mcap recover) | mcap-cli v0.4.0 | MIT | CPU only | Nothing. |
| [Caddy](https://github.com/caddyserver/caddy) | Serves the recording files next to the viewer | v2.11.9 | Apache-2.0 | CPU only | Nothing in its code. We write the Caddyfile with the routes. |
| [SQLite](https://github.com/sqlite/sqlite) | Holds the mission log that the replay reads | 3.45.1 in Ubuntu 24.04 | Public domain | CPU and disk | Nothing in its code. The replay only reads the log. |

## Watch and drive

### Fleet status service

Each robot has its own gateway, and each gateway reports only its own robot. This service asks all of them, notices when one goes silent, and sends the app one list that is always complete. The Fleet tab and the header read it.

**Where it runs:** Hive desktop, 127.0.0.1:8787.

**It is done when:** With three fake gateways the list is right after every change, and a gateway that is switched off reads "lost" within 3 seconds.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| Server-Sent Events (EventSource) | The status stream: about once a second, and at once on a change | browser standard | Browser standard | Browser | We write one SharedWorker that holds the stream for every open tab. |
| [FastAPI](https://github.com/fastapi/fastapi) | The status-only service on 8787 | 0.168.4 | MIT | CPU only | Keep the list and the stream; remove every command route. |

### Fleet tab: see and re-arm every robot

The Fleet tab lists every robot that passed onboarding. For each one a person sees who controls it, whether the link is alive, whether its clock is right and what it is waiting for. This is also where one robot is stopped, re-armed after a stop, or driven by hand. The list comes from the approved robot packages, so nobody types a robot in here.

**Where it runs:** The browser. The fleet status service on the desktop (127.0.0.1:8787) reads the gateways and sends the status on.

**How it works**

1. Load the robot list from the approved Composer packages. Each robot keeps one id everywhere, such as rover-01.
2. Show a mode chip: agent, manual, stopped (latched) or holding, with who set it and when.
3. Show the link age: amber after 0.3 s, red after 1 s. A robot whose link was lost stays stopped when the link returns, and waits for a person to re-arm it.
4. Show how long the robot's model has been thinking: amber after 90 s, red after 3 minutes.
5. Show the drone's hover time counting down from 2 minutes, and whether the drone's own link-loss settings are right.
6. Show the onboarding state (live, pending test, paused, motion refused, calibrating), the clock state, a pressed physical stop, and a badge for waiting questions.
7. Give every value a source badge: read from code, observed, measured or margin. Battery is a plain number with no colors or warnings.
8. Offer Stop for this robot and Drive by hand.
9. Offer Re-arm, one robot at a time, with the operator's name. It is grayed out, with the reason, while the link or clock is bad or the physical stop is pressed.
10. For engineers, list the robot's topics and open simple viewers: LiDAR, image and values. Also show the log of commands that a limit refused or cut down, with the limit that was hit.
11. Show how many clean runs each robot has at its current speed cap. A clean run ends with proof and has no stop, no refused command and no question to a person.
12. All of this reaches the tab from one small program on the desktop, the fleet status service on port 8787. It has no route that commands a robot.

**Rules**

- Hive shows no charge warning in version 1. The battery is a number only.
- Re-arming needs a named person. The app never re-arms by itself.
- Robots start latched. The first re-arm is a deliberate act.
- No value is shown without its source.
- The fleet service reads link, clock, stop and battery voltage from the gateways, the thinking time from the agents, the onboarding state from the Composer and the clean runs from the Executive.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Link amber / lost | 0.3 s / 1.0 s | worked out |
| Model thinking: amber / red | 90 s / 3 min |  |
| Drone hover while waiting | 2 min, then it lands |  |

**When something fails**

| If | Then |
| --- | --- |
| The physical stop does not report its state | The app shows "unknown". By plan the rover and the mule report it on their stop topic, and the drone reports its kill switch. Re-arming still needs a person who has looked at the robot. |
| The fleet service dies | The status goes stale and says so. STOP ALL still works, because it goes straight to the gateways. |

**It is done when:** Every onboarded robot shows a live state with its source, and none shows a value the app cannot explain.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| Server-Sent Events (EventSource) | The status stream: about once a second, and at once on a change | browser standard | Browser standard | Browser | We write one SharedWorker that holds the stream for every open tab. |
| [FastAPI](https://github.com/fastapi/fastapi) | The status-only service on 8787 | 0.168.4 | MIT | CPU only | Keep the list and the stream; remove every command route. |
| [three.js](https://github.com/mrdoob/three.js) | Draws the robot's 3D model | 0.170.0 | MIT | WebGL2 in the browser | Nothing in its code. Load the robot's own model from the Composer instead of the three preset car models. |
| [React](https://github.com/react/react) | Draws the tab | 19.3.0 | MIT | Browser | Nothing in its code. We write the components. |

### Drive a robot by hand

A person can move any robot from the Fleet tab with simple hold-buttons: drive and turn, up and down, take off and land, arm joints, gripper. The buttons are drawn from the robot's own remote-control list, made during onboarding, so each robot shows only what it can do. Speeds are fixed and slow. The robot moves only while the button is held.

**Where it runs:** The browser at the desktop's own screen. The deadman, the limits and the filters run on the desktop CPU; the drone uses its Offboard stream.

**How it works**

1. Draw one button for each entry of the robot's remote-control list. Keys work too: WASD or arrows, and Space to stop.
2. Gray a button out, with the reason, until its slow creep test has passed during onboarding.
3. The first press takes manual control. Any goal the robot's agent has is canceled. Only one person holds a robot at a time.
4. While the button is held, send a keep-alive every 0.25 s to that robot's gateway.
5. The gateway sends the button's fixed speed at 10 to 20 Hz through the priority filter and the speed-smoothing filter, applies the limits, and sends it on the robot's normal command input.
6. On the rover and the mule, the obstacle filter still slows or stops the robot near things.
7. On release, a hidden tab, a lost window focus or a closed page, the app tells the gateway to send zero speed at once. This does not lock the robot, so the next press moves it again.
8. If keep-alives stop for 0.5 s, the gateway stops the robot by itself.
9. Show the robot's camera as its own JPEG frames, with a badge for the age of the picture.
10. When done, the project lead presses "Hand back", and the name is stamped on it. The agent never takes control back by itself.

**Rules**

- Hand-driving happens only at the desktop screen, never through a laptop tunnel.
- There is no speed slider. A speed changes only through a new onboarding test.
- Hive never publishes on a robot's own manual input. Its own remote control keeps that.
- When the drone pilot takes over by radio, the app shows "Safety pilot has control" and its buttons go dead.
- The drone's PX4 accepts stick input only from the pilot's radio (COM_RC_IN_MODE=0). App buttons reach it through the gateway's Offboard stream.
- Picked to fill a gap: the arm's buttons come from the rover's remote-control list, like all others: one button for each joint and direction, and two for the gripper. They stay gray until the arm has passed its creep test.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Keep-alive while held | every 0.25 s | checked |
| Deadman | 0.5 s (the built code has 1.0 s) |  |
| Command rate to the robot | 10 to 20 Hz on the ground, 20 Hz for the drone | worked out |
| Camera rate asked from robots | 5 to 10 frames per second |  |
| Creep speed, rover and mule | 0.1 m/s and 0.3 rad/s | guess |
| Creep speed, arm | 10 % of arm speed; one joint, at most 5 degrees per press | guess |
| Creep speed, drone | 0.25 m/s across, 0.2 m/s up or down | guess |
| Speed steps, rover and mule | 0.1, 0.2, 0.3, 0.4 m/s with 0.3, 0.5, 0.75, 1.0 rad/s; the rover stops at the third step | guess |
| Speed steps, arm | 10, 25, 50 % of arm speed | guess |
| Speed steps, drone | 0.25, 0.5, 0.8 m/s across; 0.2, 0.3, 0.4 m/s up or down | guess |
| Speed filter: goes to zero without input after | 0.5 s | worked out |

**When something fails**

| If | Then |
| --- | --- |
| The deadman stops a robot falsely once or more in 10 minutes in the test | The value goes back to the project lead. It is not raised quietly. |
| The camera picture is old | The age badge turns red. Driving does not depend on the picture. |
| An unsafe setting is still open in the gap report | All buttons for that robot stay grayed out. |

**It is done when:** The robot moved only while the button was held, and its speed reads zero after release.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [twist_mux](https://github.com/ros-teleop/twist_mux) | Priority filter: a manual command always beats an agent command, and each input expires after 0.5 s | 4.5.0 (Jazzy apt) | Apache-2.0 | ROS 2 Jazzy, CPU only | We write its YAML: inputs cmd_vel_manual, cmd_vel_agent and cmd_vel_nav with 0.5 s timeouts, manual above agent. |
| [nav2_velocity_smoother](https://github.com/ros-navigation/navigation2) | Speed filter: caps speed and acceleration, and ramps to zero when its input stops | 1.3.14 (Jazzy apt) | Apache-2.0 | ROS 2 Jazzy, CPU only | Only its YAML: the robot's limits, and velocity_timeout at 0.5 s in place of the default 1.0 s. |
| [nav2_collision_monitor](https://github.com/ros-navigation/navigation2) | Obstacle filter for the rover and the mule: slows or stops near something the LiDAR sees | 1.3.14 (Jazzy apt) | Apache-2.0 | A LiDAR; runs as part of the robot's own software | Only its YAML: the stop and slow zones, from the measured footprint. |
| [MoveIt Servo](https://github.com/moveit/moveit2) | Turns held arm buttons into smooth small arm moves | 2.12.4 (Jazzy apt) | BSD-3-Clause | ROS 2 Jazzy, a MoveIt setup for the arm | Only its YAML for the chosen arm. |
| [compressed_image_transport](https://github.com/ros-perception/image_transport_plugins) | The robot's own JPEG camera topic, passed through to the browser | 4.0.7 (Jazzy apt) | BSD-3-Clause | Part of the robot's own software; Hive installs nothing on a robot | Nothing. Frames pass through unchanged, with no new encoding on the desktop. |
| [Foxglove SDK](https://github.com/foxglove/foxglove-sdk) | Carries the JPEG frames to the browser on the live map connection | Python 0.34.0 | MIT | CPU only, Python 3.10 or later | We write the server that sends the world. Client publishing, services and parameters stay off. |
| [Caddy](https://github.com/caddyserver/caddy) | Carries the hold messages | v2.11.9 | Apache-2.0 | CPU only | Nothing in its code. We write the Caddyfile with the routes. |

### Map tab: the live shared map

The Map tab, labeled Shared perception, shows the one picture of the world that all robots share. A person sees the robots, boxes, surfaces and zones, and can check who saw each fact and when. The colors show how fresh a fact is. Version 1 uses Lichtblick, an open-source viewer, inside the app. The tab is for looking only: nothing on it can move a robot.

**Where it runs:** The browser draws it. The feed is a small server on the desktop (127.0.0.1:8765), reached through Caddy at /ws/door2.

**How it works**

1. Open Lichtblick inside the tab, already connected to the live map feed and with Hive's own layout loaded.
2. Show objects by status: observed, stale, predicted or contested, each in its own color.
3. Show each robot's position.
4. Show who saw an object, when, and with which sensor. The "why?" link opens the saved camera frame.
5. Let the person ask for a view from one robot, or a live feed with a frame rate and an end time.
6. Offer "Open in a new window" for a second screen.
7. On the Mission tab, show a small 2D version with robots, the box and the planned spots.

**Rules**

- The map is read-only. Publishing from the viewer is switched off at the server.
- A predicted fact is always marked as predicted, never as seen.
- A live feed always has an end time and a rate cap.
- Lichtblick stays at its pinned version; anyone who changes a Lichtblick file must keep that file open (MPL-2.0).
- The app asks for a view with POST /api/exec/views. The Executive passes the request on to shared perception.
- Picked to fill a gap: an object is selected in the app's own list, not in the viewer. The app and the embedded viewer cannot talk to each other.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Live map feed | 127.0.0.1:8765 |  |

**When something fails**

| If | Then |
| --- | --- |
| The feed drops | The viewer says it is disconnected. Missions go on; the map only shows. |
| Lichtblick does not run under /lichtblick/ | Serve it as its own site on port 8781. |

**It is done when:** The tab shows the live robots and boxes with colors that match the store, and offers no way to command a robot.

**Still open**

- The run under a sub-path with the live connection is a bench test that has not run.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [Lichtblick](https://github.com/lichtblick-suite/lichtblick) | The live 3D map viewer, embedded in the tab | 1.32.1 | MPL-2.0 (flag: file-level copyleft; no duty while we run it unchanged inside the lab) | Browser with WebGL2; no server GPU | Nothing in its code. We write a layout file (JSON) in the app repo and load it with ?ds=foxglove-websocket&ds.url=ws://localhost:8780/ws/door2&layoutUrl=... No publish panels in the layout. |
| [Foxglove SDK](https://github.com/foxglove/foxglove-sdk) | Sends the world to the viewer over a WebSocket | Python 0.34.0 | MIT | CPU only, Python 3.10 or later | We write the server that sends the world. Client publishing, services and parameters stay off. |
| [Detection throttle](https://github.com/foxglove/foxglove-sdk) | Merges fast detection updates so the viewer gets a steady, capped rate | our code in the live map server | MIT (Foxglove SDK) | Desktop CPU | We write it. The SDK has no such filter. |
| [Caddy](https://github.com/caddyserver/caddy) | Serves the viewer at /lichtblick/ and passes /ws/door2 | v2.11.9 | Apache-2.0 | CPU only | Nothing in its code. We write the Caddyfile with the routes. |

## Set up

### Composer tab: add and review a robot

This tab is where a new robot joins. A person gives Hive the robot's code and settings. The Composer reads them, and this tab shows what it found: sensors, motors, limits, skills and gaps. Each fact stands next to the exact lines it came from. The person fixes, answers or accepts, signs the safety margins and approves. After calibration, the same tab asks for the final approval.

**Where it runs:** The browser. The Composer service on the desktop (127.0.0.1:8789) does the work.

**How it works**

1. Add a robot: give the code repository, parameters and robot model (URDF). For a drone, give the flight controller's parameter file and firmware version. Mark each missing item "not provided".
2. Pick the software setup when the code has more than one, and fill in the join fields such as the command entry point (where Hive's commands enter the robot's own software).
3. Read the review panes: facts with their code lines, matches by level (L4 exact and L3 same structure count, L2 needs a person's yes, L1 and L0 become gaps), skills granted or blocked, gaps, data streams, and the remote-control list.
4. See what was hidden (secrets) and what looked like planted instructions in the code.
5. For each item choose approve, correct, reject or ask. Items already viewed are marked.
6. Sign each safety margin: value, unit, the limit it tightens, name and date.
7. Approve once. The click covers both the description and the calibration plan, and records a fingerprint (hash) of each.
8. After calibration, compare the new version with the approved one and give the final approval.
9. Later, see drift: what changed on the live robot, with "Add again" to start over.

**Rules**

- Nobody types a measurement here. A person signs margins; everything else is read, observed or measured.
- Any change to the input voids the approval.
- Secrets are shown only as "present" with a short hint.
- A robot does not go live without a person's final approval.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Composer service | 127.0.0.1:8789 |  |
| Approvals per robot | 2: before calibration, and after it |  |

**When something fails**

| If | Then |
| --- | --- |
| The person rejects a fact | It goes back to the Composer as a gap, and the bundle (all facts, matches, skills and gaps under review) is built again. The robot stays off the fleet. |
| The code changes during review | The approval is void and the robot is read again. |

**It is done when:** Both approvals are recorded with the name, the date and the fingerprints of what was approved.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [Shiki](https://github.com/shikijs/shiki) | Shows code evidence with colors and marked lines | 4.8.2 | MIT | Browser | Nothing. We pass the file, the language and the lines to mark. |
| [CodeMirror merge view](https://github.com/codemirror/merge) | Shows two versions of a robot description side by side | 6.13.0 on npm | MIT | Browser | Nothing. Used read-only. The GitHub copy is archived; the project moved to the docs address. |
| [TanStack Table](https://github.com/TanStack/table) | Sorts and filters the long lists of facts and gaps | 9.3.7 (@tanstack/react-table) | MIT | Browser | We write the columns and the Hive look. |
| [react-resizable-panels](https://github.com/bvaughn/react-resizable-panels) | Split view: facts on the left, evidence on the right | 4.28.0 | MIT | Browser | Nothing. |
| [Caddy](https://github.com/caddyserver/caddy) | Carries /api/composer/\* to the Composer | v2.11.9 | Apache-2.0 | CPU only | Nothing in its code. We write the Caddyfile with the routes. |

### Composer tab: run the calibration

After the first approval, the robot must be measured and tested. This board walks two people through it, one item at a time: driving and turning, sensor positions, size, and each skill. One person runs the app. The other is named as the watcher at the physical stop. For ground and arm moves the operator holds a button the whole time. For the drone, a safety pilot holds the radio.

**Where it runs:** The browser at the desktop screen. The Composer runs the plan; holds go to the robot gateway.

**How it works**

1. Show the work list by phase, with what is done, waiting, skipped or failed.
2. Show that the Composer has asked the Executive for the right to move. No mission runs meanwhile.
3. Name the watcher at the physical stop. For a drone step, wait for "Pilot ready".
4. Compare the live robot with its description: nodes, topics, rates and clocks.
5. Show person-step cards such as "Place the test box", with Done and Can't.
6. Run each motion test only while the button is held. Show the speed cap and how far the robot may go.
7. Show each result with its spread and its source. A failed item can be skipped; the skill that needs it stays blocked.
8. Hand the right to move back and send the results to the final approval.

**Rules**

- Every motion test has a named person at the physical stop.
- Every drone test has a safety pilot with the radio.
- No mission runs during calibration.
- No printed targets or markers. Boxes and other robots serve as references.
- Every motion test has two people: one at the app who holds the button, and one beside the red button.
- A small screen comes first, because the motion tests need it: hold button, watcher's name, "Pilot ready" and a stop for this robot. The full board follows before the whole mission runs.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Work items | 23 in phases 0 to 7 | checked |
| Time for the whole fleet | about one 2-hour session | guess |
| Cap of one small test drive | 0.3 m, 2 s, 45 degrees | guess |
| Cap of one speed test | 1.0 m, 5 s | guess |
| Marked, empty test lane | distance cap + 1.0 m long, robot + 1.0 m wide | guess |
| Watcher stands from the physical stop | at most 1 m | guess |
| Drone pilot stands outside the flight space | at least 2 m | guess |

**When something fails**

| If | Then |
| --- | --- |
| The person lets go of the button | The robot stops and the step stops with it. |
| An item fails | Skip it. Its skill stays blocked and the gap report says why. |
| A test needs another robot that has not joined yet | The test is put off. It runs when that robot is added. |

**It is done when:** Every item is passed, or skipped with its reason, and the results are ready for the final approval.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [Caddy](https://github.com/caddyserver/caddy) | Carries the board to the Composer and the holds to the gateway | v2.11.9 | Apache-2.0 | CPU only | Nothing in its code. We write the Caddyfile with the routes. |
| [React](https://github.com/react/react) | Draws the board | 19.3.0 | MIT | Browser | Nothing in its code. We write the components. |

### Models page: one model per job

This page opens from the gear. It lists every job in Hive that uses an AI model, with one slot per job. Each slot names one exact model, where it runs and whether it passed a short check (a canary: a few known questions sent before a session). There are no backup models. If a model fails its check, the page says so and a person picks another. Keys are never typed here.

**Where it runs:** The browser. The Executive saves the choice in a file on the desktop; each program that calls a model reads it there.

**How it works**

1. Group the slots by job: robot brain, looking, action check, "done" judge, planner, perception and Composer.
2. For each slot show the exact model id, the address it is called at, the thinking level, and a tag: campus, cloud or desktop.
3. Show the last check: passed or failed, how long it took and when.
4. Press Test to run the check now. Changing a slot always runs it first.
5. Refuse a robot brain or a planner that would run on the desktop's RTX 3060. Perception models may run there.
6. For Google's perception model, keep it off until a person's consent is recorded with name and date. Then show a banner that lab images go to Google.
7. Show for each key only "present" or "missing".
8. Show the list of tuned constants, read-only, with who signed it.

**Rules**

- One model per job, with no backup model, service or key.
- Keys live only in a protected file on the desktop. A person adds them at the desktop.
- When the service puts a new version behind the same model name and the check passes, the approved plan stands and the change is logged.
- The page never shows a key, not even part of it beyond "present".
- A person changes a slot only while no mission runs or while it is suspended. A plan is approved for its models.
- One robot can have its own setting for the robot brain, such as less thinking for the drone, which must answer while it hovers.
- Google's robot model is switched on only after the people in the lab have been told and have agreed. The project lead, or a person the project lead names, records that here.
- Picked to fill a gap: the planner slot starts with DeepSeek-V4.1-Flash. The planner test on ARC confirms it or names a better one.
- Picked to fill a gap: the consent and the model choice stand in the desktop's file of model slots. The filter server reads that file, so no other message is needed.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Longest answer from the campus API without streaming | 8,000 tokens | checked |

**When something fails**

| If | Then |
| --- | --- |
| A model fails its check | Its slot shows "degraded" and the jobs that need it do not start. A person picks another model. |
| A model is withdrawn by its vendor | The slot shows the end date. A person chooses the next one. |

**It is done when:** Every job needed for the mission has one model with a passed check from this session.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| ARC LLM API | Virginia Tech's campus models: the robot brain, the action check and the planner | OpenAI-style API at https://llm-api.arc.vt.edu/api/v1 | Free campus service; each model has its own license | Internet and a personal key that is never shared | Nothing. We store its address and the model id in the slot. |
| DeepSeek-V4.1-Flash | Shown in the robot brain slot and the looking slot | as served by ARC | MIT | ARC's GPUs; none of ours | Nothing on this page. The prompts are written in the agent part. |
| d3-mini | Shown in the action-check slot | as served by ARC | Apache-2.0 | ARC's GPUs; none of ours | Nothing on this page. The questions and score bands are written in the agent part. |
| GPT-6 Sol through HokieAI | Shown in the "done" judge slot | GPT-6 Sol | Closed model behind an API; Virginia Tech's data terms apply | Internet and HokieAI API access | Nothing on this page. The questions are written in the agent part. |
| Gemini Robotics-ER 2 | Shown in the perception slot; off until consent is recorded | gemini-robotics-er-2-preview | Closed model behind an API; Google terms apply | Internet, a Google API key, recorded consent | Nothing. The call code is in the perception part. |
