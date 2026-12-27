# Shared formats: notes for every block

The website shows the flowchart, what to do and what is pending: https://bhavya007-17.github.io/project-hive/#software/pages. This page keeps the details: how a block works, its rules, its numbers and what happens when it fails.

How sure a number is: **checked** (read in a data sheet or in the CAD), **worked out** (it follows from checked numbers), **guess** (replace it as soon as somebody knows better), **measure it** (nobody knows it yet).

## Formats

### Message formats

Before anybody writes a program, the pages say what it receives and what it sends: 77 message formats, 103 closed word lists, 66 web addresses and 115 ROS topics. A program that gets a wrong message refuses it, says why and writes it down.

**Where it runs:** In the repository under contracts.

**It is done when:** `node tools/check-contracts.mjs` ends with 0 errors and `uv run pytest` passes.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [JSON Schema](https://github.com/json-schema-org/json-schema-spec) | The language the formats are written in |  | BSD-3-Clause or AFL-3.0 |  |  |
| [Ajv](https://github.com/ajv-validator/ajv) | Checks every example against its format | 8.20.0 | MIT |  |  |
| [jsonschema](https://github.com/python-jsonschema/jsonschema) | Checks the messages inside the Python programs | 4.26.0 | MIT | CPU | We write the schema and one YAML card per filter. |

## Example mission

### One whole mission as messages

The file lets you build one program without the others: feed it the messages it would get and compare what it answers. The failure cases are the ones the design must survive, such as a lost Wi-Fi link, a failed grip or a person in the way.

**Where it runs:** In the repository under contracts/mission.

**It is done when:** All messages of the mission and of the 13 cases pass the checks of the message formats.

## Robot messages

### ROS 2 messages of Hive

Programs that talk over ROS 2 use these message types. The package builds with the normal ROS 2 tools and holds no code.

**Where it runs:** In the repository under contracts/ros.

**It is done when:** `tools/test-ros.sh hive_interfaces` builds the package and ends with 0 errors.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [ROS 2 Jazzy](https://github.com/ros2/ros2) | Builds the messages and carries them | Jazzy | Apache-2.0 |  |  |
