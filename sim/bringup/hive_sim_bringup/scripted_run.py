"""ros2 run hive_sim_bringup scripted_run: the whole demo without an agent, while everything.launch.py runs.

One program after the other, each on its robot's own sensors. Only the scorer at the end sees Gazebo's true places.
"""

import argparse
import os
import subprocess
import time
from pathlib import Path
from typing import NamedTuple

from ament_index_python.packages import get_package_prefix
from hive_sim_arena.rooms import make_room
from hive_sim_arena.true_places import TruePlaces
from hive_sim_bringup.scorer import DRONE, MULE, RED_BOX, score, score_landing

STEP_LIMIT_S = 900  # guess, real time. Every program also has limits of its own
ENDING_S = 10  # guess, real time: so long a program may take to end after SIGTERM
SETTLE_S = 2.0  # simulation time, the scorer looks at the last second of it


class Step(NamedTuple):
    robot: str
    package: str
    program: str


STEPS = [
    Step("drone", "hive_sim_drone", "search_flight"),
    Step("rover", "hive_sim_rover", "fetch_box"),
    Step("mule", "hive_sim_arena", "mule_to_rover"),
    Step("rover", "hive_sim_rover", "load_box"),
    Step("mule", "hive_sim_arena", "mule_home"),
]


class RunError(Exception):
    pass


def program_file(step):
    file = Path(get_package_prefix(step.package)) / "lib" / step.package / step.program
    if not file.is_file():
        raise RunError(f"{step.package} has no program {step.program}")
    return file


def wait(condition, limit_s, otherwise):
    end = time.monotonic() + limit_s
    while not condition():
        if time.monotonic() > end:
            raise RunError(otherwise)
        time.sleep(0.05)


def do(step, file, domain, options):
    print(f"-- {step.program} ({step.robot})", flush=True)
    began = time.monotonic()
    with subprocess.Popen([str(file), *options], env=os.environ | {"ROS_DOMAIN_ID": str(domain)}) as program:
        try:
            code = program.wait(STEP_LIMIT_S)
        except subprocess.TimeoutExpired:
            program.terminate()
            try:
                program.wait(ENDING_S)
            except subprocess.TimeoutExpired:
                program.kill()
            raise RunError(f"{step.program} was not done after {STEP_LIMIT_S} s") from None
    if code != 0:
        raise RunError(f"{step.program} ended with exit code {code}")
    print(f"   done after {time.monotonic() - began:.0f} s", flush=True)


def judge(checks):
    for check in checks:
        print(f"{'ok ' if check.ok else 'NOT'} {check.name}: {check.text}", flush=True)
    return all(check.ok for check in checks)


def scripted_run(domains, seed):
    """domains: {"rover": 11, ...}. seed: the room that everything.launch.py shows. True when the drone landed where it started and the red box is at home on the mule."""
    files = [program_file(step) for step in STEPS]  # stops here when one is missing, before anything moves
    red = next(box for box in make_room(seed)["boxes"] if box["name"] == RED_BOX)
    options = {"fetch_box": ["--box", str(red["x_m"]), str(red["y_m"])]}
    print(
        f"rough place of the red box: {red['x_m']}, {red['y_m']} m, from the written room {seed}, not from the flight",
        flush=True,
    )
    track = []
    with TruePlaces(on_places=lambda *moment: track.append(moment)) as truth:
        wait(
            lambda: all(truth.of(name) for name in (DRONE, MULE, RED_BOX)),
            30,
            "Gazebo does not tell where the robots are. Does everything.launch.py run, with the same GZ_PARTITION?",
        )

        def settled():
            began = truth.at_s

            def long_enough():
                truth.of(RED_BOX)  # raises when no more places come, then the clock is not to blame
                return truth.at_s - began > SETTLE_S

            wait(long_enough, 60, "Gazebo's clock stands still")
            return [moment for moment in track[:] if moment[0] >= began]

        landed = False
        for step, file in zip(STEPS, files, strict=True):
            do(step, file, domains[step.robot], options.get(step.program, []))
            if step.robot == "drone":
                landed = judge(score_landing(settled()))
        return judge(score(settled())) and landed


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seed", type=int, default=1, help="number of the room, as given to everything.launch.py")
    for robot, domain in (("rover", 11), ("mule", 12), ("drone", 13)):
        parser.add_argument(f"--{robot}-domain", type=int, default=domain, help="as given to everything.launch.py")
    chosen = parser.parse_args()
    try:
        delivered = scripted_run(
            {robot: getattr(chosen, f"{robot}_domain") for robot in ("rover", "mule", "drone")}, chosen.seed
        )
    except (RunError, RuntimeError, ValueError) as error:  # the last two: the true places ended, or have gaps
        raise SystemExit(f"FAILED: {error}") from error
    if not delivered:
        raise SystemExit("FAILED: the scorer says no")
    print("DELIVERED: the red box is in the home square, on the mule")
