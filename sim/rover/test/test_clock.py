"""What happens without Gazebo: a client that hears no clock ends with an error, the bench ends too, a client on the
real rover works without /clock and with a wall clock that is corrected, and Ctrl+C ends a script without a second
error. No simulator runs here."""

import os
import time

import pytest
import rclpy
from hive_sim_arena.simulation import Simulation
from hive_sim_rover import rover as client
from hive_sim_rover.picker import run
from rclpy.clock import ClockType
from rclpy.time import Time
from rosgraph_msgs.msg import Clock

DOMAIN = 93


@pytest.fixture
def new_rover(monkeypatch):
    monkeypatch.setattr(client, "CLOCK_STANDS_S", 1.0, raising=False)
    rclpy.init(domain_id=DOMAIN)
    nodes = []

    def new(sim):
        nodes.append(client.Rover("rover_test", sim=sim))
        return nodes[-1]

    yield new
    for node in nodes:
        node.destroy_node()
    rclpy.shutdown()


@pytest.mark.parametrize("what", ["wait", "drive"])
@pytest.mark.parametrize("ticked_before", [False, True])
def test_a_clock_that_stands_ends_with_an_error(new_rover, what, ticked_before):
    node = new_rover(sim=True)
    clock = node.create_publisher(Clock, "/clock", 1)
    end_s = time.monotonic() + 10
    while ticked_before and node.now_s() == 0.0 and time.monotonic() < end_s:
        tick = Clock()
        tick.clock.sec = 7
        clock.publish(tick)
        rclpy.spin_once(node, timeout_sec=0.1)
    assert node.now_s() == (7.0 if ticked_before else 0.0)
    began_s = time.monotonic()
    with pytest.raises(RuntimeError, match="/clock"):
        node.wait(lambda: False, 5) if what == "wait" else node.drive(0.1, 0, 5)
    assert time.monotonic() - began_s < 3


def test_the_real_rover_needs_no_clock_topic(new_rover):
    node = new_rover(sim=False)
    began_s = time.monotonic()
    assert not node.wait(lambda: False, 1.5)
    sent_s = node.drive(0, 0, 0.5)
    assert abs(time.time() - sent_s) < 60  # it is the wall clock, which may be corrected in between
    assert 2.0 <= time.monotonic() - began_s < 3


class CorrectedClock:
    """A pretend wall clock that jumps half a second after its start."""

    def __init__(self, jump_s):
        self.jump_s, self.began_s = jump_s, time.monotonic()

    def now(self):
        passed_s = time.monotonic() - self.began_s
        return Time(seconds=1000 + passed_s + (self.jump_s if passed_s > 0.5 else 0), clock_type=ClockType.ROS_TIME)


@pytest.mark.parametrize("what", ["wait", "drive"])
@pytest.mark.parametrize("jump_s", [-2.0, 0.6])
def test_a_corrected_wall_clock_does_not_change_how_long_the_real_rover_drives(new_rover, what, jump_s):
    node = new_rover(sim=False)
    clock = CorrectedClock(jump_s)
    node.get_clock = lambda: clock
    began_s = time.monotonic()
    node.wait(lambda: False, 1.5) if what == "wait" else node.drive(0.1, 0, 1.5)
    assert 1.5 <= time.monotonic() - began_s < 2.0
    assert node.now_s() - 1000 > 1.5 + jump_s  # the clock did jump


def test_ctrl_c_ends_a_script_without_a_second_error():
    rclpy.init(domain_id=DOMAIN)

    def stopped(_):
        rclpy.shutdown()  # rclpy does this itself on Ctrl+C
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        run(client.Rover("rover_test", sim=False), stopped)


def test_the_bench_ends_with_gazebo(tmp_path):
    pretend_gz = tmp_path / "bin" / "gz"
    pretend_gz.parent.mkdir()
    pretend_gz.write_text("#!/bin/sh\nsleep 2\nexit 1\n")
    pretend_gz.chmod(0o755)
    path = {"PATH": f"{pretend_gz.parent}:{os.environ['PATH']}"}
    with Simulation(DOMAIN, tmp_path) as simulation:
        bench = simulation.start("ros2", "launch", "hive_sim_rover", "bench.launch.py", f"domain:={DOMAIN}", env=path)
        end_s = time.monotonic() + 40
        while bench.poll() is None and time.monotonic() < end_s:
            time.sleep(0.2)
        assert bench.poll() is not None, "Gazebo has ended, the bench has not"
        assert "process[gz-1] was required" in (tmp_path / "0_ros2.log").read_text()
