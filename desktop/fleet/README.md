# Fleet status

Tells the app how every robot is doing. It only reads, it never commands a robot.

- Who: Nico P., [Fleet status service](https://bhavya007-17.github.io/project-hive/#tasks/s2)
- Flowchart: [Hive app](https://bhavya007-17.github.io/project-hive/#software/app.fleet-service)
- Test: `uv run pytest desktop/fleet`, with pretend robots
- Address: `127.0.0.1:8787`, `/api/fleet` and `/api/fleet/events`
- Formats: `fleet_status` and `gateway_state` in [contracts/gateway](../../contracts/gateway)
