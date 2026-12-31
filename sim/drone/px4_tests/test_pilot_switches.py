"""The pilot switches the transmitter off, or flips the kill switch, while the drone is in the air."""

import math
import subprocess
import time

from hive_sim_bringup.scorer import STILL_TIME_S, score_landing
from inside_px4 import field
from losses import LAND, down_s, fly_up, motors_off, reaction, seconds, wait_until
from truth import Truth, told

from hive_sim_drone.drone import HEIGHT_ON_GROUND_M, WORK_HEIGHT_M
from hive_sim_drone.pilot_radio import RATE_HZ

RADIO_LOST_S = 0.5  # site/notes/software/drone.md
# PX4 passes sticks that nobody moves on only every 0.3 s (rc_update.cpp), and counts the lost time from there
EARLY_S = 0.3 + 1 / RATE_HZ
LATE_S = 0.5  # guess: how much later than its time PX4 may react
LOW_M = 0.5  # guess: a height from which the drone may fall
GRAVITY_MPS2 = 9.81


def turn(switch, on):
    """What a person does at the transmitter, as in the README."""
    words = ["ros2", "param", "set", "--no-daemon", "/pilot_radio", switch, str(on).lower()]
    said = subprocess.run(words, capture_output=True, text=True, check=True, timeout=30).stdout
    assert "successful" in said, said


def test_transmitter_off_in_the_air(simulation):
    with Truth() as truth:
        flight = fly_up(WORK_HEIGHT_M)
        turn("transmitter", False)
        try:
            mode, since_s = reaction()
            after_s = since_s - seconds("input_rc")
            motors_off()
            time.sleep(STILL_TIME_S + 0.5)
        finally:
            turn("transmitter", True)
            flight.mavsdk.destroy()
    landing = score_landing(truth.track)
    print(
        f"RADIO LOST: PX4 in mode {mode} after {after_s:.2f} s, on the ground {down_s(truth, since_s) - since_s + after_s:.1f} s "
        f"after the loss; {told(landing)}"
    )
    assert mode == LAND and RADIO_LOST_S - EARLY_S <= after_s <= RADIO_LOST_S + LATE_S
    assert all(check.ok for check in landing)


def test_kill_switch_in_low_flight(simulation):
    """With stopped motors the drone falls. A landing from this height would take much longer."""
    with Truth() as truth:
        flight = fly_up(LOW_M)
        turn("kill_switch", True)
        try:
            wait_until(lambda: field("actuator_armed", "kill") == "True", "PX4 to see the kill switch")
            motors_off()
        finally:
            turn("kill_switch", False)
            flight.mavsdk.destroy()
    track = truth.drone()
    fell_m = LOW_M - HEIGHT_ON_GROUND_M
    left_s = max(when for when, place in track if place.z_m > LOW_M - 0.1 * fell_m)
    fall_s = down_s(truth, left_s) - left_s
    print(f"KILL SWITCH: fell {fell_m:.2f} m in {fall_s:.2f} s; PX4 has disarmed")
    assert fall_s < 1.5 * math.sqrt(2 * fell_m / GRAVITY_MPS2)
