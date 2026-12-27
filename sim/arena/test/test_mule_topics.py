"""The mule stands in the room. Its topics have to match contracts/gateway/topics.json in name, type and rate.

As in the launch file for everything, its controllers run in the ROS domain of the Gazebo server, the rest in its own.
"""

import time
from pathlib import Path

from hive_sim_arena.simulation import Simulation
from hive_sim_arena.topic_check import check_topics, rows_of

NAME = "mule_01"
GAZEBO_DOMAIN, MULE_DOMAIN = 97, 98
TOPICS = Path(__file__).resolve().parents[3] / "contracts" / "gateway" / "topics.json"
NO_BOARD = "comes from the wheel board, the simulation has none"
BOARD_ROWS = {
    "hardware/e_stop",
    "hardware/e_stop_trigger",
    "hardware/e_stop_reset",
    "base/state",
    "battery/battery_status",
}
SILENT = {"collision_monitor_state"}  # speaks only when the obstacle stop acts, and the mule stands on a free floor
FRAMES = [f"{NAME}/{part}" for part in ("base_link", "fl_wheel", "fr_wheel", "rl_wheel", "rr_wheel")]


def test_topics_of_the_standing_mule(tmp_path):
    with Simulation(GAZEBO_DOMAIN, tmp_path) as simulation:
        launch = ("ros2", "launch")
        simulation.start(*launch, "hive_sim_arena", "room.launch.py", "gui:=false", f"domain:={GAZEBO_DOMAIN}")
        domains = (f"domain:={MULE_DOMAIN}", f"controller_domain:={GAZEBO_DOMAIN}")
        simulation.start(*launch, "mule_bringup", "mule.launch.py", "sim:=true", *domains)
        end_s = time.monotonic() + 100
        ready = "Configured and activated diff_drive_controller"
        while not any(ready in log.read_text() for log in tmp_path.glob("*.log")):
            assert time.monotonic() < end_s, simulation.logs()
            time.sleep(0.5)
        rows = {row["name"].removeprefix(f"/{NAME}/") for row in rows_of(TOPICS, NAME)}
        skip = dict.fromkeys(BOARD_ROWS & rows, NO_BOARD)  # the battery row goes away with the next list
        names = {"diagnostics": "/diagnostics"}
        results = check_topics(TOPICS, NAME, MULE_DOMAIN, FRAMES, skip=skip, renamed=names)
        states = {name.removeprefix(f"/{NAME}/"): state for name, state, _ in results}
        assert "wrong" not in states.values(), simulation.logs()
        assert {name for name, state in states.items() if state == "silent"} == SILENT
        assert {name for name, state in states.items() if state == "skipped"} == {*skip, "<node>/get_parameters"}
        assert states.keys() == rows
