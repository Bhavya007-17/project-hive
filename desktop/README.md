# Desktop

The programs on the Hive computer.

| Folder | On the flowchart | What it does |
| --- | --- | --- |
| [app](app) | [Hive app](https://bhavya007-17.github.io/project-hive/#software/app) | The page in the browser |
| [fleet](fleet) | [Hive app](https://bhavya007-17.github.io/project-hive/#software/app) | Tells the app how every robot is doing |
| [executive](executive) | [Executive](https://bhavya007-17.github.io/project-hive/#software/executive), [Models](https://bhavya007-17.github.io/project-hive/#software/models) | Turns the goal into tasks, picks the AI models |
| [evals](evals) | [Models](https://bhavya007-17.github.io/project-hive/#software/models) | Tests which AI model plans best |
| [agent](agent) | [Robot agents](https://bhavya007-17.github.io/project-hive/#software/agent) | One brain for each robot |
| [perception](perception) | [Shared perception](https://bhavya007-17.github.io/project-hive/#software/perception) | One map of what all robots see |
| [composer](composer) | [Composer](https://bhavya007-17.github.io/project-hive/#software/composer), [Onboarding](https://bhavya007-17.github.io/project-hive/#software/onboard) | Reads the code of a new robot and tests it |
| [gateway](gateway) | [Network and gateways](https://bhavya007-17.github.io/project-hive/#software/network), [Safety](https://bhavya007-17.github.io/project-hive/#software/safety) | The only door to the robots |
| [network](network) | [Network and gateways](https://bhavya007-17.github.io/project-hive/#software/network) | Settings for Wi-Fi and clocks |
| [common](common) | [Shared formats](https://bhavya007-17.github.io/project-hive/#software/pages) | Checks every message, all programs use it |

For every program:

- Listen on `127.0.0.1` only
- Check each message you get: `hive_common.pages.check(message)`
- Something has to survive a restart? Write it to a file or SQLite first, then act
- New library? Put it with its exact version into the `pyproject.toml` of your folder and commit `uv.lock` too. Conflict in `uv.lock`? Take the one from `main`, then run `uv lock`

Test one folder with `uv run pytest desktop/agent`, a ROS 2 package with `tools/test-ros.sh <package>`.
