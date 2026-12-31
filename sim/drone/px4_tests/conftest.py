"""Starts the room with the drone and PX4 once for all checks in a file, without a window. A check may name the seed."""

import os
import sys
import time
from pathlib import Path

import pytest
from hive_sim_arena.simulation import Simulation

DOMAIN = "95"
START_LIMIT_S = 90

os.environ.update(ROS_DOMAIN_ID=DOMAIN, GZ_PARTITION=f"hive_test_{DOMAIN}")
sys.path.insert(0, str(Path(__file__).parent))


@pytest.fixture(scope="module")
def simulation(tmp_path_factory, request):
    folder = tmp_path_factory.mktemp("simulation")
    os.environ["ROS_HOME"] = str(folder)
    seed = getattr(request, "param", 1)
    with Simulation(DOMAIN, folder) as sim:
        launch = sim.start(
            *("ros2", "launch", "hive_sim_drone", "flight.launch.py", "gui:=false"),
            *(f"domain:={DOMAIN}", f"seed:={seed}"),
        )
        [log] = folder.glob("*.log")
        end = time.monotonic() + START_LIMIT_S
        while "Startup script returned successfully" not in log.read_text(errors="replace"):
            if launch.poll() is not None or time.monotonic() > end:
                pytest.fail("PX4 did not start:\n" + log.read_text(errors="replace")[-3000:])
            time.sleep(0.5)
        yield log
