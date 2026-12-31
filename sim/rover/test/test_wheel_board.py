"""The wheel board's stand-in locks the wheels of the rover, and the arm and the jaws go on holding.
sim/arena/test/test_wheel_board.py tests the lock itself. The tests here run in this order: the board starts locked."""

import pytest
from conftest import pause, set_box
from hive_sim_rover.picker import FREE_POSE_M, Box, Picker
from hive_sim_rover.route import in_odometry
from hive_sim_rover.rover import ARM, WHEELS
from std_srvs.srv import Trigger

DOMAIN = 101
NODE = Picker
START = (-3.0, -3.0)  # free on all sides
LOCKED = True
STILL_RADPS = 0.02  # as in test_driving.py
STANDS_WITHIN_S = 0.5  # test_driving.py allows 1.0 s after the last command, and 0.5 s of it is the wait for the next one
ARM_HOLDS_RAD = 0.01
AHEAD_M = 0.521  # from the middle of the rover, in reach of its arm


def test_a_locked_rover_does_not_drive(rover, truth):
    before = truth.of("rover_01")
    rover.drive(0.3, 0, 2.0)
    assert truth.of("rover_01")[:2] == pytest.approx(before[:2], abs=0.001)


def test_a_trigger_stops_the_driving_rover(rover, record_property):
    rover.re_arm()
    rover.drive(0.3, 0, 2.0)
    assert min(abs(rover.velocity[wheel]) for wheel in WHEELS) > 5
    told_s, turned_at_s = rover.now_s(), []

    def watch():
        if any(abs(rover.velocity[wheel]) > STILL_RADPS for wheel in WHEELS):
            turned_at_s.append(rover.joints_at_s)
        return False

    rover.board["trigger"].call_async(Trigger.Request())
    rover.drive_until(watch, 0.3, 0, 2.0)  # the commands go on
    still_s = turned_at_s[-1] - told_s + 0.02
    print(f"0.3 m/s: still {still_s:.2f} s after the trigger")
    record_property("still_after_the_trigger_s", round(still_s, 3))
    assert still_s <= STANDS_WITHIN_S
    assert not rover.ask_board("reset").success


def test_arm_and_jaws_hold_a_box_after_a_trigger(rover, truth):
    rover.re_arm()
    stands = truth.of("rover_01")
    set_box(Box(*in_odometry((stands.x_m, stands.y_m, stands.yaw_rad), (AHEAD_M, 0.0, 0.0))))
    pause(rover, 0.5)
    rover.pick(Box(AHEAD_M, 0.0))
    pause(rover, 0.5)
    arm = {joint: rover.position[joint] for joint in ARM}
    assert rover.ask_board("trigger").success
    pause(rover, 3.0)
    assert {joint: rover.position[joint] for joint in ARM} == pytest.approx(arm, abs=ARM_HOLDS_RAD)
    assert rover.holds()
    assert truth.of("red_box").z_m == pytest.approx(FREE_POSE_M[1], abs=0.01)
