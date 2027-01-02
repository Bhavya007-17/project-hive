# Project Hive

A drone, a rover and a mule team up to bring one red box home. Only the drone sees color, only the rover can grab, only the mule carries. We build them at CRO Labs, a student club at Virginia Tech.

- [Website](https://bhavya007-17.github.io/project-hive/): robots, parts, tasks and news
- [Your task](https://bhavya007-17.github.io/project-hive/#tasks)
- [Set up your laptop](https://bhavya007-17.github.io/project-hive/#setup)
- [How we work](CONTRIBUTING.md)

## The software

[![Flowchart of the software: you type one goal in the Hive app, the Executive turns it into tasks, and one agent for each robot carries them out](https://bhavya007-17.github.io/project-hive/flowchart.svg)](https://bhavya007-17.github.io/project-hive/#software)

One small square is one piece of the software: green is done, orange is assigned, red is left. The names show who's on it. Click the picture to look inside.

## Find your folder

| Who | Task | Folder | On the flowchart |
| --- | --- | --- | --- |
| Adam E. | [Bridge to the ground robots](https://bhavya007-17.github.io/project-hive/#tasks/s1) | [desktop/gateway/ground](desktop/gateway/ground) | [Network and gateways](https://bhavya007-17.github.io/project-hive/#software/network) |
| Nico P. | [Fleet status service](https://bhavya007-17.github.io/project-hive/#tasks/s2) | [desktop/fleet](desktop/fleet) | [Hive app](https://bhavya007-17.github.io/project-hive/#software/app) |
| Aarya G. | [Check the bricks and skills](https://bhavya007-17.github.io/project-hive/#tasks/s3) | [desktop/composer](desktop/composer) | [Composer](https://bhavya007-17.github.io/project-hive/#software/composer) |
| Allison Z. | [Memory of what the robots saw](https://bhavya007-17.github.io/project-hive/#tasks/s4) | [desktop/perception/world](desktop/perception/world) | [Shared perception](https://bhavya007-17.github.io/project-hive/#software/perception) |
| Vivian W. | [The robot's brain](https://bhavya007-17.github.io/project-hive/#tasks/s6) | [desktop/agent](desktop/agent) | [Robot agents](https://bhavya007-17.github.io/project-hive/#software/agent) |
| Thomas B. | [Bridge to the drone](https://bhavya007-17.github.io/project-hive/#tasks/s7) | [desktop/gateway/drone](desktop/gateway/drone) | [Network and gateways](https://bhavya007-17.github.io/project-hive/#software/network) |
| Aryan P. | [Find the red box](https://bhavya007-17.github.io/project-hive/#tasks/s8) | [desktop/perception/filters](desktop/perception/filters) | [Shared perception](https://bhavya007-17.github.io/project-hive/#software/perception) |
| Shaashwat M. | [Live map](https://bhavya007-17.github.io/project-hive/#tasks/s11) | [desktop/perception/map](desktop/perception/map) | [Shared perception](https://bhavya007-17.github.io/project-hive/#software/perception) |
| Open | [One map for all robots](https://bhavya007-17.github.io/project-hive/#tasks/s12) | [desktop/perception](desktop/perception) | [Shared perception](https://bhavya007-17.github.io/project-hive/#software/perception) |
| Bhavya D. | [Simulations](https://bhavya007-17.github.io/project-hive/#tasks/s9) | [sim](sim) | [Simulation](https://bhavya007-17.github.io/project-hive/#software/twin) |
| Bhavya D. | [Models page](https://bhavya007-17.github.io/project-hive/#tasks/s10) | [desktop/executive](desktop/executive) | [Models](https://bhavya007-17.github.io/project-hive/#software/models) |

Drawing or picking parts? You don't need GitHub, everything is on your task page.

<details>
<summary>What's in every folder</summary>

| Folder | What's in it |
| --- | --- |
| [desktop](desktop) | The programs on the Hive computer |
| [contracts](contracts) | The formats these programs write to each other in |
| [robots](robots) | The robots' own software |
| [firmware](firmware) | Code for the small boards |
| [sim](sim) | The simulated robots |
| [hardware](hardware) | Final drawings and wiring plans |
| [site](site) | The website |
| [docs](docs) | Longer reading |
| [tools](tools) | Scripts for setup and tests |

</details>
