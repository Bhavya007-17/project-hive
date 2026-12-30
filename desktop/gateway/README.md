# Gateways

The only door to the robots. One program for each robot.

| Folder | For | Who | Address |
| --- | --- | --- | --- |
| [ground](ground) | Rover and mule | [Adam E.](https://bhavya007-17.github.io/project-hive/#tasks/s1) | `127.0.0.1:8811` rover, `8812` mule |
| [drone](drone) | Drone | [Thomas B.](https://bhavya007-17.github.io/project-hive/#tasks/s7) | `127.0.0.1:8813` |

- Flowchart: [Network and gateways](https://bhavya007-17.github.io/project-hive/#software/network), [Safety](https://bhavya007-17.github.io/project-hive/#software/safety)
- Test: `tools/test-ros.sh hive_gateway` for ground, `uv run pytest desktop/gateway/drone` for the drone
- Formats: [contracts/gateway](../../contracts/gateway)

Rules:

- It starts stopped. Nothing moves until a person re-arms the robot
- Only the robot that holds the right to move may move, and only while its agent sends a heartbeat
- The speed cap comes last, so no input gets around it
- Only the topics in [topics.json](../../contracts/gateway/topics.json) cross
- A robot stands still when its own data shows it, not when a stop was sent
