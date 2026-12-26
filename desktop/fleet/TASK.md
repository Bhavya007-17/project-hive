# Fleet status service

Write the small web service that tells the app how every robot is doing.

Bhavya assigned this to Nico P. The same page with check boxes is on the website: https://bhavya007-17.github.io/project-hive/#tasks/s2

## Steps

1. **Read the format:** Read `gateway_state` (comes in) and `fleet_status` (goes out) in `contracts/gateway`.
   - Do steps 1 and 5 of the setup guide
   - Your package `hive_fleet` is there with a first test. Check that `uv run pytest desktop/fleet` passes
2. **Fake robots:** Write stand-ins that play the examples, for the tests.
   - They play the messages of a gateway, the bridge to one robot
   - They can go silent, start again or send nonsense
3. **Collect:** Read the state of each robot and keep the newest one.
   - Build the fleet page from it
   - Every value says where it came from and when it was seen
4. **Live stream:** Send every change to the browser right away.
   - One address gives the whole page, a second one streams every change
   - Test a browser that connects again, and a request from some other website
5. **Lost robots:** Show when a robot goes silent and when it's back.
   - An old value keeps its old `seen_at`, so the app can show that it's old
   - A robot without a gateway stays in the list with link `unknown`, as in `fleet_status--gateway-down.json`
   - A message that breaks its format is refused and logged
   - Write the README with the start command and one example of an answer

## What I need from you

- The service with its tests
- A README that says how to start it

## Links

- [FastAPI](https://github.com/fastapi/fastapi)
- [Status format](../../contracts/gateway/fleet_status.schema.json)
- [Example messages](../../contracts/gateway/examples)
- [Setup guide](../../docs/setup.md)
- [How to get your stuff on GitHub](../../CONTRIBUTING.md)

## Numbers

| What | Value |
| --- | --- |
| Own address | 127.0.0.1:8787, `GET /api/fleet` and `GET /api/fleet/events` |
| Gateways | 127.0.0.1:8811 rover, 8812 mule, 8813 drone, each at `/v1/feed` |
| They send | once a second and at every change |
| You send | the same: every event is called `fleet` and carries the whole page |
| Old | a value that nobody confirmed for 3 s |
| Battery | the voltage as a plain number, without a color or a percentage |

## You're done when

- `uv run pytest desktop/fleet` passes in under a minute, without ROS and without a robot
- A change at a fake gateway is in the event stream within 1 s
- When a fake gateway dies, its robot's link shows `unknown` within 3 s, and the others keep going
- Every answer fits the status format, and a request with a foreign Host or Origin header is refused
- A test goes through all your addresses and finds none that can command a robot

## Not part of your task

- Commands to a robot. Stop goes from the app straight to the gateway
- The page in the browser app
- Values that no gateway sends. Leave them out, don't guess them

Stuck? Ask Adam E. first, then me, Bhavya.

This page is made from `site/data/tasks.json`. Change it there, then run `node site/tools/task-pages.mjs`.
