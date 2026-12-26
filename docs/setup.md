# Set up your laptop

Do step 1, then only what your task needs. Every step ends with a quick check that it worked.

| Your task | You need |
|---|---|
| CAD | steps 1 and 2 |
| Wiring | steps 1 and 3 |
| Wheel motors, arm motors, gimbal (e1, e2, e6) and finding parts (e7 to e12) | step 1 |
| Drone settings | steps 1, 3, 5, 6 and 7 |
| Bridge to the drone, simulations | steps 1, 5, 6 and 7 |
| Python or the checks of the shared pages | steps 1 and 5 |
| Bridge to the ground robots and everything else with ROS 2 | steps 1, 5 and 6 |

## 1. Git and the repository

1. Install [Git](https://git-scm.com/downloads) and an editor, for example [VS Code](https://code.visualstudio.com/).
2. Accept the invite to the repository. It's in your GitHub notifications.
3. In a terminal:

```
git clone https://github.com/Bhavya007-17/project-hive.git
cd project-hive
git switch -c task/<task id>-<short name>
```

Never used Git? Do the first two lessons of [Learn Git Branching](https://learngitbranching.js.org/). It takes half an hour.
Only adding drawings? GitHub's website works too: open your folder on your branch, then "Add file", "Upload files".

Check: `git status` names your branch.

## 2. Fusion

1. Open Fusion with the account that got the invite to the HIVE project, and open that project.
2. Make your own design file, named after your task, for example `M5 Gimbal`.
3. Set the units to millimeters.

Check: your file is in the project HIVE and someone else can open it.

## 3. KiCad

Install [KiCad](https://www.kicad.org/download/) 10. Everyone uses version 10, because older ones can't open its files.

Check: KiCad opens and `Help, About` shows version 10.

## 4. PlatformIO for firmware

You only need this step after January 19. Nobody writes firmware before the boards are here.

micro-ROS builds only on Linux and Mac, and the tests on the laptop need a C++ compiler. So on Windows you work inside Ubuntu:

- **Windows:** open PowerShell as administrator and run `wsl --install -d Ubuntu-24.04`. Restart when it asks. Then open "Ubuntu 24.04" from the start menu and do the rest there. Clone the repository into your home folder in Ubuntu, not under `/mnt/c`.
- **Ubuntu and WSL:** `sudo apt install -y git curl cmake g++ python3-pip python3-venv`
- **Mac:** `xcode-select --install`

Then:

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/).
2. `uv tool install platformio`

The first build downloads the compiler and builds micro-ROS. That takes about 10 minutes and 2.5 GB. After that a build takes seconds.

Check: `pio --version` answers.

## 5. Python and Node

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/). It also brings the right Python.
2. Install [Node.js 24](https://nodejs.org/en/download).
3. In the repository:

```
uv sync --all-packages
npm ci --prefix tools
```

Check: `uv run pytest` ends with "passed", and `node tools/check-contracts.mjs` ends with "0 errors".

## 6. ROS 2 Jazzy and Gazebo

ROS 2 Jazzy runs on Ubuntu 24.04. Plan 10 GB of disk space and half an hour.

- **Windows:** open PowerShell as administrator and run `wsl --install -d Ubuntu-24.04`. Restart when it asks. Then open "Ubuntu 24.04" from the start menu. Windows with graphics (RViz, Gazebo) works in WSL 2 without extra steps.
- **Ubuntu 24.04:** use your normal terminal.
- **Mac:** make a virtual machine with Ubuntu 24.04, for example with [UTM](https://mac.getutm.app/). Give it at least 4 cores, 8 GB of memory and 40 GB of disk.

Then, inside Ubuntu, clone the repository into your home folder. In WSL, don't work under `/mnt/c`: builds are much slower there. Then run:

```
tools/setup-ros.sh
```

Check, in a new terminal:

```
tools/test-ros.sh hive_interfaces
```

It should end with "0 errors, 0 failures".

## 7. PX4 and its simulation (only for the drone tasks)

Do step 6 first. Plan 10 GB of disk space and one hour. On a fast laptop the download and the first build took 10 minutes and 3.4 GB; the installer in between comes on top. Work inside Ubuntu, in your home folder and not in the repository:

```
cd ~
git clone --branch v1.18.0 --recursive https://github.com/PX4/PX4-Autopilot.git
bash PX4-Autopilot/Tools/setup/ubuntu.sh --no-nuttx
```

`--no-nuttx` leaves out the compiler for the real flight controller. Nobody loads anything onto it yet.
Restart Ubuntu. In Windows, run `wsl --shutdown` in PowerShell and open Ubuntu again. Then build and start the example drone:

```
cd ~/PX4-Autopilot
make px4_sitl gz_x500_vision
```

- For the task "Simulations" (s9) the last word is `gz_x500_depth`.
- `HEADLESS=1` in front of `make` starts it without a window.
- "unknown target"? Run `make distclean` and try again.
- PX4 only takes off while a ground station is connected. Your own program has to play that station and send its heartbeat once a second. For the check below you switch the rule off.

Check: wait half a minute, then type these lines behind `pxh>`, one at a time:

```
param set NAV_DLL_ACT 0
commander takeoff
commander land
shutdown
```

The drone rises to about 2.5 m and lands again. If the terminal does not come back after `shutdown`, press Ctrl+C.

## When something fails

**Two ROS 2 programs in WSL don't find each other.** Look for `networkingMode=mirrored` in the file `.wslconfig` of your Windows user folder. With that setting, run this in every terminal before you start a program:

```
export ROS_AUTOMATIC_DISCOVERY_RANGE=SYSTEM_DEFAULT FASTDDS_BUILTIN_TRANSPORTS=SHM
```

**Anything else.** Write a comment in your issue with the command, the last 20 lines of its output, and your system. Then [ask someone from your group](../CONTRIBUTING.md#who-to-ask). Someone else will have the same problem.
