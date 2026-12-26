# The robot's brain

Write the loop that takes one task, asks the AI model for each step, does it, and checks what happened.

Bhavya assigned this to Vivian W. The same page with check boxes is on the website: https://bhavya007-17.github.io/project-hive/#tasks/s6

## Steps

1. **Take a task:** Take a task from the Executive, or turn it down and say why.
   - Do steps 1 and 5 of the setup guide
   - Your package `hive_agent` is there with a first test. Check that `uv run pytest desktop/agent` passes
   - Read `goal`, `status`, `heartbeat` and `evidence` in `contracts/executive/`. Follow the rover in the example mission
   - Write every step into a journal before you do it, so nothing gets lost if the program dies
2. **The loop:** Look, ask the model, check the answer, do one step, look again.
   - Get fresh facts before every question
   - A script plays the model and another one plays the robot. No key needed
3. **Report:** Tell the Executive about every step as it happens.
   - It's a stream of numbered events, with a heartbeat
   - Build the `/v1/attempts` addresses from `contracts/executive/routes.json`: take, show, list and cancel a task
4. **Silent model:** Ask once more, then hold still and say so.
   - After 90 s, report the step as slow. After 3 minutes, cancel the call
   - Ask the second time with fresh facts
   - Two calls never run at the same time
5. **Planted faults:** Break things on purpose and check that each one ends with its own reason.
   - A grip that closes empty, a lost link, sensor data that is too old, a stop
   - A wrong answer from the model
   - Write the README: how to start it, how to script a model and a robot

## What I need from you

- The program with its tests
- A README that says how to start it

## Links

- [Pydantic AI](https://github.com/pydantic/pydantic-ai)
- [One whole mission as messages](../../contracts/mission/mission.jsonl)
- [Setup guide](../../docs/setup.md)
- [How to get your stuff on GitHub](../../CONTRIBUTING.md)

## Numbers

| What | Value |
| --- | --- |
| Addresses | 127.0.0.1:8801 rover, 8802 mule, 8803 drone |
| Heartbeat | once a second. Missing for 3 s, the robot counts as silent and the mission is suspended |
| Model | slow after 90 s, silent after 3 minutes, one repeat |
| One answer | exactly one step from the list of allowed steps. Free text doesn't count |
| One task at a time | a second one is refused with the reason `busy` |
| Cancel | answered within 1 s |

## You're done when

- `uv run pytest desktop/agent` passes without a key, a robot or a network
- In the example mission the rover's agent sends the same kinds of messages in the same order
- Every planted fault ends with the right `reason_code` from `contracts/executive/lists.json`, never free text
- The same task sent twice runs once
- Kill it mid-step and start it again: it keeps still and says it doesn't know how the step ended

## Not part of your task

- A real model, or a prompt for it
- Real driving, flying and gripping
- The Executive on the other side. The example mission plays it

Stuck? Ask Adam E. first, then me, Bhavya.

This page is made from `site/data/tasks.json`. Change it there, then run `node site/tools/task-pages.mjs`.
