"""Cuts one link after the other in the air. PX4 must land by itself, in the time of site/notes/software/drone.md.

The pilot's radio is in test_pilot_switches.py.
"""

import math
import socket
import threading
import time

from hive_sim_bringup.scorer import STILL_TIME_S, score_landing
from inside_px4 import ask_px4
from losses import DESCEND, LAND, down_s, fly_up, motors_off, now_s, reaction, seconds
from pymavlink.dialects.v20 import common as mavlink
from truth import Truth, told

from hive_sim_drone.drone import WORK_HEIGHT_M
from hive_sim_drone.pilot_radio import PX4_ADDRESS

TARGETS_LOST_S, HEARTBEAT_LOST_S, POSITION_LOST_S = 1.0, 5.0, 5.0  # the notes' times, which are PX4's settings
# PX4 v1.18.0 first waits this long before it calls a heartbeat missing (HEARTBEAT_TIMEOUT_US in TelemetryStatus.msg), and
# counts COM_DL_LOSS_T from there. So the 5 s of the notes are up to 7.5 s
HEARTBEAT_MISSING_S = 2.5
# While the tracking works, PX4 v1.18.0 already keeps the time of its last aid this far in the past (no_aid_timeout_max in
# updateHorizontalDeadReckoningstatus, ekf_helper.cpp). So EKF2_NOAID_TOUT runs out this much sooner than its 5 s
AID_IN_THE_PAST_S = 1.0
LATE_S = 0.5  # guess: how much later than its time PX4 may react


def test_targets_lost(simulation):
    """The flight script ends in the air. Its targets and its heartbeat stop, and the time for the targets is shorter."""
    with Truth() as truth:
        flight = fly_up(WORK_HEIGHT_M)
        flight.mavsdk.destroy()
        mode, since_s = reaction()
        after_s = since_s - seconds("offboard_control_mode")
        motors_off()
        time.sleep(STILL_TIME_S + 0.5)
    landing = score_landing(truth.track)
    print(
        f"TARGETS LOST: PX4 in mode {mode} after {after_s:.2f} s, down {down_s(truth, since_s) - since_s:.1f} s later; {told(landing)}"
    )
    assert mode == LAND and TARGETS_LOST_S <= after_s <= TARGETS_LOST_S + LATE_S
    assert all(check.ok for check in landing)


def test_ground_station_lost(simulation):
    """Only the heartbeat of the ground station stops. The computer on board goes on sending targets."""
    ended = threading.Event()
    with Truth() as truth:
        flight = fly_up(WORK_HEIGHT_M)
        on_board = threading.Thread(target=send_targets, args=(flight, ended))
        on_board.start()
        try:
            time.sleep(0.5)
            flight.mavsdk.destroy()
            cut_s = now_s()
            mode, since_s = reaction()
            quiet_s = since_s - seconds("offboard_control_mode")
            motors_off()
        finally:
            ended.set()
            on_board.join()
        time.sleep(STILL_TIME_S + 0.5)
    landing, after_s = score_landing(truth.track), since_s - cut_s
    print(
        f"GROUND STATION LOST: PX4 in mode {mode} {after_s:.2f} s after the cut, down {down_s(truth, since_s) - since_s:.1f} s later, targets silent for {max(quiet_s, 0):.2f} s; "
        f"{told(landing)}"
    )
    assert mode == LAND and HEARTBEAT_LOST_S <= after_s <= HEARTBEAT_LOST_S + HEARTBEAT_MISSING_S + LATE_S
    assert quiet_s < TARGETS_LOST_S and all(check.ok for check in landing)


def test_tracking_lost(simulation):
    """PX4 is told to ignore the tracking. It has nothing else that tells its place, so it comes down and drifts.

    Not flown: a tracking that falls silent. PX4 gives it up after 0.4 s (2 * EV_MAX_INTERVAL in ev_control.cpp).
    """
    with Truth() as truth:
        flight = fly_up(WORK_HEIGHT_M)
        try:
            cut_s, (_, cut_at) = now_s(), truth.drone()[-1]
            ask_px4("param", "set", "EKF2_EV_CTRL", "0")
            mode, since_s = reaction()
            motors_off()
            time.sleep(STILL_TIME_S + 0.5)
        finally:
            ask_px4("param", "set", "EKF2_EV_CTRL", "11")
            flight.mavsdk.destroy()
    track = [(when, place) for when, place in truth.drone() if when >= cut_s]
    down = max((a.z_m - b.z_m) / (t1 - t0) for (t0, a), (t1, b) in zip(track, track[30:], strict=False))
    _, *stands = score_landing(truth.track)  # where it stands is not asked, because it drifts
    after_s, drift_m = since_s - cut_s, math.dist(cut_at[:2], track[-1][1][:2])
    print(
        f"TRACKING LOST: PX4 in mode {mode} after {after_s:.2f} s, down {down_s(truth, since_s) - since_s:.1f} s later; "
        f"drifted {drift_m:.2f} m, came down at up to {down:.2f} m/s; {told(stands)}"
    )
    assert mode == DESCEND and 0 <= after_s - (POSITION_LOST_S - AID_IN_THE_PAST_S) <= LATE_S
    assert all(check.ok for check in stands)


def send_targets(flight, ended):
    """The flight's last target, 20 times a second, as the computer on board sends it. No heartbeat.

    Not over the link of the flight script: PX4 answers whoever spoke last on a link, and the next flight would hear nothing.
    """
    skip = mavlink.POSITION_TARGET_TYPEMASK_YAW_RATE_IGNORE
    for axis in "XYZ":
        for kind in "VA":
            skip |= getattr(mavlink, f"POSITION_TARGET_TYPEMASK_{kind}{axis}_IGNORE")
    place, yaw_rad = flight.frame.to_ned(flight.target), flight.frame.to_ned_yaw(flight.target_yaw_rad)
    sender = mavlink.MAVLink(None, srcSystem=1, srcComponent=mavlink.MAV_COMP_ID_ONBOARD_COMPUTER)
    target = mavlink.MAVLink_set_position_target_local_ned_message(
        0, 1, 1, mavlink.MAV_FRAME_LOCAL_NED, skip, *place, *[0.0] * 6, yaw_rad, 0.0
    )
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as link:
        while not ended.wait(0.05):
            link.sendto(target.pack(sender), PX4_ADDRESS)
