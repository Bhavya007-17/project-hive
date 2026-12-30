# Executive

The one place that plans and assigns fleet work. It turns a goal into a plan, checks the plan against what the robots can do right now, hands out the tasks one after the other, and recovers when one fails. It also holds the Models service: which AI model does which job.

It runs on the team's Linux desktop, on 127.0.0.1:8788. Its messages and web addresses are fixed in [`../../contracts/executive/`](../../contracts/executive/), with good and bad examples.

**Status.** Built and tested without robots, on 26 December 2026. It has never talked to a real robot. It grew out of the team's earlier version and is made public only after everyone who wrote part of that version has agreed to the Apache-2.0 license.

## How it is built

- Every input is one event in one queue. One engine handles one event at a time, writes the mission log first and acts second. The state of the mission is a fold over the log.
- Code that decides is pure: data in, data out. The clock and the ids come in as arguments, so tests never sleep.
- Agents, robot cards, the gateways, shared perception and the models each sit behind one small interface in `hive_exec/ports.py`. Each has one real class and one fake in `hive_exec/testing/`.
- Messages are plain dicts, checked with `hive_common.pages.check`. No number is written into the code without a name and a source: the limits of the robots are margins (`hive.margins/v1`), the rest is in `hive_exec/rules.py`.
- No fallbacks. When something is missing, the mission suspends and says why.

## Where things are

All in `hive_exec/`.

| Files | What they do |
|---|---|
| `main`, `settings`, `margins`, `rules` | the start, the settings, the signed limits and every other number |
| `engine`, `events`, `flow`, `fold`, `log` | the one queue, what comes next, the state and its log |
| `intake`, `planner`, `prompt`, `draft` | the goal, the question to the planner model and its answer |
| `validate`, `shapes`, `compile`, `choose`, `cards` | checking a plan, and choosing a robot for each task |
| `dispatch`, `leases`, `aside`, `resend` | sending goals, and the rights to move |
| `proof`, `predicates`, `arena`, `poses`, `worldq` | proving a step with fresh sensor data |
| `track`, `recovery`, `repair`, `handups`, `envelope` | what went wrong, and what follows from it |
| `suspend`, `resume`, `restart`, `persons`, `ending` | stopping, going on, the steps done by hand and the end |
| `slots`, `http/`, `view`, `links/` | the Models page, the web addresses, and the links to all other programs |
| `testing/` | fakes, and a player for the mission script in `contracts/mission/`: tests only |

## Settings

| Variable | Meaning | Default |
|---|---|---|
| `HIVE_MISSIONS` | Folder with one folder for each mission | `/var/hive/missions` |
| `HIVE_MARGINS` | The signed margins file | `/var/hive/margins.json` |
| `HIVE_SLOTS` | The file of model slots | `/var/hive/model-slots.json` |
| `HIVE_EXEC_PORT` | Port on 127.0.0.1 | `8788` |
| `HIVE_CONTRACTS` | The contracts folder | `contracts/` of the repository |
| `CREDENTIALS_DIRECTORY` | Set by systemd; holds the key files | none |

The HokieAI address stands in `~/.config/hive/hokieai.json` as `{"endpoint": "https://..."}`, never in the repository. It is the Endpoint URL as HokieAI shows it, without a path; Hive adds `/openai/v1` itself. At the start the Executive asks each service for its model list, which costs nothing: a 403 that names the VT Campus VPN means the VPN is off, any other refusal with words that the key is wrong or switched off. HokieAI answers 403 without a word to a good key, so there the first question shows whether the key works.

The service refuses to start (exit code 78) without the contracts folder, a valid margins file with every margin of `hive_exec/margins.py`, a missions folder it can write, and the ROS 2 libraries `rclpy`, `hive_interfaces` and `rosbag2_interfaces`, which it loads to see that they work. It also refuses when another Executive already works in the same missions folder. When its port is taken, it ends with exit code 1, and systemd tries again.

## Start it on the Hive desktop

The repository lies in `~/hive` on Ubuntu 24.04 with ROS 2 Jazzy.

1. `sudo mkdir -p /var/hive/missions && sudo chown -R "$USER" /var/hive`
2. `cd ~/hive && source /opt/ros/jazzy/setup.bash && colcon build --base-paths contracts/ros`
3. `uv sync --all-packages --no-dev --python /usr/bin/python3`
4. Put the key of each model service into `~/.config/hive/arc.env` and `~/.config/hive/hokieai.env`, one line each, and run `chmod 600` on both. Write the HokieAI address into `~/.config/hive/hokieai.json`. For a service without a key, remove its `LoadCredential` line from the unit.
5. `source install/setup.bash && .venv/bin/python -m hive_exec.main --write-margins "<your name>"` writes the first margins file.
6. `systemctl --user link ~/hive/desktop/executive/systemd/hive-executive.service`, then `systemctl --user enable --now hive-executive`. With `sudo loginctl enable-linger "$USER"` it also starts when nobody is logged in.

Tried on 26 December 2026 with ROS 2 Jazzy in Ubuntu 24.04 (WSL) and other folders: ready after 3 seconds, started again after a hang and after a kill, and not started again when the margins file was missing (exit code 78).

Do this first on the desktop: start `ros2 run demo_nodes_cpp talker` and `ros2 run demo_nodes_cpp listener` with the three ROS 2 values of the unit, and see that they find each other. In WSL with mirrored networking they do not find each other with `LOCALHOST`.

## Test

```
uv sync --all-packages
uv run pytest desktop/executive
```

It takes about a minute and a half. `tests/test_player_mission.py` plays the whole mission of `contracts/mission/`, and `tests/test_player_cases.py` 13 cases in which something goes wrong. Both compare every message that the Executive sends with the script.

A test that needs a network, a key or ROS 2 is marked and skipped by default.
