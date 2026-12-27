"""Starts the room with the drone and PX4 once for all checks in a file, without a window."""

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

DOMAIN = "95"
START_LIMIT_S = 90

os.environ.update(ROS_DOMAIN_ID=DOMAIN, GZ_PARTITION=f"hive_test_{DOMAIN}")
sys.path.insert(0, str(Path(__file__).parent))


def stop(process):
    """Ends the launch file and everything it started."""
    for sent, seconds in ((signal.SIGINT, 15), (signal.SIGKILL, 5)):
        try:
            os.killpg(process.pid, sent)
            process.wait(timeout=seconds)
        except ProcessLookupError:
            return
        except subprocess.TimeoutExpired:
            continue


@pytest.fixture(scope="module")
def simulation(tmp_path_factory):
    folder = tmp_path_factory.mktemp("simulation")
    os.environ["ROS_HOME"] = str(folder)
    log = folder / "launch.log"
    command = ["ros2", "launch", "hive_sim_drone", "flight.launch.py", "gui:=false", f"domain:={DOMAIN}"]
    with log.open("w") as out:
        process = subprocess.Popen(command, stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
    try:
        end = time.monotonic() + START_LIMIT_S
        while "Startup script returned successfully" not in log.read_text(errors="replace"):
            if process.poll() is not None or time.monotonic() > end:
                pytest.fail("PX4 did not start:\n" + log.read_text(errors="replace")[-3000:])
            time.sleep(0.5)
        yield log
    finally:
        stop(process)
