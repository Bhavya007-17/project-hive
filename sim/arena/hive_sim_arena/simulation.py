"""Starts Gazebo and ROS programs for a test and stops exactly those again."""

import os
import signal
import subprocess
import time
from pathlib import Path


class Simulation:
    """with Simulation(81, tmp_path) as sim: sim.start("gz", "sim", ...). Each test needs its own ROS domain."""

    def __init__(self, domain, folder):
        self.folder = Path(folder)
        self.programs = []
        self.env = os.environ | {
            "ROS_DOMAIN_ID": str(domain),
            "GZ_PARTITION": f"hive_test_{domain}",
            "ROS_HOME": str(self.folder / "ros_home"),
            "PYTHONUNBUFFERED": "1",
        }
        Path(self.env["ROS_HOME"]).mkdir(parents=True, exist_ok=True)

    def start(self, *command, env=None):
        log = open(self.folder / f"{len(self.programs)}_{Path(command[0]).name}.log", "w")
        program = subprocess.Popen(
            [str(part) for part in command],
            env=self.env | (env or {}),
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        self.programs.append(program)
        return program

    def logs(self):
        return "\n".join(f"== {path.name}\n{path.read_text()[-3000:]}" for path in sorted(self.folder.glob("*.log")))

    def __enter__(self):
        return self

    def __exit__(self, *_):
        for wait_s, stop in ((10, signal.SIGINT), (3, signal.SIGTERM), (3, signal.SIGKILL)):
            for program in self.programs:
                if group_lives(program.pid):
                    os.killpg(program.pid, stop)
            end = time.monotonic() + wait_s
            while time.monotonic() < end and any(group_lives(program.pid) for program in self.programs):
                for program in self.programs:
                    program.poll()
                time.sleep(0.05)


def group_lives(group):
    try:
        os.killpg(group, 0)
        return True
    except ProcessLookupError:
        return False
