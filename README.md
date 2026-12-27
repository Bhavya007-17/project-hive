# Project Hive

Hive makes different kinds of robots work as one team. Each robot gets its own brain, an agent that knows that body. The robots share what they sense. One goal from a person becomes coordinated work across the whole fleet.

The example it's built around: a red box is hidden among gray boxes that look the same. The drone is the only robot that sees color, but it can't lift. The rover can lift, but it sees only gray. The mule carries. Together they deliver the red box. Alone, none of them can.

Hive is a project of CRO Labs, a student club at Virginia Tech.

**Everything about the project is on its website: https://bhavya007-17.github.io/project-hive/**
You'll find each robot with its parts and screw holes, the supplies, the whole software as one flowchart, and everyone's tasks.

## Where things live

| Folder | What is in it |
|---|---|
| [`contracts/`](contracts/) | The shared pages: every message, topic, web address and closed list that Hive's programs use with each other |
| [`hardware/`](hardware/) | Final CAD exports and drawings of each robot, and the shared supplies. We draw in the Fusion project HIVE |
| [`firmware/`](firmware/) | Code for the small controllers: wheels and gimbal |
| [`robots/`](robots/) | What runs on each robot's own computer: settings, launch files, robot models |
| [`desktop/`](desktop/) | What runs on the team's Linux desktop: Executive, app, agents, shared perception, Composer, gateways |
| [`sim/`](sim/) | The simulation twin: the arena and the three robots in Gazebo |
| [`site/`](site/) | The website, with everyone's tasks and the long notes behind them |
| [`docs/`](docs/) | What version 1 does and doesn't do |
| [`tools/`](tools/) | Small scripts that check the repository |

A robot's own software never contains Hive code. It's the stack a bought robot of its kind would come with. Hive runs on the desktop and talks to the robots over Wi-Fi.

## Start here

1. Find your name on the [Tasks page](https://bhavya007-17.github.io/project-hive/#tasks). Your whole task is there.
2. Writing code? Set up your laptop with the [Setup page](https://bhavya007-17.github.io/project-hive/#setup) and read [`CONTRIBUTING.md`](CONTRIBUTING.md).
3. Using an AI helper? Let it read [`AGENTS.md`](AGENTS.md) first.

## Version 1

Version 1 is the real drone, rover and mule delivering the red box to a taped home base from one typed goal. The target is May 8, 2027. What it does and doesn't do is in [`docs/version-1.md`](docs/version-1.md).

## License

Hive's own code and drawings are under the [Apache License 2.0](LICENSE). Parts made by others keep their own licenses; they are listed in [`NOTICE`](NOTICE) and in [`site/notes/software/`](site/notes/software/).
