# Composer: notes for every block

The website shows the flowchart, what to do and what is pending: https://bhavya007-17.github.io/project-hive/#software/composer. This page keeps the details: how a block works, its rules, its numbers and what happens when it fails.

How sure a number is: **checked** (read in a data sheet or in the CAD), **worked out** (it follows from checked numbers), **guess** (replace it as soon as somebody knows better), **measure it** (nobody knows it yet).

## Take the code

### Take a frozen copy of the robot's code

A person adds a robot by giving Hive a read-only copy of its files. Every file is pinned by a content hash, so each later fact can point back to the exact text it came from. The Composer can describe only what it is given; calibration checks the rest on the real robot. The robot's code is never changed, and nothing is installed on the robot.

**Where it runs:** Hive desktop (the main Linux machine), CPU, in the Composer service. The form is in the Hive app.

**How it works**

1. Give the robot one id, for example rover-01. The Composer owns it; the host name, the ROS domain and the topic prefix are set to match it.
2. Take the robot's code from the team's Git host, pinned to a commit or a content hash. It is not copied off the robot.
3. Take the parameter files (ROS 2 parameter YAML) and the launch files that sit with the code.
4. Take the URDF (the robot's body file), or the xacro that builds it, with the arguments the real robot uses. For an arm, take the SRDF (arm groups and gripper) when there is one.
5. For a MAVLink vehicle, take instead: the parameter file (.params, .parm or a ground-station export), the firmware version and build target, and the airframe (PX4 airframe script, or ArduPilot FRAME_CLASS and FRAME_TYPE).
6. Take the ROS environment: ROS_DOMAIN_ID, RMW_IMPLEMENTATION, ROS_AUTOMATIC_DISCOVERY_RANGE, ROS_STATIC_PEERS.
7. Take the rest of the deployment files: DDS XML profiles, Zenoh configuration, Dockerfiles, compose files, systemd units, start scripts and mavlink-router configuration.
8. Take documents (datasheets, manuals, notes) as an optional, separate upload.
9. Ask for the three join fields: the command entry point, the security keys (in version 1 the answer may be "none"), and the other command sources, including the drone's RC transmitter.
10. Give every input a record: id, kind, path, content_hash and commit.
11. Sort each file into a kind: source, launch, parameter, URDF or xacro, deployment config, document, or binary.
12. Record any file that cannot be parsed as an unreadable_source gap, and each required input marked "not provided" as a visible gap.

**Rules**

- The copy is read-only, and the robot's code is never changed.
- Required: the code with its parameter and deployment files, and the URDF. For a drone: the parameter file and the firmware version in place of the URDF.
- A missing required input does not refuse the robot. It is a gap that blocks the skills that need it.
- A person never types a measurement. One closed list names everything a person may type, such as security keys, network addresses, safety margins, the robot id and the name of the person at the stop.
- There is no live link to the robot while the Composer reads code.
- While a join field is missing, Hive reads the robot but does not command it.
- A typed security key is never shown again. The app shows only that it is present, and a short hint.

**When something fails**

| If | Then |
| --- | --- |
| A drone comes without its parameter file or firmware version | Gaps block every flight skill. |
| The deployed robot differs from the files handed over | The Composer cannot see it. Calibration compares the live robot with the description. |
| A file is a binary or cannot be parsed | It becomes an unreadable_source gap, flagged at review. |

**It is done when:** Every input has an id, a kind, a path and a hash, and is marked provided or missing.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [CycloneDX](https://github.com/CycloneDX/specification) | The list format for the packages in the input, used later to spot a changed package | 1.7.2 (2026-09-17) | Apache-2.0 | CPU only | Nothing. We write the package list in this format. |

### More than one setup in the code?

One repository often holds several robot variants or sets of launch arguments. Each one gives different topic names, parameters and body files. The Composer must describe the setup the real robot runs, so it checks whether there is a choice to make.

**Where it runs:** Hive desktop (the main Linux machine), CPU, in the Composer service.

**How it works**

1. List the launch files, the xacro arguments and the start scripts in the frozen copy.
2. Expand every launch file with each choice of its arguments. Different results for nodes, topics, robot name or body model mean several setups.
3. One setup: go on with it.
4. Several setups: ask a person to pick.

**Rules**

- Hive never picks a setup on its own.

**When something fails**

| If | Then |
| --- | --- |
| The robot runs a setup that is not in the copy | The live check at onboarding finds the difference. |

**It is done when:** Exactly one setup is chosen for this robot.

### A person picks the setup

When the code holds several setups, only a person knows which one is on the real robot. They pick it once, when the robot is added. The choice fixes the arguments used to expand the URDF and the launch files.

**Where it runs:** Hive app, Composer tab.

**How it works**

1. The app shows the setups found in the code.
2. The person picks the one this robot runs.
3. The Composer records the choice and its arguments with the inputs.

**Rules**

- The choice is made when the robot is added, not later.

**When something fails**

| If | Then |
| --- | --- |
| The wrong setup is picked | The live graph does not match the expected graph, and the check at onboarding reports it. |

**It is done when:** One setup is recorded with its launch and xacro arguments.

### Expand launch files and URDF in a sandbox

xacro (the macro language for URDF files) and Python launch files must be run to be read, and running them means running untrusted code. So they run in a locked container with no network. Only text files come out. No robot node is ever started.

**Where it runs:** Hive desktop (the main Linux machine), CPU, in a rootless container with no network.

**How it works**

1. Once per ROS 2 version, build one pinned image with network access, from the official Jazzy image, with the dependencies inside.
2. Start a rootless Podman container from that image with no network, a read-only root and a read-only code mount.
3. Give it one writable output folder, limits on memory, CPU, processes and time, a seccomp profile (a list of allowed system calls) and no capabilities.
4. Run it under gVisor, which puts a second kernel between the code and the desktop.
5. Expand xacro to plain URDF with the robot's own arguments.
6. Load each Python launch file and dump its launch description, once per argument set, without starting a node.
7. Save each result as a derived_input: its content hash and its recipe (arguments, ROS version, xacro version).

**Rules**

- No network inside the sandbox.
- A missing dependency is recorded as a gap. It is never downloaded.
- Version 1 only expands xacro and dumps launch files. It does not build or simulate robot code.
- Only text files leave the sandbox, through one folder.
- Start gVisor with --device-cgroup=best-effort, because a normal user may not install its device filter. It then only warns, and the memory and CPU limits stay. Never use --ignore-cgroups.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Time for one xacro or launch dump | seconds | worked out |
| Linux kernel gVisor needs | 5.9 or later | checked |
| Memory for one job | 4 GB | guess |
| Processor cores for one job | 2 cores | guess |
| Processes in one job | 256 processes | guess |
| Longest run of one job | 120 s | guess |

**When something fails**

| If | Then |
| --- | --- |
| A dependency is missing | The run fails and becomes a gap. |
| gVisor breaks a job | The job fails visibly and becomes a gap. Hive sets up no second sandbox. |
| A job runs past its time or memory limit | The container is stopped and the file becomes a gap. |

**It is done when:** Every xacro and launch file of the chosen setup has an expanded text file with a hash and a recipe, or a gap.

**Still open**

- gVisor under rootless Podman has not been tried on the Hive desktop.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [Podman](https://github.com/containers/podman) | Runs the locked container without root rights | 4.9.3 from Ubuntu 24.04 apt; the latest release is v6.2.1 (2026-11-24) | Apache-2.0 | Linux | Nothing in its code. We write the image file and the run settings. |
| [gVisor (runsc)](https://github.com/google/gvisor) | The container runtime: a stronger wall than a plain container | release-20261223.0 (2026-12-23) | Apache-2.0 | Linux 5.9 or later | Nothing in its code. We set it as the Podman runtime. |
| [ROS 2 Jazzy container image](https://github.com/osrf/docker_images) | The pinned base image for the sandbox | jazzy; pin it by digest | Apache-2.0 for the image files; each package inside has its own | Podman or Docker | We add xacro, ros2launch and the robot's dependencies in our own image file. |
| [xacro](https://github.com/ros/xacro) | Expands xacro files to plain URDF | 2.2.0 | BSD-3-Clause | ROS 2 Jazzy, CPU | Nothing. We pass the robot's own arguments. |
| [ros2launch](https://github.com/ros2/launch_ros) | Prints a launch file's description (--print-description) and its arguments (--show-args) | 0.26.13 | Apache-2.0 | ROS 2 Jazzy, CPU | We write a short dump script. The stock print command does not apply launch arguments, and we need one dump per argument set. |
| [launch](https://github.com/ros2/launch) | Loads the launch file and walks its description (LaunchIntrospector) | 3.4.13 | Apache-2.0 | ROS 2 Jazzy, CPU | Nothing in its code. Our dump script calls it. |

### Remove secrets before any model reads

Robot code often holds Wi-Fi passwords, keys and access tokens. The code itself may go to closed AI models, but secrets may not. Two filters remove them first: a secret scanner, and a filter on field names. The review bundle (everything the Composer found, shown to a person for approval) must not carry secrets either.

**Where it runs:** Hive desktop (the main Linux machine), CPU, in the Composer service.

**How it works**

1. Scan every text file with Betterleaks, and the expanded files from the sandbox too.
2. Hide the values of the field names in the list hidden_field_name (contracts/package), such as psk or api_key. The word \<hidden\> takes the place of the value, on the same line.
3. Record where something was hidden, without the value, so the reviewer can see it.
4. Pass only the cleaned copy to the reading models. Run both filters on the text of each PDF page too. If they find a secret, that PDF is not sent; a person uploads a clean one.

**Rules**

- No model reads a file before this step.
- Secrets never go into the review bundle.

**When something fails**

| If | Then |
| --- | --- |
| A secret is found | Its value is hidden, and review shows that something was hidden there. |
| Hiding text would shift line numbers | Quotes would no longer match, so the cleaned copy must keep the same lines. |

**It is done when:** Every file a model can open has been scanned and cleaned.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [Betterleaks](https://github.com/betterleaks/betterleaks) | Secret filter: finds keys, passwords and tokens in files | 2.0.3 | MIT | CPU only | Nothing in its code. We may add rules for robot files, such as Wi-Fi settings. |

## Read it

### Parse ROS 2 code into facts

Plain programs read the robot's files and write down facts: its nodes, topics, parameters, joints and limits. The same input always gives the same facts, and each fact has a file and line. What the parsers cannot settle, such as a topic name built at run time, is listed as unresolved. It is never guessed.

**Where it runs:** Hive desktop (the main Linux machine), CPU, in the Composer service.

**How it works**

1. Read package.xml for the package's identity and dependencies.
2. Read the parameter YAML files. Each entry gives key, value, file and line.
3. Read links, joints and limits from the URDF. A name with a placeholder, such as `${prefix}`, goes on the unresolved list.
4. Read launch files as text, XML, YAML and Python alike: nodes, remaps, namespaces, arguments and conditions. Nothing is run here.
5. In C++ and Python source, find create_publisher and create_subscription, services and clients, action servers and clients, and declare_parameter.
6. Record for each interface its name, message type and direction.
7. Write each fact with value, unit, file, line span and input hash. List everything unresolved.

**Rules**

- A name built at run time, a conditional launch item or a binary is marked unresolved, never guessed.
- Every fact carries its file, lines and input hash.

**When something fails**

| If | Then |
| --- | --- |
| The parser misses a publisher or a topic | Nothing shows it here. The live check at onboarding compares the running robot with the expected graph. |
| A driver is closed or binary | Only its documented interface can be read. The rest becomes a gap. |

**It is done when:** Every plain file of the robot's packages has been read, and each item is either a sourced fact or on the unresolved list.

**Still open**

- How many facts the parsers find (recall) is not measured. The held-out test repositories will show it.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [tree-sitter](https://github.com/tree-sitter/tree-sitter) | Turns C++ and Python source into a syntax tree with exact lines and columns | Core v0.27.3 (2026-12-14); Python package 0.27.0 | MIT | CPU only; the Python package needs Python 3.11 or later | Nothing in its code. We write the queries for ROS 2, MAVSDK and pymavlink calls. |
| [tree-sitter-cpp](https://github.com/tree-sitter/tree-sitter-cpp) | The C++ grammar for tree-sitter | 0.23.4 | MIT | CPU only | Nothing. |
| [tree-sitter-python](https://github.com/tree-sitter/tree-sitter-python) | The Python grammar for tree-sitter | 0.25.0 | MIT | CPU only | Nothing. |
| [lxml](https://github.com/lxml/lxml) | Reads package.xml, launch XML and the URDF with line numbers | 6.2.1 | BSD-3-Clause | CPU only | Nothing. We switch off entities and network access. |
| [PyYAML](https://github.com/yaml/pyyaml) | Reads the parameter files with line numbers | 6.0.5 | MIT | CPU only | Nothing. |

### Add the expanded files to the facts

The sandbox gives the launch files and the URDF as the robot really runs them, with every argument filled in. This step adds them to the facts from the plain code. After it, every name matches the running robot.

**Where it runs:** Hive desktop (the main Linux machine), CPU, in the Composer service.

**How it works**

1. Sort every package as the robot's own, released, vendored or unknown, by name and version. A package that differs from its release is read like the robot's own code.
2. Read links, joints and limits from the expanded URDF. Read the ros2_control and Gazebo tags as raw XML; Gazebo tags are only unconfirmed hints. For an arm, read the SRDF when there is one.
3. Read the Python launch files from the sandbox dump, and one small parser per format for the deployment files.
4. Apply remaps and namespaces from the chosen setup, so names match the running robot.
5. Add QoS (delivery settings), frames and tf broadcasts to each interface.
6. Find the encoders, the robot's own speed limits, its command timeout and any other command source, such as a joystick node.

**Rules**

- A fact from expanded xacro cites the expanded file, because xacro keeps no link back to its source lines.
- Version 1 finds cameras by their ROS 2 driver and picture topics. A video pipeline without ROS 2 (GStreamer, RTSP, WebRTC) is listed as unresolved.

**When something fails**

| If | Then |
| --- | --- |
| One value stands in several files | All are kept. For limits the lower value wins; otherwise it is a conflict gap. |
| The robot's own command timeout is switched off | It becomes an unsafe_setting gap. Hive refuses motion control until the robot's owner turns the timeout on. |

**It is done when:** Every file of the chosen setup has been read, and each item is either a sourced fact or on the unresolved list.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [ast-grep](https://github.com/ast-grep/ast-grep) | Structural search patterns over the syntax tree; may be used in place of hand-written tree-sitter queries | 0.51.4 (2026-12-12) | MIT | CPU only | Nothing in its code. We write the pattern rules for ROS 2 calls. |
| [urdf_parser_py (package urdfdom_py)](https://github.com/ros/urdf_parser_py) | Reads links, joints and limits from the plain URDF | 1.2.1 | BSD-3-Clause | ROS 2 Jazzy, CPU | Nothing in its code. We read the ros2_control and Gazebo tags ourselves as raw XML. |
| [srdfdom](https://github.com/moveit/srdfdom) | Reads arm groups and end effectors from the SRDF, when an arm comes with one | 2.0.7 | BSD-3-Clause | ROS 2 Jazzy, CPU | Nothing in its code. We turn what it reads into facts. |
| [rosdistro](https://github.com/ros/rosdistro) | The public list of released ROS packages, used to recognise a released package by name and version | jazzy/2026-12-22 | BSD-3-Clause | CPU only | Nothing. We read its Jazzy list. |
| [rosdep](https://github.com/ros-infrastructure/rosdep) | Maps dependency names to known packages | 0.27.0 | BSD-3-Clause | CPU only | Nothing. |

### Parse the drone's firmware and parameters

A MAVLink vehicle, such as a PX4 drone, has no URDF. Its limits, failsafes and shape live in the flight controller's parameters. The Composer reads the parameter file and looks each name up in the metadata of that exact firmware version to get its meaning, unit and range. PX4 comes first; ArduPilot is added later.

**Where it runs:** Hive desktop (the main Linux machine), CPU, in the Composer service. No link to the drone.

**How it works**

1. Load the parameter metadata that belongs to the drone's firmware version.
2. Read the parameter file. Lines with # are comments. Every other line has five fields split by tabs: vehicle id, component id, name, value and type number. Turn each into a typed fact with a unit and a range.
3. Read the airframe for the vehicle type and shape. In PX4, motor positions are in the CA_\* parameters.
4. Pick out the limits listed below, the failsafe settings, flight modes, sensors, link settings, and system and component ids.
5. Record the keep-alive rule and the link-loss settings the drone's skills depend on, such as NAV_DLL_ACT (what PX4 does when the ground station link is lost).
6. Read companion code with the ROS 2 parsers, plus patterns for MAVSDK and pymavlink calls.
7. Match the commands and messages the code uses against the MAVLink dialect files, which give each its meaning.
8. If the companion runs ROS 2, also read PX4's dds_topics.yaml: the list of topics PX4 shares with ROS 2.
9. Flag every other ground station found in mavlink-router endpoints, configuration or scripts that send ground-station heartbeats.

**Rules**

- The parameter file and the firmware version are required.
- PX4 first.
- Hive never writes a parameter on the drone, and never changes its system id.
- ArduPilot facts are typed in again. No text or code is copied from it.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Messages in MAVLink common.xml | 233 | checked |
| Commands in MAVLink common.xml | 171 | checked |
| PX4 offboard keep-alive | a setpoint stream of at least 2 Hz, or the drone goes to a failsafe | checked |
| ArduPilot Copter Guided mode | stops a velocity command after 3 s without a new one | checked |
| Speed and tilt limits to read | MPC_XY_VEL_MAX, MPC_XY_CRUISE, MPC_VEL_MANUAL, MPC_Z_VEL_MAX_UP, MPC_Z_VEL_MAX_DN, MPC_TILTMAX_AIR, MPC_ACC_HOR, MPC_TKO_SPEED, MPC_LAND_SPEED | checked |
| Distance limits to read | GF_MAX_HOR_DIST, GF_MAX_VER_DIST, GF_ACTION; a distance of 0 means no limit | checked |
| Layout of the parameter file | tab-separated: vehicle id, component id, name, value, type | checked |

**When something fails**

| If | Then |
| --- | --- |
| There is no parameter file | Almost nothing can be read. Gaps block every flight skill. |
| The metadata is for another firmware version | Names and units can be wrong, so the metadata is always chosen by firmware version. |
| Another ground station is found | It is flagged as a command_source gap at review. In the prototype, Hive is the only ground station. PX4 counts any ground station's heartbeat, so a second one could hide that Hive's link is lost. |

**It is done when:** Every parameter in the file is a typed fact with a unit, or is listed as unresolved.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [PX4 parameter metadata, airframes and dds_topics.yaml](https://github.com/PX4/PX4-Autopilot) | Gives each parameter its meaning, unit and range, and lists the topics shared with ROS 2 | v1.18.0 (2026-11-24); use the tag that matches the drone | BSD-3-Clause | CPU; the PX4 build tools | Nothing in PX4. We write the reader for the parameter file and key it by firmware version. |
| [MAVLink dialect files](https://github.com/mavlink/mavlink) | Give each command and message its meaning (common.xml) | No numbered releases; pin a commit (last one 2026-12-18) | The XML files and generated code are MIT; the generator is LGPL/GPL v3, so we do not ship it | CPU only | Nothing. We read the XML. The apt package ros-jazzy-mavlink does not help: it holds the generated headers, not the XML. |
| [tree-sitter](https://github.com/tree-sitter/tree-sitter) | Turns C++ and Python source into a syntax tree with exact lines and columns | Core v0.27.3 (2026-12-14); Python package 0.27.0 | MIT | CPU only; the Python package needs Python 3.11 or later | Nothing in its code. We write the queries for ROS 2, MAVSDK and pymavlink calls. |

### AI reads what the parsers could not

Some facts cannot be found by plain parsers, such as a topic name put together from several strings. For each package the robot's team wrote, one AI agent looks only at the unresolved items. It can list, read and search files, and nothing else. Its answers are proposals, and each one must quote the code it came from.

**Where it runs:** Hive desktop (the main Linux machine), CPU. The model runs on campus (ARC), not on the desktop GPU.

**How it works**

1. Start one agent for each of the robot's own packages, with that package's unresolved items and the index of facts already found.
2. Allow three tools only: list, read and search files. No shell, no network tools, no writing.
3. Give repository text to the model as data. It never goes in the system prompt.
4. Force the answer into a fixed schema: the fact, the file, the lines and the exact quote.
5. Flag text in the code that reads like an instruction to the agent, and show it to the reviewer.
6. Log every tool call, and cache every model answer under a pinned model id.
7. Run twice and compare the two runs. A person decides where they differ.

**Rules**

- The parsers always run first. The AI gets only what is left.
- A model answer is a proposal, never an action and never a fact on its own.
- The agent has no shell, no network tools and no write access.
- A plain script starts the agents. LangGraph adds nothing to one agent per package.
- No paid model reads the code. If one is ever added, its cost stops at 25 dollars per robot, and what is still unknown stays a gap.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Price of the model calls | 0 dollars; ARC is free for VT users | checked |
| Text the reader can hold at once | 1 million tokens | checked |
| The Composer's share of campus calls | 2 at once on each model; ARC allows 10, and the robots and the planner hold 8 | worked out |
| Longest answer in one call | 8,000 tokens, else ARC refuses the call (HTTP 413) | checked |
| Questions about code answered right (SWE-QA test): with an index, against a free agent search | 65.2% against 46.2%, at under half the cost | checked |

**When something fails**

| If | Then |
| --- | --- |
| The agent cannot settle an item | It stays unresolved and becomes a gap. |
| Text in the code tries to steer the agent | The agent has no tool that can do harm. The text is flagged for the reviewer. |
| Two runs give different answers | A person decides at review. |
| ARC is offline or refuses the calls | The run stops and tells the person. It goes on later from the saved answers. No other model takes over. |

**It is done when:** Every unresolved item has a proposal with a quote, or is marked as not found.

**Still open**

- How long one robot takes on the campus models is not measured.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| DeepSeek-V4.1-Flash | Reads the code and proposes facts with quotes | checkpoint 1214, on ARC since 2026-12-15 | MIT (open weights) | Runs on Virginia Tech's ARC servers. Far too big for the Hive desktop. | Nothing in the model. We write the prompt and the answer form, and pin the exact model name. |
| [Pydantic AI](https://github.com/pydantic/pydantic-ai) | Runs the bounded reading agents, with three tools: list, read and search files | v2.84.0 | MIT | Python on the Hive desktop | Nothing in its code. We write the three read-only tools, the answer form, the limit on turns, the prompts and the call log. |

### Quote real, and second model agrees?

An AI reader can misread code, or make something up. So a plain program first checks that the quoted text really stands on the cited lines. Then a second model, from another vendor, must agree with the fact. The quote check alone is not enough: a real quote can still be read wrongly.

**Where it runs:** Hive desktop (the main Linux machine), CPU. The second model runs on campus (ARC).

**How it works**

1. Check the proposal against the fixed schema.
2. Open the cited file (the frozen copy, or the expanded file from the sandbox) and check that the quote is on the cited lines. A line with \<hidden\> is compared with the cleaned copy; it proves that the field exists, never its value.
3. Ask the second model, from another vendor, about the same fact. It gets the question and the code, not the first answer.
4. Both checks pass: the fact goes into the description with its source.
5. A check fails: the item becomes a gap.
6. The two models disagree: a person decides at review and sees the evidence next to each claim.

**Rules**

- No quote on the cited lines, no fact.
- The two models come from different vendors.
- A fact both models agree on is still a proposal until a person approves the bundle.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Models that must agree | 2, from different vendors |  |
| Sources a fact needs | at least 1 of an allowed kind | worked out |
| Longest wait in the queue for GLM-5.3 | 9 minutes; then ARC answers HTTP 503 | checked |

**When something fails**

| If | Then |
| --- | --- |
| The quote is not on the cited lines | The fact is refused and the item becomes a gap. |
| The two models disagree | A person decides at review. |
| Both models misread the same line | Review and the skill's live test are the last checks. |
| GLM-5.3 does not start within 9 minutes | Ask again after about 30 seconds, as ARC advises. After three tries the run stops, tells the person and goes on later from the saved answers. |

**It is done when:** Every proposal is confirmed with a source, listed as a gap, or waiting for a person.

**Still open**

- How well the quote check and the second model work together has not been tested.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [jsonschema](https://github.com/python-jsonschema/jsonschema) | Schema gate: drops an answer that does not fit the fixed form. The design names the JSON Schema standard; this Python checker is one that fits. | 4.26.0 | MIT | CPU, Python 3.10 or later | Nothing in its code. We write the schema. |
| GLM-5.3 | The second reader: agrees with a proposed fact or not | on ARC with 128k context | Custom GLM-5.3 license, close to MIT (flag). Its extra review is only for firms with over \$10 billion in revenue that sell models. | Runs on Virginia Tech's ARC servers. Far too big for the Hive desktop. | Nothing in the model. Give it the question and the code, not the first answer. |
| [Pydantic AI](https://github.com/pydantic/pydantic-ai) | Sends each question to the second model and checks the form of the answer | v2.84.0 | MIT | Python on the Hive desktop | Nothing in its code. We write the prompt and the answer form. |

### Turn documents into things to check

Datasheets and manuals are optional. A datasheet describes a part, not this robot, so nothing in it becomes a fact. A model proposes hints, each with a page and an exact quote. A program checks the quote, and each hint that survives becomes one more thing for calibration to check.

**Where it runs:** Hive desktop (the main Linux machine), CPU. The model runs on campus (ARC).

**How it works**

1. A program takes the text out of every page of each PDF.
2. The reader model gets this text and proposes hints in a fixed form: document id, page and exact quote.
3. A program looks for the quote in the text of the cited page.
4. Drop every hint with no match.
5. Store the rest under hints, never under sources.
6. Show them at review and add them to calibration's work list, for example: "the datasheet says the payload is 2 kg: check".

**Rules**

- A document never sets a value and never grants a skill.
- A calibration test starts from a safe low value, never from a hint.
- Scanned PDFs are left out of version 1.
- Document text is data, never an instruction.

**When something fails**

| If | Then |
| --- | --- |
| The quote is not on the page | The hint is dropped. |
| The hint is wrong | Nothing breaks: calibration measures the real value. |
| The PDF is a scan with no text | It gives no hints in version 1. Its pages hold no text to quote, and reading them needs OCR (text recognition). |

**It is done when:** Every hint kept has a page and a quote that was found there.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [pdfplumber](https://github.com/jsvine/pdfplumber) | Takes the text out of every PDF page, and finds the quoted text on the cited page | 0.11.11 (2026-11-21) | MIT | CPU only | Nothing in its code. We write the check that compares a quote with the page text. |
| DeepSeek-V4.1-Flash | Proposes hints with the page and the exact quote | checkpoint 1214, on ARC since 2026-12-15 | MIT (open weights) | Runs on Virginia Tech's ARC servers. Far too big for the Hive desktop. | Nothing in the model. We write the prompt and the hint form. |

## Describe the robot

### The robot description (manifest)

The manifest is the one file that says what the robot is and can do. Every fact in it says where it came from. It points to the URDF by hash and element path, and does not copy it. The rest of the Composer adds its results to the same file, and calibration later adds what it measured, always as a new version.

**Where it runs:** Hive desktop (the main Linux machine), on disk, held by the Composer service (127.0.0.1:8789).

**How it works**

1. manifest: schema_version, robot_id, version, parent_version, created, inputs_hash, approval.
2. inputs, one per file: id, kind (code, urdf, param_file, deploy_config, user_doc or derived_input), path, content_hash, commit, and recipe for a derived file.
3. facts, one per value: id, value, unit, status (confirmed, unconfirmed, conflict or set_by_rule), sources, derived_from (rule and facts), hints. An id is the part, a dot and a word of the list fact_kind (contracts/package), for example arm.joint1.effort_limit.
4. sources, added to and never rewritten: kind, input, then ref (URDF element path) or file, lines and quote.
5. Source kinds: code_line, urdf_element, param_file, deploy_config, safety_margin (with who stated it and when), and observed_live and measured, which only calibration may write.
6. interfaces: id, facts, and match (level L4 to L0, where L4 is the surest; the brick, which is the known code pattern it fits; evidence).
7. streams: one card per data stream. plug: the join record. remote_control: the remote-control list.
8. skills: id, status (granted_pending_test or blocked), roles, params, blocked_by.
9. gaps: the typed gap list.
10. When sources give different limits, keep the lower value, set the status to set_by_rule with the rule min_of_sources, and flag it at review.
11. Check the whole file against the schema before each save.

**Rules**

- No source of an allowed kind, no fact.
- An unknown value becomes a gap, never a default.
- A document is stored under hints, never under sources.
- A stated safety margin can only tighten a limit.
- No other robot's manifest is ever an input. A look-alike robot inherits nothing.
- Sources are only added. Calibration writes a new version.
- One version is approved at a time, and any change to an input voids the approval. Calibration that only tightens limits keeps it.
- The package version and its hash also stand for the limits. Each limit has its own calibrated flag. The margins have their own version, in the Executive's file.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Rule when limits disagree | the lower value wins |  |

**When something fails**

| If | Then |
| --- | --- |
| Two sources disagree on something that is not a limit | A conflict gap blocks the skills that need it, until a person settles it. |
| An input changes after approval | Every fact from it goes stale, its skills are paused, and the robot is added again. |
| The file does not pass the schema | It is not saved as a version. |

**It is done when:** The file passes its schema, and every fact has at least one allowed source or is listed as a gap.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [jsonschema](https://github.com/python-jsonschema/jsonschema) | Refuses a manifest with a missing field or a fact without an allowed source. The design names the JSON Schema standard; this Python checker is one that fits. | 4.26.0; schema draft 2020-12 | MIT | CPU, Python 3.10 or later | Nothing in its code. We write the manifest schema. |
| [PyYAML](https://github.com/yaml/pyyaml) | Reads and writes YAML. The design names the format, not the library; this one fits. | 6.0.5 | MIT | CPU only | Nothing. |

### Match robot code to known bricks

This step takes each fact from the robot description and looks for a brick that does the same job. It tries the strict ways first: exact package, then code structure. Only what is left goes to a meaning search and two AI models. Every match keeps the file and line that support it.

**Where it runs:** The Composer service on the Hive desktop. The embedding search runs on the CPU. The two models run on campus (ARC).

**How it works**

1. Try exact: compare the package name and version with rosdistro, and find the robot's launch or parameter lines that use it as released.
2. Try structure: compare the code with each brick's recognizer. Check message type, role, launch lines, controller lines and remaps.
3. Check the match against the URDF and the package dependencies.
4. For what is left, turn the code and the bricks into embeddings and take the closest bricks as candidates.
5. Ask two different models separately, each with its own prompt. Each must name the brick and quote file and line.
6. Check every quote with a program: the file and line must exist and say what was quoted.
7. Ask for the strongest reason the match is wrong. If that reason holds, the match fails.
8. Write down the match, its evidence and what was tried.

**Rules**

- A message type alone never decides. A Twist can be a command, a joystick input or a smoothed output.
- Both models must agree, and they must be different models.
- Units, frames, signs, timeouts and QoS stay unconfirmed until live tests, unless the code states them.
- Looking like a known robot proves nothing.
- A package that differs from its released version is read like the robot's own code.
- Picked to fill a gap: Qwen3-Embedding-0.6B turns code and bricks into vectors, on the desktop's CPU and pinned to one revision. ARC serves a bigger one of the same family, but ARC changes its models, and then every stored vector must be made again.
- Picked to fill a gap: our own held-out repositories are the test, because no public benchmark matches robot code to known interfaces.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Models reading ROS 2 structure, average score | 98.22% over 1,230 questions; the paper's own count of 300 wrong answers fits 97.3% better |  |
| Wrong answers that were about message paths | 297 of 300 |  |
| Models that must agree | 2 |  |

**When something fails**

| If | Then |
| --- | --- |
| The two models disagree | The match drops to the lowest levels and becomes a gap. |
| A quoted line does not exist | That answer is thrown away and the match fails. |
| Nothing matches | The part goes into the gap report. Nothing is guessed. |

**It is done when:** Every part of the robot description has either a candidate match with file and line, or a "no match" note.

**Still open**

- The code-structure check is the weakest link. No ready tool does it for ROS 2, so it must be built and measured first.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [rosdistro](https://github.com/ros/rosdistro) | Confirms that a package name and version is a real release | jazzy/2026-12-22 | BSD-3-Clause | CPU only, on the Hive desktop | None. Pin the tag. |
| [NetworkX](https://github.com/networkx/networkx) | Holds the graph of nodes, topics and remaps, to check that a path really exists (picked to fill a gap) | 3.7 | BSD-3-Clause | CPU only, on the Hive desktop | None. Hive builds the graph from the parsed facts. |
| [Sentence Transformers](https://github.com/huggingface/sentence-transformers) | Runs the embedding model on the CPU for the meaning search (picked to fill a gap) | 6.3.0 | Apache-2.0 | CPU only, on the Hive desktop | Load Qwen3-Embedding-0.6B at one pinned revision, embed the bricks once and store the result. |
| [Valentine](https://github.com/delftdata/valentine) | A pattern for scoring matches against the test set | 1.1.1 | Apache-2.0 | CPU only, on the Hive desktop | Copy the scoring idea. It compares tables, so Hive writes its own scorer for robot facts. |
| [Qwen3-Embedding-0.6B](https://github.com/QwenLM/Qwen3-Embedding) | Turns code and bricks into vectors for the meaning search (picked to fill a gap) | card of 2026-04-20; pin the revision | Apache-2.0 | CPU only, on the Hive desktop; 0.6 billion parameters | Nothing in the model. We write the short instruction that goes before each search. |

### How sure is the match?

Each match gets one level, based only on how it was proven. L4 is exact: a released package, used as released. L3 is structural: the code fits a brick's recognizer. L2 is by meaning: two models agree and every check passed. L1 is one model only, or a failed check. L0 is no match. The level decides what happens next.

**Where it runs:** The Composer service on the Hive desktop. Plain code; no model decides the level.

**How it works**

1. L4, exact: the package name and version are in rosdistro, and the robot's own launch or parameter lines show it is used as released. It binds: this part of the robot now fills the role, and a module that needs the role may use it.
2. L3, structural: the code matches a brick's recognizer in type, role and context, and the URDF and dependency checks pass. It binds.
3. L2, by meaning: two different models agree, their quotes pass the file-and-line check, and the counter-example question did not break the match. It binds only after a person confirms it.
4. L1, weak: only one model says so, or any check failed. It is a gap.
5. L0, none: nothing matched. It is a gap.
6. Compare the level with the lowest level the skill asks for. The default is L3.
7. When a person confirms an L2 match, its role is bound and the set-up step runs again for the skills that need it.

**Rules**

- A model never sets the level.
- L1 and L0 never bind.
- A confirmed L2 match still has to pass its live test at onboarding.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Default lowest level for a role | L3 |  |
| Levels | 5, from L4 to L0 |  |

**When something fails**

| If | Then |
| --- | --- |
| The person rejects an L2 match | It becomes a gap, and the skills that need it stay blocked. |
| A wrong L3 match gets through | The live test at onboarding should catch it. The skill is then taken away. |

**It is done when:** Every match has one level and a written reason for it.

### Brick library: what known code means

A brick says how to recognise one piece of robot code and what job it does, such as "this is a velocity command for a wheeled base". The library is plain YAML files in three layers: raw interface facts, roles, and bricks. A brick holds what to look for and where to read each value. It never holds the values of the robots it came from, so a robot cannot inherit an ability its own code does not show.

**Where it runs:** YAML files in the Hive code repository, on the Hive desktop. CI builds the raw layer. No GPU.

**How it works**

1. Generate the raw layer in CI: message, service and action files, MAVLink XML, PX4 parameter metadata, dds_topics.yaml and controller parameter files. Each entry keeps an id, source link, tag and license.
2. Write the roles by hand. A role has an id, a direction, a unit and frame by the ROS conventions (meters, radians, x forward), a rate range, a stop behavior and the other inputs it needs.
3. Run the Composer's own reader over about 40 of the pinned repositories.
4. A model groups code that does the same job into draft bricks, by body type and function: arm, four-wheel rover, drone, camera, LiDAR.
5. A project member names each brick, ties it to a role, and project members approve it.
6. Store in each brick: id, body type, function, role, recognizer, where each value is read, the module it feeds, any tested conversion, its safe test, repositories and commits with licenses, version range, and who approved it.
7. CI checks that each brick fires on its source repositories and stays silent on look-alikes.
8. Build the test set before the matcher. It has about 10 repositories kept out of the library, 3 or 4 made-up robots with planted faults, and the team's own robots as the exact test. Score right and missed facts for each kind of fact.
9. Publish the library as open source later, under Apache-2.0.

**Rules**

- A brick never holds a value from the robot it was mined from.
- No code is copied from the source repositories. Facts from GPL or unlicensed code are retyped.
- A repository used to build bricks can never test the Composer.
- A database entry is only a candidate until the robot's own launch, parameter or remap lines show it.
- Any invented ability in the test set is a hard fail.
- The list is fixed: 41 open robots to learn from and 10 that nobody opens until the matcher is tested. The project lead approved it on 25 December.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Source repositories | about 50 |  |
| Held-out test repositories | about 10 |  |
| Roles in version 1 | 80 to 120 | guess |
| Wrong grants allowed on look-alikes | 0 |  |
| Raw layer size | about 800 ROS files and 400 MAVLink entries | guess |

**When something fails**

| If | Then |
| --- | --- |
| A brick fires on a look-alike robot | CI fails and the brick is not released until its recognizer is tightened. |
| A package differs from its released version | It is read like the robot's own code, not trusted by name. |
| A new ROS 2 or firmware release comes out | The raw layer is generated again and the affected bricks are mined and checked again. |

**It is done when:** Every brick has a role, a recognizer, a source commit, a license and an approver, and the held-out robots give zero wrong grants.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [PyYAML](https://github.com/yaml/pyyaml) | Reads and writes the YAML files | 6.0.5 | MIT | CPU only, on the Hive desktop | None. Use it as it is, with safe loading only. |
| [jsonschema](https://github.com/python-jsonschema/jsonschema) | Checks each file against its schema and refuses a bad one | 4.26.0 | MIT | CPU only, on the Hive desktop | None. Hive writes the schema files. |
| [rosidl_parser](https://github.com/ros2/rosidl) | Reads ROS 2 message, service and action definitions | 4.6.11 | Apache-2.0 | CPU only, on the Hive desktop | None. Hive writes the script that turns its output into database entries. |
| [MAVLink dialect files](https://github.com/mavlink/mavlink) | XML files that define every MAVLink message and command | No numbered releases; pin a commit (last one 2026-12-18) | The XML files are MIT; the generator is LGPL-3.0 and is not used | CPU only, on the Hive desktop | None. Read the XML. The apt package ros-jazzy-mavlink holds generated headers, not the XML. |
| [PX4 parameter metadata and dds_topics.yaml](https://github.com/PX4/PX4-Autopilot) | Names of PX4 parameters and the topics PX4 shares with ROS 2 | 1.18.0 | BSD-3-Clause | CPU only, on the Hive desktop | None. Read the files; nothing is built. |
| [rosdistro](https://github.com/ros/rosdistro) | The official list of released ROS 2 packages and versions | jazzy/2026-12-22 | BSD-3-Clause | CPU only, on the Hive desktop | None. Pin the tag and read the jazzy file. |
| [common_interfaces (sensor, geometry, nav messages)](https://github.com/ros2/common_interfaces) | Standard message files for the raw layer | 5.3.8 | Apache-2.0 | CPU only, on the Hive desktop | None. Read the definitions and pin the version. |
| [px4_msgs](https://github.com/PX4/px4_msgs) | PX4 message files for the raw layer | 1.18.0 | BSD-3-Clause | CPU only, on the Hive desktop | None. Read the definitions and pin the version. |
| [control_msgs](https://github.com/ros-controls/control_msgs) | Gripper and arm action files for the raw layer | 5.11.0 | BSD-3-Clause | CPU only, on the Hive desktop | None. Read the definitions and pin the version. |
| [ros2_controllers](https://github.com/ros-controls/ros2_controllers) | Parameter files that say what each controller accepts | 4.43.1 | Apache-2.0 | CPU only, on the Hive desktop | None. Read the parameter files; nothing runs here. |
| [nav2_msgs](https://github.com/ros-navigation/navigation2) | Navigation action files, with their error codes | 1.3.14 | Apache-2.0 | CPU only, on the Hive desktop | None. Read the definitions and pin the version. |
| [MAVROS](https://github.com/mavlink/mavros) | Shows which ROS topics and services stand for which MAVLink command | 2.18.0 | Choose BSD from its three licenses (GPL, LGPL, BSD) | CPU only, on the Hive desktop | None. It is only read. Hive does not run it. |
| [VDA 5050](https://github.com/VDA5050/VDA5050) | Gives plain words for the roles and actions | 3.0.1 | MIT | CPU only, on the Hive desktop | Take the action words. Hive does not run the protocol. |
| [clearpath_robot](https://github.com/clearpathrobotics/clearpath_robot) | Source robot: wheeled base | No version noted; pin a commit | BSD-3-Clause | CPU only, on the Hive desktop | None. It is read, never run on a Hive robot. |
| [husarion_ugv_ros](https://github.com/husarion/husarion_ugv_ros) | Source robot: four-wheel base with a software stop | 2.3.2 | Apache-2.0 | CPU only, on the Hive desktop | None. It is read, never run on a Hive robot. |
| [Universal_Robots_ROS2_Driver](https://github.com/UniversalRobots/Universal_Robots_ROS2_Driver) | Source robot: arm | 3.11.0 for Jazzy (newest release is 7.3.0) | BSD-3-Clause | CPU only, on the Hive desktop | None. It is read, never run on a Hive robot. |
| [rosbot_ros](https://github.com/husarion/rosbot_ros) | Source robot: small wheeled base | 0.12.0 | Apache-2.0 | CPU only, on the Hive desktop | None. It is read, never run on a Hive robot. |
| [franka_ros2](https://github.com/frankaemika/franka_ros2) | Source robot: arm | 3.6.2 | Apache-2.0 | CPU only, on the Hive desktop | None. It is read, never run on a Hive robot. |
| [bunker_ros2](https://github.com/agilexrobotics/bunker_ros2) | Source robot: tracked base | No releases; pin a commit | Apache-2.0 | CPU only, on the Hive desktop | None. It is read, never run on a Hive robot. |

## Set up the robot

### Set up modules and grant skills

This step joins the matched parts of the robot with the tested modules. For each skill it fills in the settings, the limits, the conditions and the test. A skill is granted only when all four checks pass, and it is then "granted, pending test". Every live test runs at onboarding, so no untested skill enters a mission.

**Where it runs:** The Composer service on the Hive desktop. Plain code on the CPU.

**How it works**

1. Read the skill manifest: roles with their lowest level, settings with formula and unit, conditions, hazard class (none, moving or contact), and the safe test.
2. Check 1: every role is bound at the level the skill asks for, L3 by default.
3. Check 2: every fact is confirmed. An unconfirmed fact is allowed only if it is on the test list and the skill's own test checks it.
4. Check 3: every setting works out to a value with a unit. When two limits disagree, take the lower one.
5. Check 4: the offline tests pass: schema, frames and units, plus an optional simulation of the URDF.
6. If a limit is missing but can be measured, use the creep speed until it is measured. Look for speed feedback in the code as well; if there is none, write a gap.
7. Write the before, during and after conditions in the shared condition language, hive.check/v1.
8. Mark the skill "granted, pending test", or blocked with the gap that stops it.
9. Write the output files. That includes one settings file per module in the robot's package. For the first demo the team may write these by hand, and the Composer records where they came from.

**Rules**

- The lower of two limits always wins.
- Creep speed is never above the code's own limit.
- If the robot's own command timeout is off, Hive refuses all motion for it until the owner turns it on. An arm that holds its pose by itself is not refused for this.
- A skill that is still pending its test is never planned in a mission.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Default lowest match level | L3 |  |
| Speed in the first motion tests | 10 to 20% of the limit, or creep speed | guess |
| Lowest offboard setpoint rate PX4 accepts | at least 2 Hz | checked |
| Ground robot command timeout asked for | 0.5 s |  |
| Rate Hive sends drone setpoints | 20 Hz |  |
| Creep speed, rover and mule | 0.1 m/s and 0.3 rad/s | guess |
| Creep speed, arm | 10 % of arm speed; one joint, at most 5 degrees per press | guess |
| Creep speed, drone | 0.25 m/s across, 0.2 m/s up or down | guess |

**When something fails**

| If | Then |
| --- | --- |
| One of the four checks fails | The skill is blocked and the gap report says which check and why. |
| Two limits disagree | The lower value is used and the conflict is listed. |
| A skill fails its live test | It is taken away. Taking a skill away needs no new approval. |

**It is done when:** Every skill in the library is marked granted-pending-test or blocked, and each has its reason and sources.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [PyYAML](https://github.com/yaml/pyyaml) | Reads and writes the YAML files | 6.0.5 | MIT | CPU only, on the Hive desktop | None. Use it as it is, with safe loading only. |
| [jsonschema](https://github.com/python-jsonschema/jsonschema) | Checks each file against its schema and refuses a bad one | 4.26.0 | MIT | CPU only, on the Hive desktop | None. Hive writes the schema files. |
| [twist_mux](https://github.com/ros-teleop/twist_mux) | Picks one velocity command from several by priority, and drops an input that goes quiet | 4.5.0 | Apache-2.0 | CPU only, on the Hive desktop | Set the inputs cmd_vel_manual, cmd_vel_agent and cmd_vel_nav for each ground robot, manual first, with a 0.5 s timeout each. |
| [nav2_velocity_smoother](https://github.com/ros-navigation/navigation2) | Smooths velocity commands and caps speed and acceleration | 1.3.14 | Apache-2.0 | CPU only, on the Hive desktop | Set speed and acceleration from the limits table, and a 0.5 s timeout. It sits after twist_mux. |
| [nav2_collision_monitor](https://github.com/ros-navigation/navigation2) | Slows or stops the base when a scan point enters a zone around it | 1.3.14 | Apache-2.0 | The robot's own computer and a LiDAR scan | None from Hive. The robot's builder sets it up in the robot's own stack, as the last step before the wheels. |
| [MuJoCo](https://github.com/google-deepmind/mujoco) | Optional offline check that the URDF loads and the arm does not hit itself | 4.2.0 | Apache-2.0 | CPU only, on the Hive desktop | Load the robot's URDF. Its results are never proof for the real robot. |
| [py_trees_ros](https://github.com/splintered-reality/py_trees_ros) | Runs skills made of several steps, such as pick then load | 2.6.0 | BSD-3-Clause | CPU only, on the Hive desktop | Write one small tree for each skill made of several steps. |

### Library of tested modules

The library lists software Hive already trusts, and what each piece needs before it can be used. Each module names the roles and stream facts it requires. The Composer turns a module on only when the robot has all of them. A module is tested on a reference body, not on this robot, so it still needs its live test. Where a module depends on a part whose label is not read yet, the library takes the expected model.

**Where it runs:** Manifest files on the Hive desktop. The modules run on the desktop or in the robot's own stack. Hive installs nothing on a robot.

**How it works**

1. Drone: "take off and hold low" needs an arm and mode command, a position or height estimate, battery state, and a fence or height limit.
2. Drone: "fly to a point" needs a position setpoint, a position estimate and a speed limit. "Stream color video" needs a video stream in the code and a mount frame. "Land" needs a land command and a position estimate.
3. Rover base and mule: "drive by velocity" needs a velocity command, odometry, a top speed and a footprint.
4. Rover base and mule: "navigate to a pose" needs a scan, odometry, a map or live mapping, a chain of frames, a footprint and speed limits. "Stop" needs a zero-velocity command.
5. Rover arm: "move to joint pose" needs a trajectory action, joint states and joint limits.
6. Rover arm: "pick" needs the arm skill, a gripper command, the wrist camera, the camera's pose and a planning scene. "Load onto the mule" needs pick, navigate and the mule's deck position from the shared map.
7. Mule: "carry" needs navigate and a record of its load surface. It gets no lifting skill.
8. Station, if it is ever built: joint pose, pick and place, and "observe the workspace". They need the arm roles, the overhead camera, its transform to the base, workspace bounds and a place zone.
9. Passive parts get records too: footprint, load surface, place zone, reach, sensor footprint and gripper. Shapes are computed from the URDF plus a stated margin.
10. Project members approve each module before it enters the library.
11. Three more skills for version 1: search an area, give a view to another robot, and move aside.

**Rules**

- A module turns on only when every role it needs is bound.
- LGPL code stays a separate, unmodified library.
- There is no payload limit. If the arm cannot lift something, it says so.
- A person must confirm which surface is the deck.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Arm trajectory segment | about 0.5 s | worked out |
| Desktop command inputs drop out after | 0.5 s of silence | worked out |

**When something fails**

| If | Then |
| --- | --- |
| A role is missing | The module stays off and the gap report names the role. |
| The gripper gives no gap, effort or stall signal | "Held" is proven with the evidence the chosen gripper does support. |

**It is done when:** Each module has a manifest with roles, limits and a safe test, and a project member has approved it.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [Nav2](https://github.com/ros-navigation/navigation2) | Plans a path and drives a ground robot to a pose | 1.3.14 | Apache-2.0 mostly; nav2_amcl is LGPL-2.1 or later | CPU only, on the Hive desktop | Set footprint, speed limits, frames and scan topic for each robot. Ask for a path first (ComputePathToPose), check it, then drive it (FollowPath). Do not use NavigateToPose. |
| [ros2_controllers](https://github.com/ros-controls/ros2_controllers) | Wheel, arm and gripper controllers with known inputs, limits and timeouts | 4.43.1 | Apache-2.0 | The robot's own computer | None from Hive. It runs in the robot's own stack; Hive reads its parameters. |
| [MoveIt 2 (with MoveIt Servo)](https://github.com/moveit/moveit2) | Plans arm motion without collisions, and jogs the arm | 2.12.4 | BSD-3-Clause | CPU only, on the Hive desktop | Generate its config from the robot's URDF and SRDF. |
| [MoveIt Task Constructor](https://github.com/moveit/moveit_task_constructor) | Builds a pick or a load from ordered arm stages | 0.1.8 | BSD-3-Clause | CPU only, on the Hive desktop | Write the pick and load stages for the rover arm and its gripper. |
| [MAVSDK](https://github.com/mavlink/MAVSDK) | Takes off, streams position setpoints and lands the drone | 4.7.0 | BSD-3-Clause | CPU only, on the Hive desktop | None to the library. The gateway sets the address, system id 245 and component id 190. |
| [twist_mux](https://github.com/ros-teleop/twist_mux) | Picks one velocity command from several by priority, and drops an input that goes quiet | 4.5.0 | Apache-2.0 | CPU only, on the Hive desktop | Set the inputs cmd_vel_manual, cmd_vel_agent and cmd_vel_nav for each ground robot, manual first, with a 0.5 s timeout each. |
| [nav2_velocity_smoother](https://github.com/ros-navigation/navigation2) | Smooths velocity commands and caps speed and acceleration | 1.3.14 | Apache-2.0 | CPU only, on the Hive desktop | Set speed and acceleration from the limits table, and a 0.5 s timeout. It sits after twist_mux. |
| [nav2_collision_monitor](https://github.com/ros-navigation/navigation2) | Slows or stops the base when a scan point enters a zone around it | 1.3.14 | Apache-2.0 | The robot's own computer and a LiDAR scan | None from Hive. The robot's builder sets it up in the robot's own stack, as the last step before the wheels. |
| [GLIM](https://github.com/koide3/glim) | LiDAR and IMU odometry that feeds RTAB-Map | 1.2.2 | MIT | CPU only, on the Hive desktop | Set the LiDAR, its IMU and the transform between them. Choose the CPU modules. |
| [small_gicp](https://github.com/koide3/small_gicp) | Lines up the drone's depth points with the map | 1.0.0 | MIT | CPU only, on the Hive desktop | Set the point spacing and the largest match distance. |
| [Beluga AMCL](https://github.com/Ekumen-OS/beluga) | Particle filter that finds the mule on the map from its 2D scan | 2.2.0 | Apache-2.0 | CPU only, on the Hive desktop | Set the wheel-motion noise, the scan topic and the start pose. |
| [Pinocchio](https://github.com/stack-of-tasks/pinocchio) | Computes arm reach from the URDF | 4.1.0 | BSD-2-Clause | CPU only, on the Hive desktop | None. Hive writes the reach script. |
| [Shapely](https://github.com/shapely/shapely) | Computes the 2D footprint and its margin | 2.2.0 | BSD-3-Clause | CPU only, on the Hive desktop | None. Hive writes the footprint script. |
| [trimesh](https://github.com/mikedh/trimesh) | Reads the 3D meshes named in the URDF | 5.2.6 | MIT | CPU only, on the Hive desktop | None. |
| [srdfdom](https://github.com/moveit/srdfdom) | Reads the SRDF file that ties the gripper to the arm | 2.0.7 | BSD-3-Clause | CPU only, on the Hive desktop | None. Hive reads the gripper group and the links that may touch. |
| [rtabmap_ros](https://github.com/introlab/rtabmap_ros) | Builds and keeps the shared 3D map | 0.23.13 | BSD-3-Clause | CPU only, on the Hive desktop | Set the inputs, frames and map resolution. |

### Stream cards

A stream card tells the rest of Hive how to read one sensor. Shared perception uses it to know what a camera can prove. A mono camera can never report a color. The network uses it to plan bandwidth. A field the code does not give is marked "missing, to calibration", never filled with a guess.

**Where it runs:** JSON files in the review bundle on the Hive desktop.

**How it works**

1. Identity: topic or MAVLink message id, message type, and direction.
2. Sensor kind: color, mono or depth camera, 2D or 3D LiDAR, IMU, odometry, GPS or other.
3. Format: for example rgb8, bgr8, mono8, mono16 or Bayer. Depth 16UC1 is in millimeters and 32FC1 in meters.
4. Geometry: the frame name, the mount pose from the URDF or "to calibration", and the camera axis rule.
5. Intrinsics: where camera_info comes from, width, height, distortion, field of view and range.
6. Timing: the normal rate, what the time stamp means, and which clock made it. The offset is unknown until measured.
7. Transport: QoS, which streams belong together, compression, where the stream goes, and bytes per second.
8. Status for each field: from code, from the URDF, or missing.

**Rules**

- A mono stream can never report a color.
- The Composer tags streams. It does not slow or change them.
- Raw images never cross the Wi-Fi.
- Color or mono is confirmed on the live stream, not only from the code.
- A video stream that is not a ROS 2 topic gets no card in version 1. It goes on the gap list.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Drone color stream | 848x480 JPEG, quality 80, 5 Hz | guess |
| Drone depth | 424x240, at most 1 Hz | guess |
| Rover wrist camera | 640x400 JPEG, quality 80, 10 Hz | guess |
| Drone down camera | 728x544 JPEG, quality 80, 5 Hz | guess |
| Rover 3D LiDAR cloud | about 5,205 points at 12.3 Hz | worked out |
| Rover LiDAR IMU | 500 Hz; 200 Hz only if the simulation check shows an equally good map | checked |
| Mule 2D LiDAR | 720 beams at 10 Hz | worked out |
| Odometry, frames and joint states | about 50 Hz | guess |

**When something fails**

| If | Then |
| --- | --- |
| The mount pose is not in the URDF | The card says "to calibration" and the pose is measured at onboarding. |
| A video stream cannot be found in the code | It is listed as a gap. The stream is not invented. |
| camera_info is not in the repository, which is common | The card says "missing" and the values are read from the live driver at onboarding. |

**It is done when:** Every stream found in the code has a card, and every field has a status.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [jsonschema](https://github.com/python-jsonschema/jsonschema) | Checks each file against its schema and refuses a bad one | 4.26.0 | MIT | CPU only, on the Hive desktop | None. Hive writes the schema files. |
| [sensor_msgs (common_interfaces)](https://github.com/ros2/common_interfaces) | Defines the image, scan, point cloud and IMU messages the cards describe | 5.3.8 | Apache-2.0 | CPU only, on the Hive desktop | None. |
| [image_transport_plugins](https://github.com/ros-perception/image_transport_plugins) | Compressed image and depth topics that cross the Wi-Fi | 4.0.7 | BSD-3-Clause | The robot's own computer | None from Hive. It runs in the robot's own stack. The builder sets JPEG quality to 80, because the default is 95. |

### Join record

The join record is the single source for a robot's identity and connection. The Composer first fills in what the code shows: command inputs, timeouts and other command sources. When the robot joins the network, the measured fields are added. If the command input, the security state or the list of other command sources is missing, Hive may only read from the robot, not command it. In version 1 the security state is simply "none": there are no ROS 2 keys and no MAVLink signing, only a Wi-Fi password for each robot.

**Where it runs:** A JSON file kept by the Composer on the Hive desktop. The live reads run inside the robot's gateway. Nothing goes on the robot.

**How it works**

1. Identity: robot id such as rover-01, host name, namespace /rover_01 and frame prefix rover_01/.
2. Address: MAC and fixed IP. Rover 10.42.0.11, mule 10.42.0.12, drone 10.42.0.13.
3. ROS 2: domain id (rover 11, mule 12, drone 13), ROS version, and the messaging layer in use.
4. Commands: each command input, its timeout in force, and which input wins when several are active.
5. Stop: the stop interface the robot offers.
6. Drone only: MAVLink system id and the PX4 failsafe settings, read through MAVSDK by the gateway (the desktop program, one per robot, that is the only writer to it).
7. Other command sources: a joystick node, an RC transmitter, or another ground station.
8. Measured at join: the live graph, parameters, message definitions, robot description and fixed frames, then the rate and size of each stream, clock state, link-check result and join time.
9. Also from the code: security mode, any settings a person must change, and open gaps.

**Rules**

- No command input, security state or command-source list means no commanding. "None" is a valid security state in version 1.
- Hive installs nothing on a robot. A person may change a setting over SSH.
- Hive is the only ground station. Any other one is flagged.
- Hive reads PX4 settings and never writes them.
- This is the only list of the join record's fields, and the builder of the network part owns it.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Join time target | under 5 s | guess |
| Ground robot command timeout asked for | 0.5 s |  |
| Hive ground station id | system 245, component 190 |  |
| Clock error to count as synced | under 20 ms |  |
| Drone address | udpout://10.42.0.13:14550 |  |

**When something fails**

| If | Then |
| --- | --- |
| The robot command timeout is off | Hive refuses motion until the owner turns it on. |
| The PX4 failsafes do not fit the rules | The gateway refuses offboard control and says which setting is wrong: COM_OF_LOSS_T over 1.0 s, an offboard-loss action that is not Land or Position, or NAV_RCL_ACT set to Return. |
| The clock is not synced | The join is not finished and the robot cannot be re-armed. |
| The robot gets a new Wi-Fi radio | Its MAC changes. It joins again with the same robot id and a new MAC in the record. |

**It is done when:** All identity, command, stop and link fields are filled, and the link check passed.

**Still open**

- The PX4 failsafe values have not been tried in the simulator yet.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [jsonschema](https://github.com/python-jsonschema/jsonschema) | Checks each file against its schema and refuses a bad one | 4.26.0 | MIT | CPU only, on the Hive desktop | None. Hive writes the schema files. |
| [rclpy](https://github.com/ros2/rclpy) | Reads the live graph: nodes, topics, publishers and QoS | 7.1.13 | Apache-2.0 | CPU only, on the Hive desktop | None. Hive writes the code that calls it. |
| [MAVSDK](https://github.com/mavlink/MAVSDK) | Talks MAVLink to the drone from its gateway | 4.7.0 | BSD-3-Clause | CPU only, on the Hive desktop | None to the library. The gateway sets the address, system id 245 and component id 190. |
| [Fast DDS](https://github.com/eProsima/Fast-DDS) | The ROS 2 messaging layer between each robot and its gateway | 2.14.8 in Jazzy (newest release is 3.6.3) | Apache-2.0 | CPU only, on the Hive desktop | One profile file per gateway on the desktop, with the robot's IP as the only peer. |
| [domain_bridge](https://github.com/ros2/domain_bridge) | Runs inside the gateway and carries topics between the robot's domain and the Hive bus | 0.5.0 | Apache-2.0 | CPU only, on the Hive desktop | Use it as a library inside the gateway, with the topic list and renames from this record. |
| [twist_mux](https://github.com/ros-teleop/twist_mux) | Runs in the robot's own stack. Its input timeouts are read into this record | 4.5.0 | Apache-2.0 | The robot's own computer | None from Hive. The Composer reads the inputs, priorities and timeouts. Husarion robots hold them in the twist_mux_controller settings, at 0.2 s. |
| [mavlink-router](https://github.com/mavlink-router/mavlink-router) | Lets the drone's one MAVLink link serve several programs, so Hive can connect over Wi-Fi | 4 | Apache-2.0 | The robot's own computer | None from Hive. It is part of the drone's own stack, with a UDP server on port 14550. |

### Remote-control list

This is a card with one entry per manual control. The app draws its buttons from it. A control appears only if its command was matched in the code, so there is never a button that does nothing. Buttons send one fixed speed while held. There are no joysticks. The entry says what happens when the person lets go.

**Where it runs:** A JSON or YAML file on the Hive desktop. The app draws it, and every press goes through the robot's gateway.

**How it works**

1. Card header: robot id, robot software type, and the stop control.
2. Possible controls: drive forward and back, turn, up and down, take off, land, arm jog, gripper open and close, stop.
3. Each control: id, label, and button type (hold, press or toggle).
4. The command it sends: message type, topic, frame and units, with the code line it came from.
5. Limits, and one fixed speed that is a stated safety margin.
6. Timeout, hold-to-run flag, and what the robot does when the button is released.
7. Mode and parameters the robot must be in, such as PX4 offboard.
8. The skill and safe test it depends on, and its status.
9. Wheels use a velocity command. The drone uses small position targets, never a speed. The arm uses short joint paths. The gripper uses its own action.

**Rules**

- No match, no control.
- The RC transmitter always wins over the app.
- Every manual command passes the same limits check as an agent command.
- A control is grayed out, with the reason shown, until its onboarding test passes.
- No motion buttons while the robot's own command timeout is off.
- Hive never publishes on the robot's own manual input. It uses the robot's autonomy input.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| PX4 offboard setpoints while held | at least 2 Hz | checked |
| Wheel controller timeout, default | 0.5 s | checked |
| App hold signal | every 250 ms | checked |
| Gateway stops manual motion after | 0.5 s without a hold signal | guess |
| Creep speed, rover and mule | 0.1 m/s and 0.3 rad/s | guess |
| Creep speed, arm | 10 % of arm speed; one joint, at most 5 degrees per press | guess |
| Creep speed, drone | 0.25 m/s across, 0.2 m/s up or down | guess |

**When something fails**

| If | Then |
| --- | --- |
| The person lets go or the link drops | The gateway stops sending, and the robot's own timeout stops it. |
| PX4 is listening to an RC transmitter first | Hive sends offboard setpoints, not stick input. The needed setting is checked live. |
| The app stops sending the hold signal for 0.5 s | The gateway stops the motion itself. A test for false stops still has to confirm this value. |

**It is done when:** Every matched command has one entry with a source, a limit and a release behavior.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [jsonschema](https://github.com/python-jsonschema/jsonschema) | Checks each file against its schema and refuses a bad one | 4.26.0 | MIT | CPU only, on the Hive desktop | None. Hive writes the schema files. |
| [geometry_msgs (common_interfaces)](https://github.com/ros2/common_interfaces) | Defines the velocity command for wheels | 5.3.8 | Apache-2.0 | CPU only, on the Hive desktop | None. |
| [ros2_controllers](https://github.com/ros-controls/ros2_controllers) | Its wheel controller takes the drive command and stops after its timeout, 0.5 s by default | 4.43.1 | Apache-2.0 | The robot's own computer | None from Hive. It runs in the robot's own stack; Hive reads its parameters. |
| [MoveIt 2 (with MoveIt Servo)](https://github.com/moveit/moveit2) | MoveIt Servo turns an arm-jog button into smooth joint motion | 2.12.4 | BSD-3-Clause | CPU only, on the Hive desktop | Generate its config from the robot's URDF and SRDF. |
| [control_msgs](https://github.com/ros-controls/control_msgs) | Defines the gripper action | 5.11.0 | BSD-3-Clause | CPU only, on the Hive desktop | None. |
| [twist_mux](https://github.com/ros-teleop/twist_mux) | On the desktop: a manual command beats the agent and navigation | 4.5.0 | Apache-2.0 | CPU only, on the Hive desktop | Set the inputs cmd_vel_manual, cmd_vel_agent and cmd_vel_nav for each ground robot, manual first, with a 0.5 s timeout each. |
| [nav2_velocity_smoother](https://github.com/ros-navigation/navigation2) | Smooths button commands and caps speed and acceleration | 1.3.14 | Apache-2.0 | CPU only, on the Hive desktop | Set speed and acceleration from the limits table, and a 0.5 s timeout. It sits after twist_mux. |
| [MAVSDK](https://github.com/mavlink/MAVSDK) | Sends position targets, take-off and land for the drone buttons | 4.7.0 | BSD-3-Clause | CPU only, on the Hive desktop | None to the library. The gateway sets the address, system id 245 and component id 190. |
| [nav2_collision_monitor](https://github.com/ros-navigation/navigation2) | Checks manual drive commands as well, so a button cannot push a ground robot into something | 1.3.14 | Apache-2.0 | The robot's own computer and a LiDAR scan | None from Hive. The robot's builder sets it up in the robot's own stack, as the last step before the wheels. |

## Hand over

### Agent package

The package is what turns a general AI model into this robot's brain. A draft is built before the review, so that a person can read it. The agent may load only the version with the final approval. The package is hashed so any change shows. It holds the body, the tools, the limits and the things the agent must refuse. Code enforces the limits. The model is never trusted with numbers. The Executive gets the short card and the limits table, read-only.

**Where it runs:** Files on the Hive desktop. The robot's body server loads the package and offers the tools to the agent. The model itself runs on campus (ARC).

**How it works**

1. Part 1, identity: robot id, body type and package version.
2. Part 2, body facts, each with its source.
3. Part 3, body prompt: a model writes it, a program checks every number in it, and a person approves it.
4. Part 4, tools: one per granted skill, plus bounded motion commands. Each has a name, description, input and output schema, conditions, motion class (what it moves, such as base or arm; it decides whether the tool needs the right to move), whether it touches things, timeout and limit links.
5. Part 5, limits table: quantity, bound, unit, frame, what it applies to, source, margin and who set it.
6. Part 6, streams: the ones the agent may read.
7. Part 7, refusals: anything not granted, outside a limit, missing a precondition, or resting on an unknown fact.
8. Part 8, card for the Executive: skills with grant state, conditions in hive.check/v1, motion class, readiness, versions of the limits and margins, calibrated flag, refusal classes, footprint, reach, load surface, mounts and robot state.
9. Also on that card: records for passive parts (the mule deck, the rover gripper), and measured settle times and delays. The robot state is reviewed, calibrating or live.
10. Added for the agent: a motion card, worked examples, a proof for each tool, other ways to try, grasp settings, and which streams each tool needs.
11. Hash the whole package. All readers get the same file, package.json, from the Composer service.

**Rules**

- The agent loads only a package whose hash is in the approval log. Before that it is a draft for the review.
- Every number in the prompt must match a fact or a limit.
- Limits are enforced in code outside the model.
- A tool stays pending until its live test passes.
- The Executive plans only robots whose state is live.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Parts | 8 |  |
| Success with a robot resume, against without | 37.8% against 15.6% |  |

**When something fails**

| If | Then |
| --- | --- |
| A number in the prompt has no matching row | The prompt is refused and written again. |
| A test at onboarding fails | The tool is taken away and a new package version is made. |
| A PX4 failsafe can trigger Return | The package refuses flight, because Return is unsafe indoors. |

**It is done when:** All eight parts pass their schemas, every number is traced, a person approved the prompt, and the hash is stored.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [jsonschema](https://github.com/python-jsonschema/jsonschema) | Checks each file against its schema and refuses a bad one | 4.26.0 | MIT | CPU only, on the Hive desktop | None. Hive writes the schema files. |
| [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) | Offers the tools to the agent in a standard form | 2.4.1 | MIT | CPU only, on the Hive desktop | Add fields for preconditions, limits and proof. MCP has none of its own. |
| [A2A agent card](https://github.com/a2aproject/A2A) | The shape of the short card for the Executive | 1.0.1 | Apache-2.0 | CPU only, on the Hive desktop | Copy the AgentSkill shape only. Hive does not run the protocol. |

### Test plan and expected graph

The Composer measures nothing itself. It writes two files for onboarding. The first lists every fact and skill to test, in order. The second lists the nodes, topics and command sources that should exist, so anything extra shows up. One review click approves the bundle and this plan together. Every live test runs at onboarding, never in a mission.

**Where it runs:** JSON files on the Hive desktop. The tests measure from the desktop and the Wi-Fi access point, with no test tool on the robot.

**How it works**

1. List the facts to measure: mount poses, camera intrinsics, time offsets, color or mono, frames, signs, units and timeouts.
2. Add real stopping, footprint, reach, deck position, live settings such as COM_RC_IN_MODE, and other command sources.
3. Add the tests for each pending skill. Tier 1 is live with no motion. Tier 2 is one small motion. Tier 3 is a dry run with a person watching.
4. Put speed and stopping first, because the later motion tests depend on them.
5. Example tests: hover at 0.5 m, drive 0.2 m, one arm joint 5 degrees, gripper open and close empty, then pick a light test block.
6. Mark tests that need a person to place a test box, and tests that wait until a partner robot is added.
7. Write the expected graph: nodes, topics, QoS, rates, allowed publishers per topic, and expected MAVLink sources.
8. Mark each graph entry required, optional or not allowed, and link it to its fact.
9. Hash the plan and store the hash in the approval record.

**Rules**

- No live test runs before a person has approved the bundle and the plan.
- A person stands at the physical stop for every motion test. A safety pilot covers every drone step.
- Ground and arm tests run only while a button is held.
- No printed target is used.
- No mission starts while a robot is being tested.
- The Executive gives the one-mover lease (the one right to move in the whole fleet) to the calibration run, so nothing else moves.
- Version 1 has no drift check before each mission.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| First drone hover | 0.5 m high | guess |
| First drive | 0.2 m | guess |
| First joint move | 5 degrees | guess |

**When something fails**

| If | Then |
| --- | --- |
| The live robot shows a publisher that is not in the plan | It is reported as an unknown command source. If it can move the robot, no motion test starts. |
| A skill cannot be tested yet, because a partner robot is missing | It stays pending, and the Executive does not plan it. |

**It is done when:** Every pending skill and every unconfirmed fact has a test, and the plan hash is in the approval record.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [jsonschema](https://github.com/python-jsonschema/jsonschema) | Checks each file against its schema and refuses a bad one | 4.26.0 | MIT | CPU only, on the Hive desktop | None. Hive writes the schema files. |
| [rclpy](https://github.com/ros2/rclpy) | Reads the live graph: nodes, topics, publishers and QoS | 7.1.13 | Apache-2.0 | CPU only, on the Hive desktop | None. Hive writes the code that calls it. |
| [rosgraph_monitor](https://github.com/ros-tooling/graph-monitor) | Watches the live graph, QoS and node health | 0.2.3 | Apache-2.0 | CPU only, on the Hive desktop | Feed its output to the Hive compare script. It does not compare with a plan itself. |
| [ros2_snapshot](https://github.com/CNURobotics/ros2_snapshot) | Saves a running ROS 2 system as a file; a model for the expected graph format | 0.0.7 | Apache-2.0 | CPU only, on the Hive desktop | Copy the format, and add required, optional and not-allowed marks. |
| [greenwave_monitor](https://github.com/NVIDIA-ISAAC-ROS/greenwave_monitor) | Measures topic rate and delay against an expected rate | 1.0.0 | Apache-2.0 | CPU only, on the Hive desktop | Set the expected rate of each topic from the stream cards. |

### Gap report

The gap report is how Hive stays honest. Every fact that is missing, unsure or in conflict becomes one entry with a type. A gap blocks only the skills that need it, not the whole robot. Each entry says what closes it: a live test, a person, or a small converter called glue.

**Where it runs:** A JSON file in the review bundle on the Hive desktop. Converters also run on the desktop, never on the robot.

**How it works**

1. Write each gap with: id, type, the fact and its source, skills it blocks, severity, and what closes it.
2. missing_role: no code for a job a skill needs. It blocks.
3. low_confidence_match: L1 and L0 block. L2 blocks only until a person confirms it.
4. calibration_required: only a live check can confirm it. It does not block; the test is on the list.
5. glue_required: a conversion is needed that the tested converters do not cover. It blocks until the glue passes its tests.
6. conflict: two sources disagree. For a limit, the lower one wins and nothing is blocked. Anything else blocks until a person decides.
7. unreadable_source: a file could not be read. It is flagged for the reviewer.
8. command_source: another ground station or a joystick node was found. It is flagged for safety. The safety pilot's RC transmitter, declared when the robot is added, does not count.
9. unsafe_setting: for example, the command timeout is off. An arm that holds its pose by itself is not refused for this. It blocks motion, and only the owner can close it.
10. For glue, use tested converters first. A model may draft glue only if a person asks for it, with a list of allowed operations, tests, replay, simulation and final approval.

**Rules**

- A gap blocks only the skills that need it.
- Nothing missing is ever filled with a guess.
- Only the robot's owner can close an unsafe setting.
- A converter belongs to the robot's gateway, which starts it, restarts it and reports when it fails. Its output keeps the capture time, so a late message counts as old.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Gap types | 8 |  |
| Model success on ROS code migration | 5.7 to 10.9% |  |

**When something fails**

| If | Then |
| --- | --- |
| A gap blocks a skill the mission needs | The Executive cannot plan that skill, and says why. |
| Glue fails a test | The gap stays open and the skill stays blocked. |

**It is done when:** Every blocked skill points to at least one gap, and every gap says what closes it.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [jsonschema](https://github.com/python-jsonschema/jsonschema) | Checks each file against its schema and refuses a bad one | 4.26.0 | MIT | CPU only, on the Hive desktop | None. Hive writes the schema files. |
| [tf2_ros](https://github.com/ros2/geometry2) | Joins the frames of the robot and changes points from one frame to another | 0.36.23 | BSD-3-Clause | CPU only, on the Hive desktop | None. Set the frame names for each robot. |
| [topic_tools](https://github.com/ros-tooling/topic_tools) | Repeats a topic, or changes its format or units with a short expression | 1.3.4 | Apache-2.0 | CPU only, on the Hive desktop | Allow only expressions from a fixed list. |
| [message_filters](https://github.com/ros2/message_filters) | Pairs messages from two streams by time stamp | 4.11.18 | BSD-3-Clause | CPU only, on the Hive desktop | Set the queue size and the largest time gap. |
