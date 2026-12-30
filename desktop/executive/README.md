# Executive and Models

Turns your goal into tasks for robots, and picks which AI model does which job.

- Who: Bhavya D., [Models page](https://bhavya007-17.github.io/project-hive/#tasks/s10)
- Flowchart: [Executive](https://bhavya007-17.github.io/project-hive/#software/executive), [Models](https://bhavya007-17.github.io/project-hive/#software/models)
- Test: `uv run pytest desktop/executive`, takes a minute and a half
- Address: `127.0.0.1:8788`
- Formats: [contracts/executive](../../contracts/executive)
- Built and tested without robots so far

Rules:

- One queue, one engine. It writes the mission log first, then acts
- Code that decides gets everything as arguments, also the time. So no test has to wait
- Other programs sit behind the interfaces in `hive_exec/ports.py`. Their fakes are in `hive_exec/testing/`
- No number without a name: robot limits are margins, the rest is in `hive_exec/rules.py`
- Something is missing? The mission stops and says why

<details>
<summary>Which file does what</summary>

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

</details>

<details>
<summary>Settings</summary>

| Variable | Meaning | Default |
|---|---|---|
| `HIVE_MISSIONS` | Folder with one folder for each mission | `/var/hive/missions` |
| `HIVE_MARGINS` | The signed margins file | `/var/hive/margins.json` |
| `HIVE_SLOTS` | The file of model slots. The newest test of each model is kept beside it, in `model-slots-checks.json` | `/var/hive/model-slots.json` |
| `HIVE_EXEC_PORT` | Port on 127.0.0.1 | `8788` |
| `HIVE_CONTRACTS` | The contracts folder | `contracts/` of the repository |
| `CREDENTIALS_DIRECTORY` | Set by systemd; holds the key files | none |

The HokieAI address stands in `~/.config/hive/hokieai.json` as `{"endpoint": "https://..."}`, never in the repository. It is the Endpoint URL as HokieAI shows it, without a path; Hive adds `/openai/v1` itself. At the start the Executive asks each service for its model list, which costs nothing: a 403 that names the VT Campus VPN means the VPN is off, any other refusal with words that the key is wrong or switched off. HokieAI answers 403 without a word to a good key, so there the first question shows whether the key works.

The service refuses to start (exit code 78) without the contracts folder, a valid margins file with every margin of `hive_exec/margins.py`, a missions folder it can write, and the ROS 2 libraries `rclpy`, `hive_interfaces` and `rosbag2_interfaces`, which it loads to see that they work. It also refuses when another Executive already works in the same missions folder. When its port is taken, it ends with exit code 1, and systemd tries again.

</details>

<details>
<summary>Start it on the Hive computer</summary>

The repository lies in `~/hive` on Ubuntu 24.04 with ROS 2 Jazzy.

1. `sudo mkdir -p /var/hive/missions && sudo chown -R "$USER" /var/hive`
2. `cd ~/hive && source /opt/ros/jazzy/setup.bash && colcon build --base-paths contracts/ros`
3. `uv sync --all-packages --no-dev --python /usr/bin/python3`
4. Put the key of each model service into `~/.config/hive/arc.env` and `~/.config/hive/hokieai.env`, one line each, and run `chmod 600` on both. Write the HokieAI address into `~/.config/hive/hokieai.json`. For a service without a key, remove its `LoadCredential` line from the unit.
5. `source install/setup.bash && .venv/bin/python -m hive_exec.main --write-margins "<your name>"` writes the first margins file.
6. `systemctl --user link ~/hive/desktop/executive/systemd/hive-executive.service`, then `systemctl --user enable --now hive-executive`. With `sudo loginctl enable-linger "$USER"` it also starts when nobody is logged in.

Tried on 26 December 2026 with ROS 2 Jazzy in Ubuntu 24.04 (WSL) and other folders: ready after 3 seconds, started again after a hang and after a kill, and not started again when the margins file was missing (exit code 78).

Do this first on the desktop: start `ros2 run demo_nodes_cpp talker` and `ros2 run demo_nodes_cpp listener` with the three ROS 2 values of the unit, and see that they find each other. In WSL with mirrored networking they do not find each other with `LOCALHOST`.

</details>
