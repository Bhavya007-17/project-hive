# Rules for AI helpers in this repository

Read this before you change anything. People follow the same rules; the long form is in `CONTRIBUTING.md`.

## Before you write
- Read the task: its entry in `site/data/tasks.json` (the website shows the same text), and the README of the folder you work in.
- Read the shared pages your part uses in `contracts/`. They are the interface. Do not invent a message, a topic, a web address, a reason code or a field.
- Check whether an existing open-source part already does the job. `site/notes/software/` names the chosen ones with version and license.
- If something is not written down, say so and ask. Do not guess a number, a pin, a hole size or a limit.

## While you write
- Change only the folder of your task. A change to `contracts/` is its own pull request and needs Bhavya's OK.
- Units are meters, radians, seconds, kilograms, volts and amperes. Names carry the unit: `speed_mps`, `age_s`. Frames and ids are in `contracts/README.md`.
- Check every message you receive against its page (`hive_common.pages`). Refuse a bad message with the first error. Never repair it.
- No battery tracking: no program reads, sends, shows or decides on battery data.
- Build one path. No backup models, no backup services, no silent fallback. When something does not work, say it loudly.
- Never report a result that was not measured. A sent command is not proof that something happened.
- No keys, passwords, network names, e-mail addresses or last names in the repository.
- Keep code small and plain: clear names, short functions, a comment only where the reason is not obvious.

## Before you say it is done
- Run the tests of your folder and paste the command with its last line into the pull request.
- Write tests for real logic. For a bug, write the test that fails first.
- Say what you did not test. "It compiles" is not "it works on the robot".
- Nothing here may move a real robot or flash a real board without a person who knows that robot standing next to it.

## Commits
`type: description`, where type is feat, fix, refactor, docs, test, chore, perf or ci.
