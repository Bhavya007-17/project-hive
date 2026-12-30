# Robot agents

One brain for each robot. It decides every step of a task and checks what really happened.

- Who: Vivian W., [The robot's brain](https://bhavya007-17.github.io/project-hive/#tasks/s6)
- Flowchart: [Robot agents](https://bhavya007-17.github.io/project-hive/#software/agent)
- Test: `uv run pytest desktop/agent`, no robot and no key needed
- Address: `127.0.0.1:8801` rover, `8802` mule, `8803` drone
- Formats: [contracts/executive](../../contracts/executive)

Rules:

- Look at fresh sensor data after every step. A sent command is not a result
- No answer from the AI model for three minutes? The robot holds
- A failed task names its reason with a code from [lists.json](../../contracts/executive/lists.json)
- Keep the question and the answer of every model call
