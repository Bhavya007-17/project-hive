# Composer and Onboarding

Reads the code of a new robot, then tests the robot before it joins.

- Who: Aarya G., [Read a robot's code](https://bhavya007-17.github.io/project-hive/#tasks/s3)
- Flowchart: [Composer](https://bhavya007-17.github.io/project-hive/#software/composer), [Onboarding](https://bhavya007-17.github.io/project-hive/#software/onboard)
- Test: `uv run pytest desktop/composer`
- Address: `127.0.0.1:8789`
- Formats: [contracts/onboarding](../../contracts/onboarding), [contracts/package](../../contracts/package)

Rules:

- Every fact names the file and the line it came from. What the code doesn't show goes into the gap report
- It never makes up a skill, and a robot that looks like a known one doesn't get its skills
- A person approves the result before the robot goes live
- The robot's code is untrusted. Read it, never run it outside the sandbox, and remove secrets before you store anything
