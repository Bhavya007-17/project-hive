# Composer and Onboarding

Reads the code of a new robot, then tests the robot before it joins.

- Who: Bhavya built it, Aarya G. checks its library: [Check the bricks and skills](https://bhavya007-17.github.io/project-hive/#tasks/s3)
- Flowchart: [Composer](https://bhavya007-17.github.io/project-hive/#software/composer), [Onboarding](https://bhavya007-17.github.io/project-hive/#software/onboard)
- Test: `uv run pytest desktop/composer`
- Address: `127.0.0.1:8789`
- Formats: [contracts/onboarding](../../contracts/onboarding), [contracts/package](../../contracts/package)

Rules:

- Every fact names the file and the line it came from. What the code doesn't show goes into the gap report
- It never makes up a skill, and a robot that looks like a known one doesn't get its skills
- A person approves the result before the robot goes live
- The robot's code is untrusted. Read it, never run it outside the sandbox, and remove secrets before you store anything

## Folders

The paths are under `hive_composer/`, except the last three, which lie beside it.

| Folder or file | What it does |
| --- | --- |
| `read/` | Takes what a person handed in, makes a copy without secrets, and parses it into facts. Two campus models may read what the parsers could not settle, in public code only |
| `library/` | Roles, bricks and modules, the tools that mine them, and the command that approves them |
| `match/` | Finds the brick for each role: a released package, then the code's structure, then a search by meaning with two models |
| `level.py` | How sure a match is, from L4 to L0. No model sets a level |
| `describe/` | Puts facts and matches into the facts and gaps of the package |
| `outputs/` | Stream cards, join record, remote list, gap report, test plan, package |
| `sandbox/` | Expands launch and xacro files in a Podman container under gVisor, and lists the setups that the code holds |
| `service/` | The service the app talks to: runs, review, files, events |
| `configure.py` | Sets up the modules of the body and grants or blocks each skill. No model |
| `shapes.py` | The files that the parts hand to each other, and their checks |
| `written.py` | The two steps in which a model writes: hints from public documents, which become gaps to check, and the text about the body, a draft that a person approves. Neither gives a value or grants a skill |
| `compose.py` | One run from the input of a person to the review bundle |
| `score/` | Reads test robots with the whole Composer and counts right, missed and wrong facts and wrong grants against answers that the reviewer, an AI agent, wrote from the code; see Score |
| `systemd/` | The unit file that runs the service (`hive-composer.service`) |
| `tests/` | The tests, with made-up robots and files and the answers for the test robots. `run_robot.py` takes one of four robots from its code to a bundle, and `tests/app/` runs the app against the service by hand |

## Start

Until a person has approved bricks (step 8 below), the service can bring only a drone whose firmware is named to the review. It cannot read a rover or an arm.

The computer is the Hive desktop (Linux). Development used WSL with Ubuntu 24.04.

First set `BETTERLEAKS`, step 1 below.

```bash
uv sync --all-packages --locked
sudo install -d -o "$USER" /var/hive/composer   # once; or set HIVE_COMPOSER to a folder of your own that exists
uv run python -m hive_composer.service.main
```

The service listens on `127.0.0.1` only. It keeps its database, uploads and runs in that one folder, and only one service can use a folder at a time. For every run it starts `python -m hive_composer.compose <run folder>`.

The search by meaning needs more packages (1.2 GB) and its model, fetched once:

```bash
uv sync --all-packages --extra meaning --locked
uv run python -m hive_composer.match.embedding
```

A later `uv sync` without `--extra meaning` removes those packages again. While developing, keep them in an environment of their own by setting `UV_PROJECT_ENVIRONMENT`.

### Settings

| Variable | Meaning | When it is missing |
| --- | --- | --- |
| `HIVE_COMPOSER` | The folder of the service. Default `/var/hive/composer` | The service does not start when the folder does not exist |
| `HIVE_COMPOSER_PORT` | Default 8789 | |
| `BETTERLEAKS` | The secret filter, a program | The service does not start |
| `HIVE_COMPOSER_NETWORK` | JSON file: robot id to `host_name`, `ip`, `ros_domain_id`, `ros_distro` and, if wanted, `middleware`, `mac` and `skill_test_time_s` | A run stops. Without `ros_distro` no released package is proven |
| `HIVE_COMPOSER_PUBLIC` | JSON file: a list of the addresses of the repositories that are public, each letter by letter as typed at the intake | No code counts as public, so no model reads any |
| `HIVE_SLOTS`, `CREDENTIALS_DIRECTORY` | Which models are picked, and their keys, as for the Executive (`desktop/models/README.md`) | No model is asked, and the run says so as a gap |

A run asks the campus models only when the service has its slots, its key and the address of the repository on the list of public code, which a person keeps. Nobody has written that list for the Hive desktop yet.

A network file, with addresses that stand for your own:

```json
{"rover-01": {"host_name": "rover-01", "ip": "192.0.2.10", "ros_domain_id": 1, "ros_distro": "jazzy",
              "skill_test_time_s": 120}}
```

`skill_test_time_s` is the longest time that a skill test may run, in seconds. Hive uses 120 (the project lead's decision of 2027-01-02). It stands in this file for each robot, and the code has no default. Without it no skill test is written, and a gap says so.

## What a person hands in

- **The repository that is started on the robot, and every other one that it needs.** The model of an arm and the driver of a base often stand in repositories of their own, which a `.repos` file or the README names. Hive fetches no repository and no submodule by itself. When it cannot tell the kind of body, the reason names the packages and submodules that are missing.
- **The kind of body** (`body` in the intake), when no file shows it, for example for a base on tracks. It settles what the files leave open. When wheels, joints, commands or the firmware show another kind, the run stops and says so. A name that only speaks of another kind, such as a service `gait/stand_up`, does not stop it then: it can be about something else. The review tells the person who approves that the kind is somebody's word, and which name speaks against it.
- **The start script of this robot** (input `deploy_config`), with the line that starts it, for example `ros2 launch xarm_api xarm7_driver.launch.py robot_ip:=192.0.2.10`. It is the only way to give a launch file a value that no repository holds, such as an address or a serial number. A variable that the code asks for goes into the same script, as a line `export LDS_MODEL=LDS-02` before the one that starts the robot. What a start script starts stands first in the list from which a person picks the setup.

## What a person settles in the review

- **Two models that read different values.** The review shows both, and the person who approves chooses one or refuses both. The chosen value becomes a fact with that person as a source of its own. Without an answer it stays a gap. An answer holds only as long as the models read the same two values.
- **The robot's own stop.** It counts when the code offers it under a name that a brick knows, and a topic says whether it is on. Two ways are known: the services `hardware/e_stop_trigger` and `hardware/e_stop_reset` with the topic `hardware/e_stop`, and the topics `soft_estop/trigger`, `soft_estop/reset` and `soft_estop/status`. It is for the base, and no file shows that it reaches the wheels. The goals of an arm are cancelled by Hive, so a robot with an arm also has to show its joints. The first plan tries the stop while nothing moves. Then the stop has to end a motion of the base on its way, and a person looks at the wheels, before the base does anything else. Hive's own stop of an arm has its own test.
- **Hive's own stop.** A robot that shows no stop of its own that Hive can surely use may be commanded when it sends an odometry or its joints, in which Hive can see that it stands still, and the stop test of the first plan has to pass before any other motion.

## What a person sets up on the Hive desktop

The steps below that download, build or change the system were not run while this file was written: Betterleaks, Podman, gVisor and the cgroup setting were already there.

1. **Betterleaks 2.0.3.** Download it from its release page, compare it with `checksums.txt`, keep it outside the repository and set `BETTERLEAKS`.
2. **Podman**, rootless. Version 4.9.3 was used.
3. **gVisor release-20261223.0** as `~/.local/bin/runsc`. Compare the archive with the published SHA-512 before you unpack it. In WSL it starts only with the usual network: `networkingMode=mirrored` in `.wslconfig` has to be off.
4. **cgroup delegation**, which needs sudo:

   ```bash
   sudo mkdir -p /etc/systemd/system/user@.service.d
   printf '[Service]\nDelegate=cpu cpuset io memory pids\n' | sudo tee /etc/systemd/system/user@.service.d/hive-delegate.conf
   sudo systemctl daemon-reload
   ```

   Then `cat /sys/fs/cgroup/user.slice/user-$(id -u).slice/user@$(id -u).service/cgroup.controllers` must name `cpuset` and `io`.
5. **The sandbox image** (not run for this file): `uv run python -m hive_composer.sandbox.build`
6. **The network file and the public list** named above. A person keeps both.
7. **Campus keys** in `~/.config/hive/`, handed to the service by systemd: `systemd/hive-composer.service` has the two `LoadCredential` lines. Never put a key into the repository or an environment variable.
8. **Approval.** The service uses approved bricks and modules only, and none is approved yet. `uv run python -m hive_composer.library.review` lists what waits; adding `approve` asks for your name and then about each draft, and `approve <brick or module> ...` only about those. Only a person runs that (not run for this file). It asks for a real terminal, which stops a script by mistake, but not a program that opens a terminal of its own.

The systemd unit expects the repository and its environment in `~/hive`. It sets only `BETTERLEAKS` (`~/.local/bin/betterleaks`) and `HIVE_COMPOSER_NETWORK` (`/var/hive/composer/network.json`), so the program and the network file have to lie there. Before a model reads anything, `HIVE_COMPOSER_PUBLIC` and `HIVE_SLOTS` have to be added to its `Environment=` line.

## Tests

```bash
uv run pytest desktop/composer
uv run pytest desktop/composer/tests/test_sandbox_walls.py     # needs Podman and gVisor; skipped with a loud reason otherwise
```

`test_sandbox_walls.py` and `test_break_walls.py` count every box (`hive-box-...`) of the user. Start nothing else that opens a box beside them, such as a whole run of a robot, the service or a second test run, or a test can go red without a fault of the wall.

The Composer tab of the app, in a headless browser against the real service, on a made-up drone only:

```bash
<Python with Playwright and its Chromium> desktop/composer/tests/app/tab.py <empty folder>
```

The head of that file names what it needs. Without the browser its last line says `NOT RUN`.

Tests that need the clones of real robots, `BETTERLEAKS` or the sandbox are skipped when these are missing, and `-rs` shows what was not read, run or expanded. On a small computer, run the test files you changed and not everything at once.

## Score

In `desktop/composer`, how many facts and grants are right, missed and wrong, against right answers that the reviewer, an AI agent, wrote by reading the code line by line; no person has checked them:

```bash
BETTERLEAKS=<program> uv run python -m score.run <answers> <clones> <empty folder>
```

It uses the draft bricks, asks no model, and takes `jazzy` for every robot.

Measured in WSL with draft bricks and without a model. The mined robots ran on commit 931a791, with the sandbox. The held-out robots ran once, on the much older commit 76f8286, with no launch file expanded:

| | 10 mined robots, 931a791 | 10 held-out robots, 76f8286 |
| --- | --- | --- |
| Facts right / missed / wrong | 238 / 0 / 0 | 448 / 99 / 2 |
| Unclear spots right / missed / wrong | 34 / 0 / 0 | 15 / 3 / 0 |
| Grants right / missed / wrong | 0 / 6 / 0 | 0 / 0 / 0 |
| Values that nobody judged | 4070 | 2374 |

- **No number here is a blind test.** The Composer was built with the mined robots in view, and the state of today was changed after the result on the held-out robots was known.
- **The held-out robots ran once, in two parts,** because the first part ended in a crash on one robot. That crash is 53 of the 99 missed facts and all 3 missed unclear spots. By hand the reviewer found more that the scorer does not count: 2 wrong launch nodes, 5 wrong default values and 1 wrong kind of body. For one of these robots the test is weaker, because its address already stood in this repository.
- **The held-out robots are not run again.** The commits that say "after the held-out score" were made because of this result.
- **"0 wrong grants" shows little,** because nothing was granted. Of the 6 missed grants, 2 belong to `so101`, whose launch file starts stand-in motors unless a person changes an argument, and 4 to `turtlebot3_manipulation`, whose kind of body Hive could not tell.

## Limits to know

- **No rover or arm can be read by the real service until a person has approved bricks** (step 8 above). Only a drone whose firmware is named gets as far as the review.
- **Uploaded files stay on the disk as they came, unfiltered,** for as long as a run waits for a person, readable for the user of the service only. An answer starts the next reading, and the hash is that of the original.
- **A comment can hide a driver.** Behind the word "password" the filter hides the whole line and the next one. Such a comment in a driver means the driver is not recognised, and the run says that it knows no base and no arm, without naming the filter.
- **A reading may take four hours, and the service with its reading 4 GB of memory** (`service/reading.py`, `systemd/hive-composer.service`). Above that the reading ends as failed with that reason, and the service goes on. Without the campus models, 88 public robots took at most about 6 minutes each. With them it takes about half a minute more for each open spot, as measured on one arm: of these robots, five would take more than an hour, and the longest about 3.3 hours. The memory limit was tried in a user unit in WSL with 200 MB, not with the file itself.
- **Two runs on the same code** give the same bytes for the same run id and time. With another run id and a later time only these fields differ: `package.created_at`, `package.package_hash`, `stated_at` in the sources of `package.remote_control`, `plan.run_id`, `plan.plan_hash`, `bundle.run_id`, `bundle.package_hash`, `bundle.plan_hash`, `bundle.bundle_hash`.
- **A program that a command starts does not count as started.** `ros2 run` in a shell script, a compose file, a Dockerfile, a service or a file for tmux is one gap that names the programs. So a robot without launch files gets no role. When a launch file starts the same program, the launch file counts. What such a command sets or renames (`--ros-args -p`, `--params-file`, `-r`) is not taken as a value: a topic that hangs on a setting which the command may change becomes a question.
- **A password that stands only in a file name is not found,** and the name can appear as the example in the sentence that counts files not read.
- **A password that a person types into the intake or the review stays in the stored message.** The service refuses words that look like a password or a key. When the filter found the same value in the code, every output shows `<hidden>` in its place. The message itself stays as typed in `composer.sqlite` and in `runs/<run>/order.json`, because a stored line is never changed. Only the user that runs the service and root can read these files (mode 0600 in folders with mode 0700, measured in WSL, not on the Hive desktop). A typed word that does not look like a password and stands nowhere in the code is not recognised and can reach the outputs. The address of a repository is never changed, so a password in its name or path stays in the outputs.
- **Which programs a launch file starts is read from its text.** A node counts as surely started although a later `if` replaces its variable, a `try` or `match` chooses it, or a filter over a list leaves it out.
- **A way out before a call is not seen as a condition.** When a function returns early and a call that makes a topic stands behind that, the topic counts as always there. Many of these returns follow an error, so each of them as a question would bury the real ones.
- **A parameter file named by a relative path,** such as `config/own.yaml`, is read as if launch starts in the package folder. Started from elsewhere, launch only warns and the node starts without these settings.
- **A robot whose files show no joint and have no telling word gets the kind of body that its commands suggest.** It may not move then (`body.not_seen`), until its body file shows the kind or a person names it in the intake.
- **A repository with files for several robots can show signs of more than one body.** The launch file that is picked decides between them, but only by the settings files it loads. A base that is in the code and that this launch file does not start still counts as a sign, and the kind of body can stay unknown because of it.
- **ArduPilot settings are not looked at for the kind of body:** FRAME_CLASS has other meanings for a copter than for a rover.
- **A robot on tracks shows no wheel,** so its gap about the body stays even with a body file.
- **Wheels with another name** (`drivewhl_l_joint`, `tire`) count only when a setting of the drive speaks of wheels; otherwise the run ends with the sentence that the kind of body is unknown.
- **Start scripts that hang on another command.** Only `[` and `test` count as a question. What follows another command, such as `grep -q lidar /etc/robot && ros2 launch ...`, counts as always started.
- **What a launch or xacro file asks of the robot's computer** (variables, host name, user, time, chance, devices, programs, packages, files outside the code) becomes a gap, because the sandbox cannot know it. Not noticed: a compiled module, `time.monotonic`, `os.sched_getaffinity`, `secrets`, and a network connection that the file tries and does without when it fails. A launch file that uses `getpass` is not expanded, because the secret filter takes the word behind it for a password and puts `hidden_1` there. The gap then names an error that the filter made and not the robot.
- **The sandbox counts processes, not threads.** A launch file that starts more than 256 processes is stopped; one that starts 1500 threads is not, and only the limits of time, memory and processor hold it.
- **A launch file that leaves a locked folder in `/tmp`** cannot be compared with the other set-ups. It is read all the same and counts as different from each of them, so a person is asked more and not less.
- **A parameter file whose package is named in another way than `$(find-pkg-share ...)`,** such as `$(find-pkg-prefix ...)`, `$(exec-in-pkg ...)` or one substitution inside another, can stand in a gap with a cut name.
- **A launch file that includes one from a package nobody handed in,** such as a simulator or a sensor driver, is read without it, and a gap names it. What the missing file starts, and what it would set for the nodes behind it, stays unknown. When another file of that package is needed, such as a body file, the launch file is not read.
- **A node without a name in the launch file and without code in the repository is taken for the one that its parameter file names.** A namespace that only the code gives a node, such as `Node("own", "left")`, is not seen.
- **The check of the body prompt looks at numbers only:** a number without a row in the facts is refused, but words that claim an ability are not checked, so a person has to read the prompt before approving it.
- **After a hard kill of the reader** an empty Podman entry (state Created) can stay. It runs nothing and can be removed with `podman rm`.
- **The battery failsafe of PX4 can also make a drone return.** Hive does not read it, because no program here reads battery data, so a person has to check `COM_LOW_BAT_ACT`.
- **Whether a PX4 drone opens a MAVLink link where Hive calls it** is not checked. Only an export with 0 in all three of `MAV_0_CONFIG`, `MAV_1_CONFIG` and `MAV_2_CONFIG` stops every skill that moves the drone, with a gap. `hold` stays.
- **The mode of a MAVLink link is not checked either.** PX4 1.18 sends its position (`ODOMETRY`) by itself only in the modes onboard, external vision and config, and the link that is open by default has the mode normal. On such a link `take_off`, `land`, `fly_to`, `fly_step`, `move_aside` and `hold` cannot show that they worked. They can be granted pending a test all the same. Hive has no step yet that asks the drone for the message.
- **A failsafe of PX4 that can return stops all motion, also where its threshold switches it off.** `COM_POS_LOW_ACT` is 3 (Return) out of the box and does nothing while `COM_POS_LOW_EPH` is -1. Hive does not weigh one against the other: set `COM_POS_LOW_ACT` to 5 (Land).
- **The acceleration of a drone is no limit in its package.** PX4 1.18 uses `MPC_ACC_HOR` in its own automatic and manual modes, not for the position targets that Hive sends. What it holds there is the largest tilt, `MPC_TILTMAX_AIR`, and every flight carries it.
- **Hive does not set how fast a drone comes down when it lands.** PX4 lands by itself: at `MPC_LAND_SPEED` below `MPC_LAND_ALT2` (5 m), faster above it, up to `MPC_Z_VEL_MAX_DN`, and with a distance sensor at `MPC_LAND_CRWL` in the last metre. The 0.2 m/s in the card of `land` counts for the way to the pad.
- **"PX4 does not list it for this release" is not true for every setting.** PX4 makes the names of some settings while it is built, such as `SER_TEL1_BAUD` and `PWM_MAIN_FUNC1`, and the table of the Composer does not have them. They stay questions that block nothing.
- **A drone needs a height limit** (`GF_MAX_VER_DIST` above 0) for every flight skill except `land` and `hold`.
- **Two kinds of file are not read at all, with a gap that says so:** an XML file with a DOCTYPE, and a YAML file that repeats a part through an alias (`*name`). ROS reads both in a launch file; it refuses the alias in a parameter file.
- **3-D shapes** (`.dae`, `.obj`, `.ply`, `.step`, `.stl`, `.stp`) are searched for secrets without their lists of numbers, and are not in the clean copy. A gap counts them.

### Rare cases that stay open

Found by reading public robots, and left on purpose. In these the value is missing, or it stays a question:

- **Limits that stand only in code:** in a C++ structure given as a default argument, as a bare number in a comparison (`if (age < 0.5)`), in an Arduino sketch, in a keyboard program, or in the plugins of a simulator.
- **Settings that a program opens for itself,** such as `yaml.safe_load(file)["node"]["ros__parameters"]` in Python, and `$(var prefix)` inside a parameter file.
- **A Python loop over a written-out list** (`for side in ("left", "right"):`): the names made in it stay open, and the gap asks about the list as if it were a condition. 1 of 208 robots.
- **A name made by a method of an object** whose class the code does not show, by a class in another package, or by a setting that the program changes while it runs.
- **Programs started by a Python file that the launch file imports,** and variables that a launch file sets inside a node (`<env>`, `additional_env`) or through `os.environ`.
- **Controllers that a longer shell line activates** (`sleep 5; ros2 control load_controller ...`), a command in a Python loop over their names, or one with a parameter file behind the name. Only a command that does nothing but load and activate counts as a spawner.
- **A parameter file in a folder that nobody can read,** because an argument or a function gives it: every setting that it could change stays a question, also when the package has a file with that name. For the file of a controller manager the same holds when the folder is that of the launch file (`__file__`).
- **Steps up from the launch file are not counted.** A launch file that names a file above its package, such as `Path(__file__).parents[2] / "config" / "own.yaml"`, gets the package's own `config/own.yaml` instead, when the named file is not in the repository. The same happens when a function of the launch file is called `path`, `parent` or `resolve`. Neither was seen on a real robot.
- **A C++ constant whose value stands in no included file,** such as an `extern const` with its value in another `.cpp`, or one that the build sets.
- **A start script that loads another file** (`source other.env`): what that file sets is unknown.
- **A stop that the code adds through functions of its own,** as the driver of a Husarion robot does, or under another name. Hive's own stop is used instead.
- **A camera that gives a gray picture** (`sensor.mono_image`): skills can ask for one, but no brick finds it yet.
- **Cars and tricycles that steer through a program of their own, swerve drives, drones flown through MAVROS position commands, and the xArm driver** have no brick for that way of moving.

In these, a value or a role can be wrong although every check passed. The person at the review has to look for them:

- **A unit that the name does not say.** A turning limit in degrees is read as rad/s, and a time-out of `500` in milliseconds as 500 s. A time-out above 2.0 s blocks all motion.
- **A car whose driver takes a plain speed command** gets the role of a base that turns on the spot, unless a joint, a setting, a message or a package says that it steers. A `wheelbase` alone says nothing, because robots that turn on the spot have one too. The turn in the first tests then fails.
- **A simulated flight controller behind MAVROS** (an address such as `127.0.0.1`) looks like a real one. A person checks the link.
- **Odometry that only adds up the commands,** when no setting says so, looks like a measured one. So does a program that turns the wheels of the picture in RViz from the speed command and has a setting for the wheels: it gets the role of a wheel sensor.
- **The scan of another robot,** which a program of this robot fetches over the network, looks like the one of its own LiDAR: both come from a `host` and a `port`.
- **A stop of the arm** under the name `hardware/e_stop_trigger` counts as the stop of the base. The stop test of the base then fails.
- **Where a camera sits.** `pick` and `place` need one that the arm carries. When the robot model shows that it does not, they are blocked. When the files do not show it, a gap says so, and the test of the camera mount has to settle it.
- **A program that is no drive but looks like one:** a gimbal with encoders that publishes its speed as a `Twist`, or a converter for a steered car with a `wheelbase` setting, counts as a base. A program that only passes on `odom` can get the role of the odometry.
- **A program that uses a class of another package** without naming that package in its `package.xml`: what its launch file gives the class is not seen, and the value of the code is stated.
- **A constant with the name of one in a header of another package:** the reader takes the one of its own package, when the file includes it and that package gives the name one value only. A header of a library with the same file name as one of the package is taken for that one.
- **A setting behind a value that the models read.** When a launch or parameter file changes a setting that may feed the value, the answer does not count and a gap names the setting. The reader follows the setting through the variables and functions of the files that were quoted or asked about. It does not see a variable that a function of the robot fills through its arguments, a setting whose name comes from a `#define`, nor a file outside the repository. The headers and the other files that may fill their variables go to the models together with the code. When one of them does not fit and may give the value, the answer does not count, and a gap names the file. A setting read with `get_parameter_or` does not count as changed when the launch file takes the parameter file from an argument. The value that `main.cpp` gives to the constructor is not compared with the one in the header, and a condition counts as on when its launch file says so, although another launch file turns it off. Not followed are Python names imported in brackets over several lines, with `*` or from an `__init__.py`, and of two headers with the same name only the nearest is taken. It takes too much rather than too little, so some right answers become gaps.
- **A C++ type behind another name:** `using Real = double; const Real TOP = 2` gives a whole number. An alias inside one `if` block counts in the other block too, and `std::conditional_t` gives the first type in it, so a topic can get the wrong message type.
- **A controller that a later command switches off** (`switch_controllers`, `set_controller_state ... inactive`) keeps its role. A gap names the command.
- **Two classes in one file that both use a pointer of the same name** (`node_->`) count as one node, so a setting of the one answers for the other.
- **Settings that the code puts into `parameter_overrides`** through `emplace_back` or a vector are not seen, and the value of the code is stated.
- **A parameter file on the robot that ends with the package and the whole way to a file in it** (`/etc/own/config/own.yaml`) is taken for that file.
- **`SetParameter` for all nodes** counts only when the sandbox expanded the launch file. Without it the setting of the code is shown.
- **A MAVROS denylist with a broad pattern** (`*log*`, `*_position_*`) can take away a role whose plugin it does not stop.

Two public repositories cannot be read at all, because the secret filter cannot make a clean copy of them: `mjbots/moteus` and `upkie/upkie`. The run ends with that reason.

## What nobody has tried

- **Launch files against the running robot.** Those of public robots were expanded in the sandbox, in WSL. Whether a robot really starts the nodes that come out of it was never compared with one.
- **The real campus models on most robots.** They were asked about seven public repositories by hand on 2027-01-02, and 107 values became facts, 100 of them in one repository. All were compared with the code, and none was wrong. Every test of a model call uses the pretend campus, and the scores are measured without a model. The search by meaning and the question to a person when two models read two values never came up with a real model. A run asks the models only when the service has its slots, its key and the repository on the public list, and no such list exists yet.
- **An approved library.** All bricks and modules are drafts. No run of the service has used an approved one; until a person approves them it reads no rover or arm, and it refuses a package that was made with drafts.
- **A real drone's parameter export.** The PX4 rules and bricks were tried with a made-up export and with all 955 settings of PX4 1.18.0 in simulation, read over MAVLink (`tests/drone/`). Of those 955, 934 became typed values, 17 are names that PX4 makes while it is built and stand as open questions, and 4 (`COM_ARM_AUTH_...`) were hidden by the secret filter and are gaps of the facts; the package counts them and names the first. Any other setting that the filter hides blocks all motion, because its value may forbid it.
- **A real robot.** Nothing was sent to one, and no result here is a measurement on one.
- **The Hive desktop.** Everything was measured in WSL.
- **The systemd unit file.** `systemd-analyze verify` passed. Its type and watchdog ran in a temporary user unit in WSL, and the sandbox runs from inside a user service there. The `MemoryMax` lines passed `systemd-analyze --user verify`. The file itself, with the keys, has not run.
