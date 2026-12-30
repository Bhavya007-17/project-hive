# Shared formats

How Hive's programs write to each other: every message, file, topic and web address.

| Folder | Formats for |
| --- | --- |
| [executive](executive) | Goals, plans, tasks and their proof |
| [perception](perception) | What the robots saw, and questions about it |
| [gateway](gateway) | State and stops of a robot, its topics, the fleet status |
| [package](package) | The description of a robot: sensors, skills, limits |
| [onboarding](onboarding) | Tests and approval of a new robot |
| [mission](mission) | One whole mission, message by message |
| [ros](ros) | The ROS 2 package `hive_interfaces` |

- Flowchart: [Shared formats](https://bhavya007-17.github.io/project-hive/#software/pages)
- Test: `npm ci --prefix tools` once, then `node tools/check-contracts.mjs`. It ends with `0 errors`
- Start with the `examples/` in a folder. The ones in `examples/bad/` must be refused
- Names, units, frames and the check in your code: [docs/formats.md](../docs/formats.md)

A format is wrong or something is missing? [Open an issue](https://github.com/Bhavya007-17/project-hive/issues/new?template=format-change.md), then both sides change together.
