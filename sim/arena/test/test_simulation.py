"""The helper that starts and stops programs for the tests, with plain programs in place of Gazebo and ROS."""

import contextlib
import ctypes
import os
import signal
import time

import pytest
from hive_sim_arena import simulation
from hive_sim_arena.simulation import SET_POSE_TRIES, Simulation, group_lives, set_pose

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



@pytest.fixture
def nobody_collects():
    """As in GitHub's container: whoever inherits a program without a parent never collects it after its end."""
    prctl, subreaper = ctypes.CDLL(None, use_errno=True).prctl, 36
    assert prctl(subreaper, 1, 0, 0, 0) == 0
    yield
    prctl(subreaper, 0, 0, 0, 0)
    with contextlib.suppress(ChildProcessError):
        while os.waitpid(-1, os.WNOHANG)[0]:
            pass


def test_an_ended_program_that_nobody_collects_is_not_still_there(two, nobody_collects):
    parent = two.start("bash", "-c", "sleep 60 & wait")
    with two:
        time.sleep(0.3)  # until bash has started its child
    assert not group_lives(parent.pid)


@pytest.fixture
def gazebo_says(tmp_path, monkeypatch):
    """Puts a pretend gz in place that gives these answers one after the other. Returns how often it was asked."""

    def put(*answers):
        asked = tmp_path / "asked"
        cases = "\n".join(f"{n}) echo '{answer}';;" for n, answer in enumerate(answers, 1))
        program = tmp_path / "gz"
        program.write_text(f'#!/bin/sh\necho x >> {asked}\ncase $(wc -l < {asked}) in\n{cases}\nesac\n')
        program.chmod(0o755)
        monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
        return lambda: len(asked.read_text().split())

    return put


def test_asks_again_when_the_answer_got_lost(gazebo_says):
    asked = gazebo_says("Service call timed out", "data: true")
    set_pose("room", "red_box", 1.0, 2.0, 0.1)
    assert asked() == 2


def test_a_model_that_was_not_moved_is_an_error(gazebo_says):
    asked = gazebo_says("data: false", "data: true")
    with pytest.raises(RuntimeError, match="did not move red_box: data: false"):
        set_pose("room", "red_box", 1.0, 2.0, 0.1)
    assert asked() == 1


def test_gives_up_when_no_answer_ever_comes(gazebo_says):
    asked = gazebo_says(*["Service call timed out"] * 9)
    with pytest.raises(RuntimeError, match="timed out"):
        set_pose("room", "red_box", 1.0, 2.0, 0.1)
    assert asked() == SET_POSE_TRIES
