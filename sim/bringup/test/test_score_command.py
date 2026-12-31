"""The command of the scorer in a real simulation. The test itself puts the boxes in their places."""

import subprocess
import time

import pytest
from hive_sim_arena.rooms import BOX_SIZE_M, MULE_START, WORLD
from hive_sim_arena.simulation import Simulation, set_pose
from hive_sim_bringup.scorer import DECK_HEIGHT_M, main

DOMAIN = 99
IN_THE_SQUARE = "red_box is in the home square"
ON_THE_DECK = "red_box is on the mule's deck"
CHECKS = {IN_THE_SQUARE, ON_THE_DECK, "red_box stands still", "mule_01 stands still"}


def verdict(env):
    """Exit code of the command, the checks that failed, and all it printed."""
    command = ("ros2", "run", "hive_sim_bringup", "score")
    done = subprocess.run(command, env=env, capture_output=True, text=True, timeout=120)
    print(done.stdout)
    lines = [line.partition(": ") for line in done.stdout.splitlines()]
    checks = {text.partition(", ")[0]: state for state, _, text in lines if state in ("ok", "NOT OK")}
    assert checks.keys() in (CHECKS, set()), done.stdout + done.stderr
    return done.returncode, {name for name, state in checks.items() if state != "ok"}, done.stdout


@pytest.fixture(scope="module")
def simulation(tmp_path_factory):
    folder = tmp_path_factory.mktemp("score")
    with Simulation(DOMAIN, folder) as simulation:
        simulation.start("ros2", "launch", "hive_sim_arena", "room.launch.py", "gui:=false", f"domain:={DOMAIN}")
        simulation.start("ros2", "launch", "mule_bringup", "mule.launch.py", "sim:=true", f"domain:={DOMAIN}")
        end_s = time.monotonic() + 100
        while not any("activated diff_drive_controller" in log.read_text() for log in folder.glob("*.log")):
            assert time.monotonic() < end_s, simulation.logs()
            time.sleep(0.5)
        yield simulation


def put(simulation, box, x_m, y_m, floor_m=0.0):
    set_pose(WORLD, box, x_m, y_m, floor_m + BOX_SIZE_M / 2 + 0.002, env=simulation.env)
    time.sleep(3)  # guess, real seconds until it lies still


def test_a_box_that_nobody_fetched_is_not_delivered(simulation):
    code, failed, printed = verdict(simulation.env)
    assert (code, failed) == (1, {IN_THE_SQUARE, ON_THE_DECK}), printed
    assert "red_box: NOT DELIVERED" in printed.splitlines()


def test_the_red_box_on_the_mule_in_the_home_square_is_delivered(simulation):
    put(simulation, "red_box", *MULE_START[:2], DECK_HEIGHT_M)
    code, failed, printed = verdict(simulation.env)
    assert (code, failed) == (0, set()), printed
    assert "red_box: delivered" in printed.splitlines()


def test_a_gray_box_on_the_mule_is_not_the_red_one(simulation):
    put(simulation, "red_box", 0.0, 0.5)  # in the home square, but on the floor
    put(simulation, "gray_box_1", *MULE_START[:2], DECK_HEIGHT_M)
    code, failed, printed = verdict(simulation.env)
    assert (code, failed) == (1, {ON_THE_DECK}), printed


def test_without_a_simulation_there_is_no_verdict(monkeypatch, capsys):
    monkeypatch.setenv("GZ_PARTITION", "hive_test_nobody_here")
    assert main(patience_s=3.0) == 2
    assert "no verdict: Gazebo sent less than" in capsys.readouterr().out
