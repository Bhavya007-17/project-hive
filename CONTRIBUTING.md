# How we work

Your task is on [the website](https://bhavya007-17.github.io/project-hive/#tasks): what to build, the links, the sizes, and when it's done. Check off your steps there. Done or stuck? Message me on Discord.

You only need GitHub for code. Drawings stay in the Fusion project HIVE, and part lists go to me on Discord.

## Writing code

1. Send me your GitHub name on Discord, I'll invite you
2. [Set up your laptop](https://bhavya007-17.github.io/project-hive/#setup). Your task page says which tools you need
3. Make your own branch. Its name is on your task page, for example `task/s4-world`
4. Stick to [your folder](README.md#find-your-folder)
5. Push early and open a draft pull request, so everyone sees where you are
6. Done? Mark it as ready and tell me on Discord. Adam E. looks at it first, then I merge it

## A few rules

- Programs talk to each other in the [shared formats](contracts). One is wrong or missing? Tell me, don't work around it
- Meters, radians, seconds. The unit is part of the name: `speed_mps`
- Tests sit next to the code. We don't merge while a check is red
- Python 3.12 with `uv`, and Node 24 for the app. ROS 2 Jazzy only where your task says so. Run `uv run ruff check .` before you push Python
- Only use code that's free to use, and name it in your pull request with link, version and license. Copied code also goes into [NOTICE](NOTICE)
- Commits look like `feat: stop the wheels when commands stop`. The types are feat, fix, refactor, docs, test, chore, perf and ci
- AI helpers are fine, but it's still your work: read every line and run the tests yourself. Let the helper read [AGENTS.md](AGENTS.md) first

## Safety

- Nobody moves a real robot or flashes a real board without someone next to it who knows that robot
- No keys, passwords, network names, last names or email addresses in here. Everyone can read this

## Who to ask

- Mechanical: John and Clark
- Electrical: Adam W. and Anna
- Software: Adam E.

Stuck for more than an hour? Ask on Discord: what you tried, what you expected, what happened.
