"""The mule stands in the room. Its topics have to match contracts/gateway/topics.json in name, type and rate.

As in the launch file for everything, its controllers run in the ROS domain of the Gazebo server, the rest in its own.
Not run since the check looks at frames and silence, too.
"""

import time
from pathlib import Path

from hive_sim_arena.simulation import Simulation
from hive_sim_arena.topic_check import check_topics

GAZEBO_DOMAIN, MULE_DOMAIN = 84, 85
TOPICS = Path(__file__).resolve().parents[3] / "contracts" / "gateway" / "topics.json"
NO_BOARD = "comes from the wheel board, the simulation has none"
SKIP = {
    name: NO_BOARD
    for name in (
        "hardware/e_stop",
        "hardware/e_stop_trigger",
        "hardware/e_stop_reset",
        "base/state",
        "battery/battery_status",
    )
}
FRAMES = ["mule_01/base_link", *(f"mule_01/{wheel}_wheel" for wheel in ("fl", "fr", "rl", "rr"))]


def test_topics_of_the_standing_mule(tmp_path):
    with Simulation(GAZEBO_DOMAIN, tmp_path) as sim:
        launch = ("ros2", "launch")
        sim.start(*launch, "hive_sim_arena", "room.launch.py", "gui:=false", f"domain:={GAZEBO_DOMAIN}")
        domains = (f"domain:={MULE_DOMAIN}", f"controller_domain:={GAZEBO_DOMAIN}")
        sim.start(*launch, "mule_bringup", "mule.launch.py", "sim:=true", *domains)
        end = time.monotonic() + 100
        ready = "Configured and activated diff_drive_controller"
        while not any(ready in log.read_text() for log in tmp_path.glob("*.log")):
            assert time.monotonic() < end, sim.logs()
            time.sleep(0.5)
        renamed = {"diagnostics": "/diagnostics"}
        results = check_topics(TOPICS, "mule_01", MULE_DOMAIN, FRAMES, skip=SKIP, renamed=renamed)
        assert not [row for row in results if row[1] == "wrong"], sim.logs()
        assert len([row for row in results if row[1] == "ok"]) == 11
