"""The mule's two trips of the demo: to the rover at the handoff place, and backward home. Its own sensors only."""

import math
import statistics

import rclpy
from hive_sim_arena.mule import Mule, angle_between, seconds
from hive_sim_arena.rooms import MULE_START, ROVER_HANDOFF
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import LaserScan

HANDOFF_GAP_M = 0.07  # site/notes/rover.md, between the front edge of the mule's deck and the front of the rover
GAP_ERROR_M = 0.01  # guess
DECK_FRONT_M = 0.254  # these three as in mule_description and rover_description, a test compares them
LASER_X_M = 0.2008
ROVER_FRONT_M = 0.181  # its frame, which the LiDAR sees
LOOK_GAP_M = 0.30  # guess: the mule stops here for the first look
DOCKING_MPS = 0.04  # the small stop zone of driving.yaml counts up to 0.05 m/s
REVERSE_MPS = 0.1  # site/notes/mule.md
HALF_WIDTH_M = 0.12  # guess: only what lies this close to the mule's middle line counts as the rover
FLAT_M = 0.06  # guess: a wider spread is no flat front
SCANS = 5
LOOKS = 4


def gap_to_rover_m(scans):
    """From the front edge of the deck to the front of the rover, for a mule that stands before it."""
    ahead = []
    for scan in scans:
        for number, distance in enumerate(scan.ranges):
            angle = scan.angle_min + number * scan.angle_increment
            x, y = LASER_X_M + distance * math.cos(angle), distance * math.sin(angle)
            if math.isfinite(distance) and x > DECK_FRONT_M and abs(y) < HALF_WIDTH_M:
                ahead.append((x, y))
    if len(ahead) < 5 * len(scans):
        raise RuntimeError("the LiDAR sees nothing in front of the mule")
    front = statistics.median(x for x, _ in ahead)
    off = max(abs(x - front) for x, _ in ahead)
    right, left = min(y for _, y in ahead), max(y for _, y in ahead)
    if off > FLAT_M or left - right < 1.5 * HALF_WIDTH_M:
        seen = f"{off:.3f} m off flat, from {right:+.3f} to {left:+.3f} m beside the middle"
        raise RuntimeError(f"what the LiDAR sees in front of the mule is no flat front: {seen}")
    return front - DECK_FRONT_M


def look(mule):
    """The gap, from scans that all began after the mule stood still."""
    began, scans = mule.now(), []

    def keep(scan):
        if seconds(scan.header.stamp) > began:
            scans.append(scan)

    subscription = mule.create_subscription(LaserScan, "scan", keep, qos_profile_sensor_data)
    mule.wait(lambda: len(scans) >= SCANS, 30)
    mule.destroy_subscription(subscription)
    return gap_to_rover_m(scans)


def to_rover(mule):
    """From the start place straight ahead. Returns the gap that the LiDAR measured at the end."""
    front = ROVER_HANDOFF[0] - ROVER_FRONT_M - MULE_START[0]
    mule.drive_to(front - LOOK_GAP_M - DECK_FRONT_M, 0.0)
    mule.turn_to(0.0)
    for _ in range(LOOKS):
        gap = look(mule)
        mule.get_logger().info(f"gap to the rover {gap:.3f} m")
        left = gap - HANDOFF_GAP_M
        if abs(left) <= GAP_ERROR_M:
            return gap
        x, y, yaw = mule.place
        mule.drive_to(x + left * math.cos(yaw), y + left * math.sin(yaw), DOCKING_MPS, backward=left < 0)
    raise RuntimeError(f"no gap of {HANDOFF_GAP_M} m after {LOOKS} looks")


def home(mule):
    """Backward to the start place. The mule's own position is zero there."""
    mule.drive_to(0.0, 0.0, REVERSE_MPS, backward=True)
    x, y, yaw = mule.place
    mule.get_logger().info(f"{x:.3f} m, {y:.3f} m, {yaw:.3f} rad from the start place")
    if math.hypot(x, y) > 0.03 or abs(angle_between(yaw, 0)) > 0.05:  # guess
        raise RuntimeError("the mule is not at its start place")


def drive(trip):
    """Any error ends the program with exit code 1 and its text."""
    rclpy.init()
    mule = Mule()
    try:
        mule.wait_until_ready()
        trip(mule)
    finally:
        mule.close()
        rclpy.try_shutdown()  # after Ctrl-C it is shut down already


def main_to_rover():
    drive(to_rover)


def main_home():
    drive(home)
