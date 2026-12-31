"""Starts Gazebo and ROS programs for a test and stops exactly those again. Also puts a model somewhere else."""

import math
import os
import signal
import subprocess
import time
from pathlib import Path

SET_POSE_TRIES = 5
STOPPING = [(10, signal.SIGINT), (3, signal.SIGTERM), (3, signal.SIGKILL)]  # guess: seconds until the next signal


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
        with open(self.folder / f"{len(self.programs)}_{Path(command[0]).name}.log", "w") as log:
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
        for wait_s, stop in STOPPING:
            for program in self.programs:
                send(program.pid, stop)
            end = time.monotonic() + wait_s
            while (left := self.living()) and time.monotonic() < end:
                time.sleep(0.05)
        if left:
            names = [f"{' '.join(program.args)} (process group {program.pid})" for program in left]
            raise RuntimeError(f"still there after SIGKILL: {', '.join(names)}")

    def living(self):
        for program in self.programs:
            program.poll()  # else an ended program would still count
        return [program for program in self.programs if group_lives(program.pid)]


def set_pose(world, name, x_m, y_m, z_m, yaw_rad=0.0, env=None):
    """Puts a model of the running world at another place. Sometimes Gazebo does it and its answer gets lost ("Host unreachable"
    in its log, twice in about 1000 calls). So without an answer this asks again: it is the same place."""
    turn = f"{{z: {math.sin(yaw_rad / 2)}, w: {math.cos(yaw_rad / 2)}}}"
    request = f'name: "{name}", position: {{x: {x_m}, y: {y_m}, z: {z_m}}}, orientation: {turn}'
    types = ("--reqtype", "gz.msgs.Pose", "--reptype", "gz.msgs.Boolean", "--timeout", "2000")
    command = ("gz", "service", "-s", f"/world/{world}/set_pose", *types, "--req", request)
    for _ in range(SET_POSE_TRIES):
        done = subprocess.run(command, env=env, capture_output=True, text=True, timeout=20)
        if "timed out" not in done.stdout + done.stderr:
            break
    if "true" not in done.stdout:
        raise RuntimeError(f"Gazebo did not move {name}: {done.stdout}{done.stderr}")


def group_lives(group):
    """An ended program that nobody has collected yet does not count. In GitHub's container some are never collected."""
    if not send(group, 0):
        return False
    for file in Path("/proc").glob("[0-9]*/stat"):
        try:
            state, _, its_group = file.read_text(errors="replace").rpartition(")")[2].split()[:3]
        except (FileNotFoundError, ProcessLookupError):  # it ended while we looked
            continue
        if int(its_group) == group and state not in "ZX":
            return True
    return False


def send(group, stop):
    """False when the group is gone. It can end at any moment, also right after somebody looked."""
    try:
        os.killpg(group, stop)
        return True
    except ProcessLookupError:
        return False
