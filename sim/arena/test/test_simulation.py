"""The helper that starts and stops programs for the tests, with plain programs in place of Gazebo and ROS."""

import os
import signal

import pytest
from hive_sim_arena import simulation
from hive_sim_arena.simulation import Simulation, group_lives

KILLPG = os.killpg


@pytest.fixture
def two(tmp_path, monkeypatch):
    """A simulation with two programs, not entered yet. Nothing of it is left after the test."""
    monkeypatch.setattr(simulation, "STOPPING", [(0.5, stop) for _, stop in simulation.STOPPING])
    sim = Simulation(81, tmp_path)
    for _ in range(2):
        sim.start("sleep", "60")
    yield sim
    for program in sim.programs:
        if program.poll() is None:
            KILLPG(program.pid, signal.SIGKILL)
            program.wait()


def test_stops_what_it_started(two):
    with two:
        assert all(group_lives(program.pid) for program in two.programs)
    assert not any(group_lives(program.pid) for program in two.programs)


def test_a_program_that_ends_at_the_last_moment_does_not_keep_the_others_alive(two, monkeypatch):
    first, second = two.programs

    def killpg(group, stop):
        if (group, stop) == (first.pid, signal.SIGINT):  # after the look whether it lives, before the signal
            first.kill()
            first.wait()
        KILLPG(group, stop)

    monkeypatch.setattr(os, "killpg", killpg)
    with two:
        pass
    assert not group_lives(second.pid)


def test_says_what_it_could_not_stop(two, monkeypatch):
    _, second = two.programs
    monkeypatch.setattr(os, "killpg", lambda group, stop: KILLPG(group, 0 if group == second.pid else stop))
    with pytest.raises(RuntimeError, match=f"still there after SIGKILL: sleep 60 .process group {second.pid}."):
        with two:
            pass
