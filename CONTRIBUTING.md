# How we work

I'm Bhavya. I lead Project Hive and assign the tasks.

Your whole task is on [your page of the website](https://bhavya007-17.github.io/project-hive/#tasks): what to build, the links, the sizes, and when you're done. Check off your steps there. All done or stuck? Message me on Discord.

**You only need GitHub if you write code.** Drawings stay in the Fusion project HIVE, and part lists go to me on Discord.

## Writing code

1. Set up your laptop: [Setup page](https://bhavya007-17.github.io/project-hive/#setup).
2. Make a branch: `task/<task id>-<short name>`, for example `task/s1-ground-bridge`.
3. Stick to the folder of your task, so nobody gets in anyone's way.
4. Push early and open a draft pull request, so everyone can see where you are.
5. Done? Mark the pull request as ready and tell me on Discord. Adam E. looks at it first, then I merge it.

A few rules for the code:

- The shared pages in [`contracts/`](contracts/) are the interface between the parts. If a page is wrong or something is missing, tell me. Don't work around it.
- Units are SI: meters, radians, seconds. Names carry the unit, for example `speed_mps`.
- Tests live next to the code. Every pull request runs them, and we don't merge while a check is red. For Python, run `uv run ruff check .` too, the pull request checks that as well.
- Python 3.12 with `uv`, ROS 2 Jazzy, TypeScript or JavaScript with Node 24, PlatformIO for firmware.
- See how the folder next to yours does it before you come up with something new.
- Only use code that's free to use. Put its name, link, version and license in the README of your folder. Copied code in here also goes into [`NOTICE`](NOTICE).
- Commit messages are `type: description`, for example `feat: stop the wheels when commands stop`. The types are feat, fix, refactor, docs, test, chore, perf and ci.

## Who to ask

| Your group | Ask |
|---|---|
| Mechanical | John and Clark |
| Electrical | Adam W. and Anna |
| Software | Adam E. |

Stuck for more than an hour? Ask on Discord: what you tried, what you expected, what happened. If that doesn't help, ask me.

## AI helpers

Go for it. It's still your work though: read every line, run the tests yourself, and know how it works. Let the helper read [`AGENTS.md`](AGENTS.md) first.

## Safety

- Nobody moves a real robot or flashes a real board without someone next to it who knows that robot.
- Never put keys, passwords, network names or private data in the repository.
- The repository and the website only show a first name and an initial. No last names and no email addresses.
