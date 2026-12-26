# How we work

I'm Bhavya. I lead Project Hive and assign the tasks, and this is how I want us to work.

## One task, one branch, one pull request

1. Every task I give you is a GitHub issue with a few steps. Check off a step when it's done; the website shows it a few minutes later.
2. Make a branch: `task/<task id>-<short name>`, for example `task/e1-wheels`.
3. Stick to the folder of your task, so nobody gets in anyone's way.
4. Push early. Open a draft pull request in the first few days, so everyone can see where you are.
5. Got everything under "What I need from you"? Mark the pull request as ready and write `Closes #<issue number>` in its text.
6. The lead of your group looks at it first, then I merge it. That closes the issue, and the website turns the block green.

Stuck for more than an hour? Write a comment in your issue: what you tried, what you expected, what happened. Then ask the lead of your group. If that doesn't help, ask me.

## Who to ask

| Your group | Ask |
|---|---|
| Mechanical | John and Clark |
| Electrical | Adam W. and Anna |
| Software | Adam E. |

The first letter of your task id is your group: m is mechanical, e is electrical, s is software. That goes for every robot, so the drone has no lead of its own.

## Commit messages

`type: description` in plain words, for example `feat: stop the wheels when commands stop`.
The types are feat, fix, refactor, docs, test, chore, perf and ci.

## Code

- The shared pages in [`contracts/`](contracts/) are the interface between the parts. If a page is wrong or something is missing, open an issue called "Page change: …". Don't work around it.
- Units are SI: meters, radians, seconds. Names carry the unit, for example `speed_mps`.
- Tests live next to the code. Every pull request runs them, and we don't merge while a check is red.
- Python 3.12 with `uv`, ROS 2 Jazzy, TypeScript or JavaScript with Node 24, PlatformIO for firmware.
- See how the folder next to yours does it before you come up with something new.

## Drawings and CAD

- The Fusion project is HIVE. Work in your own design file, named after your task, and link other people's parts instead of changing them. That way nobody overwrites anyone.
- Model parts at their real size. The hole patterns are on the website, with the data sheet next to them.
- Put your files in `hardware/<robot>/<your part>/`:
  - the design as `.step`;
  - every printed part as `.3mf` or `.stl`;
  - a drawing as `.pdf` with the sizes that matter;
  - pictures as `.png`;
  - a short `README.md`: what it is, material, print settings, screws and inserts with their number, weight, open questions.
- Keep every file under 25 MB.
- Videos don't go in the repository. Drag them into the text of your pull request: `.mp4`, up to 10 MB.

## Wiring

- Draw schematics in KiCad 10. Put the KiCad files, a `.pdf` and the wire list (`.csv`) in `hardware/<robot>/wiring/`.
- The wire list has one line per wire: from, to, signal, gauge, color, length, connector at both ends, fuse.

## Parts made by others

- Only use code that's free to use. Put its name, link, version and license in the README of your folder.
- If you copy code in here, also add it to [`NOTICE`](NOTICE) and keep its license file.
- Flag every license that limits us: non-commercial, research-only, or copyleft (GPL, LGPL).

## AI helpers

Go for it. It's still your work though: read every line, run the tests yourself, and know how it works. Let the helper read [`AGENTS.md`](AGENTS.md) first.

## Safety

- Nobody moves a real robot or flashes a real board without someone next to it who knows that robot.
- Never put keys, passwords, network names or private data in the repository.

## Names

The repository and the website only show a first name and an initial. No last names and no email addresses.
Want to keep your own Git address private? Use the one GitHub gives you: Settings, Emails, "Keep my email addresses private".
