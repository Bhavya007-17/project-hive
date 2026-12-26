# Read a robot's code

Write a program that reads a robot's ROS 2 code and lists plain facts about it, each with the file and line it came from.

Bhavya assigned this to Aarya G. The same page with check boxes is on the website: https://bhavya007-17.github.io/project-hive/#tasks/s3

## Steps

1. **Set up:** Get Python running and check that the empty Composer package works.
   - Install Git, uv and Node.js 24, get our repository, then run `uv sync --all-packages`
   - The package `hive_composer` is already in `desktop/composer`, with the libraries listed under Numbers
   - Run `uv run pytest desktop/composer`. It has to pass before you start
   - Open the intake example in the links. That's what your program gets as input
2. **Freeze a copy:** Take a robot's code at one exact commit and give every file a hash.
   - Read a request in our intake format: robot id, files, commit, and what's not provided
   - Clone with `core.autocrlf=false`. Otherwise Windows changes the line endings and every hash is different
   - Save id, kind, path, commit and SHA-256 for every file, then make the copy read-only
   - List every missing or unreadable file as a gap. For a drone, also save the firmware version
   - Skip links that point outside the copy, and never run anything from it
3. **Packages, settings, body:** Read the package files, the settings and the body files with plain parsers.
   - From `package.xml` take the name, version and dependencies
   - From the YAML files take every setting with its full name, value and line
   - From the URDF take links, joints and limits. The source also needs `ref`, the path of the element
   - `lxml` gives you the line. If a tag runs over several lines, it names the last one, so search back
   - Keep `${prefix}` in a name exactly as written and put that name on the unclear list
4. **C++ and Python:** Find topics, services, actions and parameters in the source code.
   - Let `tree-sitter` parse each file, then look for calls like `create_publisher` and `declare_parameter`
   - Save the name, message type, direction, file and lines of each one
   - Python code only says `Twist`. The import lines tell you which package it's from
   - Read `declare_parameters` too. It declares a whole list in one call
   - If the name is a variable, put it on the unclear list. Never guess it
5. **Launch files:** Read which programs a launch file starts, without running it.
   - Launch files in Python are code too, so `tree-sitter` can read them as text
   - Take the package, program, node name, settings and renamed topics of every `Node`
   - Put anything behind an `if` or a launch argument on the unclear list
6. **One facts file:** Write everything into one `facts.json` and check every quote.
   - Use five lists: packages, facts, launch nodes, unclear and gaps (missing or unreadable files)
   - Give each fact the id, kind, value, unit, status and sources from our package format
   - An id is lower case and ends in its kind, like `cmd_vel.topic`
   - Open the cited file again and check that the quote really stands on those lines
   - Sort the lists, so the same code always gives the same file
7. **Three real robots:** Run it on three open robots and compare with the counts we made.
   - Write a small script that fetches the three commits. Don't put their code in our repository
   - Test the counts and names listed under Numbers
   - Write tiny test files of your own too, so the basic tests run without internet
   - Write a README with the one command and a short example of the output

## What I need from you

- One command that turns a robot's code into `facts.json`
- A frozen copy of the code with a hash for every file
- A list of what's unclear or missing, with nothing guessed
- Tests on three real robots and a short README

## Links

- [Intake format](../../contracts/onboarding/intake.schema.json)
- [Intake example](../../contracts/onboarding/examples/intake--rover.json)
- [Source format](../../contracts/package/source.schema.json)
- [Package format with the facts](../../contracts/package/package.schema.json)
- [List of fact kinds](../../contracts/package/lists.json)
- [tree-sitter for Python](https://github.com/tree-sitter/py-tree-sitter)
- [AgileX Bunker code](https://github.com/agilexrobotics/bunker_ros2/tree/f24f722b245eb1d2572c47d091fc847d9fd68cf4)
- [NASA JPL rover code](https://github.com/nasa-jpl/osr-rover-code/tree/faa36b94af281d5cadaa15355fb0b9bc9d4709d9)
- [SO-101 arm code](https://github.com/ros-physical-ai/ros2_so_arm/tree/e166df9d51f43b24da9b99047c6c51c306bda74f)
- [Setup guide](../../docs/setup.md)
- [How to get your stuff on GitHub](../../CONTRIBUTING.md)

## Numbers

| What | Value |
| --- | --- |
| Your folder and branch | `desktop/composer`, branch `task/s3-read-code` |
| Parser (MIT) | `tree-sitter` 0.27.0, `tree-sitter-cpp` 0.23.4, `tree-sitter-python` 0.25.0 |
| XML and YAML readers | `lxml` 6.2.1 (BSD-3-Clause), `PyYAML` 6.0.5 (MIT) |
| Safe XML reading | `resolve_entities=False` and `no_network=True` |
| Hash format | `sha256:` and 64 hex digits |
| Kinds of sources you need | `code_line`, `param_file` and `urdf_element` |
| Longest quote | 400 characters, lines counted from 1 |
| Check against our formats | `hive_common.pages.errors(source, "hive.source/v1")` returns an empty list |
| Kinds of facts | 51, in the list `fact_kind`. A new word gets refused |
| Units | SI only: m, rad, s, rad/s, N*m |
| Robot 1: AgileX Bunker, C++ | `f24f722b245eb1d2572c47d091fc847d9fd68cf4`, Apache-2.0 |
| Bunker, all packages | 2 packages, 2 publishers, 1 subscriber, 7 parameters |
| Bunker, speed topic | `/cmd_vel`, type `geometry_msgs/msg/Twist`, `bunker_messenger.hpp` lines 52 to 55 |
| Bunker, unclear | `odom_topic_name_`, a variable, `bunker_messenger.hpp` line 47 |
| Robot 2: NASA JPL rover, Python | `faa36b94af281d5cadaa15355fb0b9bc9d4709d9`, Apache-2.0 |
| JPL rover, `ROS/osr_control` | 9 publishers, 8 subscribers, 1 service client, 45 parameters |
| JPL rover, speed topic | `/cmd_vel`, type `geometry_msgs/msg/Twist`, `rover.py` lines 76 to 77 |
| JPL rover, `osr_launch.py` | 7 nodes. Line 105 renames `/cmd_vel` to `/cmd_vel_intuitive` |
| JPL rover, launch file, unclear | `enable_odometry` and `publish_transform`, launch arguments in lines 77 and 78 |
| JPL rover, `roboclaw_params.yaml` | 6 drive motors, `velocity_timeout` 2.0 s in line 5 |
| Robot 3: SO-101 arm, body file | `e166df9d51f43b24da9b99047c6c51c306bda74f`, BSD-3-Clause |
| SO-101, `so_arm101_macro.xacro` | 6 moving joints, 2 fixed. Skip the 6 joint tags without a type |
| SO-101, first joint | `${prefix}shoulder_pan_joint`, -1.91986 to 1.91986 rad, limits in line 540 |

## You're done when

- `uv run pytest desktop/composer` passes, and the basic tests pass without internet
- All counts and names of the three robots match the numbers above
- Every quote stands on the lines it names. Change one letter and the check fails
- Two runs on the same code give exactly the same `facts.json`
- The Bunker's commented-out `/light_control` isn't in the facts

## Not part of your task

- Running launch files or xacro. A locked sandbox does that later
- AI that reads the unclear parts. That's a later part of the Composer
- Reading PX4 settings in detail. You only save the file and the firmware version
- Deciding what the robot can do. Later parts of the Composer work that out from your facts

Stuck? Ask Adam E. first, then me, Bhavya.

This page is made from `site/data/tasks.json`. Change it there, then run `node site/tools/task-pages.mjs`.
