# Desktop

What runs on Hive's Linux desktop. This is Hive itself.

| Folder | What it does | Language |
|---|---|---|
| [`common/`](common/) | Checks messages against the shared pages. Every Python part uses it | Python |
| [`executive/`](executive/) | Plans, assigns, tracks and recovers | Python |
| [`app/`](app/) | The browser app | JavaScript, React |
| [`agent/`](agent/) | The robot's brain, one process per robot | Python |
| [`gateway/`](gateway/) | The only way to a robot: limits, stop and latch | C++ for the rover and the mule, Python for the drone |
| [`perception/`](perception/) | One picture of the world, and the filters that feed it | Python |
| [`composer/`](composer/) | Turns a robot's code into its description | Python |
| [`fleet/`](fleet/) | One line of state per robot for the app | Python |
| [`network/`](network/) | Clock, Fast DDS and access point settings | settings files |
| [`evals/`](evals/) | Test sets that score the AI models | Python |

## Rules

- Every program listens on 127.0.0.1 only. The one front door is Caddy, its settings are in [`app/deploy/`](app/deploy/).
- Messages, topics and web addresses are in [`../contracts/`](../contracts/). Check each message you receive with `hive_common.pages`.
- Python parts are members of the uv workspace. The folders of the first tasks are in it already, with their libraries. A new library goes into the `pyproject.toml` of your folder with its exact version, and its license into the README. Commit the changed `uv.lock` with it. If that file has a conflict, take the one from `main` and run `uv lock`.
- State that must survive a restart goes into a log or SQLite. Log first, then act.

## Test

`uv run pytest desktop/<folder>` for Python. `tools/test-ros.sh <package>` for ROS 2 packages.
