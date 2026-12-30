"""Drives the rover from its start to the red box and from there to the handoff place.

The rough way goes by odometry/filtered alone. Its goals come from the written room and the agreed places in
hive_sim_arena.rooms. The rover turns on the spot and drives straight lines. The odometry is off by 2 to 8 cm after the
turns, so the last part goes by the place of the box as seen from the rover: first to a place straight before one side of
it, because the arm cannot turn its hand, and then straight up to it. At the handoff place the rover is the first: the
mule comes afterwards and measures the gap to the rover itself."""

import math

from hive_sim_arena.rooms import (
    ROVER_HANDOFF,
    ROVER_LINES_UP_AT_M,
    ROVER_LOOKS_FROM_M,
    ROVER_PARKED,
    ROVER_START,
    before_a_side,
)
from hive_sim_rover.rover import WHEELS, Rover
from nav_msgs.msg import Odometry
from rclpy.time import Time

FORWARD_MPS, BACKWARD_MPS, TURN_RADPS = 0.3, 0.1, 0.75  # site/notes/rover.md and the limits of the wheel controller
SLOWEST_MPS = 0.06  # guess: under 0.05 the obstacle stop takes its wider zone for turning
SLOWEST_RADPS = 0.1  # guess
SLOW_DOWN_S = 1.0  # guess: this long before the end the rover starts to slow down
TURN_GAIN_PER_S = 2.0  # guess
BESIDE_GAIN_RADPM = 1.5  # guess: how much the rover aims back at its line for each meter beside it
# How far ahead of base_link the middle of the box is when the rover stands ready to pick. The rover stops up to NEAR_M
# early, so the arm reaches 0.375 to 0.385 m from its axis, of the 0.360 to 0.420 m that it can.
BOX_AHEAD_M = 0.506  # guess
LINED_UP_RAD = 0.02  # guess: so well a side of the box has to look toward the rover before it drives up to it. That adds up to 0.005 rad
NEAR_M, NEAR_RAD = 0.01, 0.02  # guess. Before the box 0.02 m beside the place would be 0.027 rad
HELD_S = 3.0  # guess: so long without moving 0.01 m or 0.01 rad, and something holds the rover
OLD_POSE_S = 0.5  # guess
STOP_LIMIT_S = 2.0  # guess
ODOMETRY_LIMIT_S = 10.0  # guess: so long the rover waits for its odometry before it begins
STANDS_RADPS = 0.02  # 1 mm/s at the edge of a wheel


def difference(a_rad, b_rad):
    """a - b, between -pi and pi."""
    return math.remainder(a_rad - b_rad, math.tau)


def limited(value, most):
    return max(-most, min(most, value))


def in_room(start, pose):
    """A pose of odometry/filtered, which begins with zero at the start place, as a pose in the room."""
    x, y, yaw = start
    ahead, left, turned = pose
    cos, sin = math.cos(yaw), math.sin(yaw)
    return x + cos * ahead - sin * left, y + sin * ahead + cos * left, difference(yaw + turned, 0)


def stamp_s(message):
    return Time.from_msg(message.header.stamp).nanoseconds / 1e9


def pose_of(odometry):
    at, turn = odometry.pose.pose.position, odometry.pose.pose.orientation
    return at.x, at.y, math.atan2(2 * (turn.w * turn.z + turn.x * turn.y), 1 - 2 * (turn.y**2 + turn.z**2))


def before_box(box):
    """The place on the free lane from the parking spot to the red box from where the rover looks at it."""
    x, y = ROVER_PARKED[:2]
    share = 1 - ROVER_LOOKS_FROM_M / math.dist((x, y), box)
    return x + share * (box[0] - x), y + share * (box[1] - y)


# A step takes the rover's pose in the room and gives the next (forward speed, turning rate), or None at its end.
def turn_to(goal_rad):
    def step(pose):
        left = difference(goal_rad, pose[2])
        if abs(left) <= NEAR_RAD:
            return None
        rate = max(SLOWEST_RADPS, min(TURN_RADPS, TURN_GAIN_PER_S * abs(left)))
        return 0.0, math.copysign(rate, left)

    return step


def line(begin, goal, backward=False):
    """Two steps: turn on the spot, then drive the straight line between two places."""
    (x, y), (goal_x, goal_y) = begin[:2], goal[:2]
    toward = math.atan2(goal_y - y, goal_x - x)
    facing = toward + math.pi if backward else toward
    cos, sin = math.cos(toward), math.sin(toward)

    def step(pose):
        left = (goal_x - pose[0]) * cos + (goal_y - pose[1]) * sin
        if left <= NEAR_M:
            return None
        beside = (pose[1] - y) * cos - (pose[0] - x) * sin
        aim = facing - math.atan(BESIDE_GAIN_RADPM * beside)
        speed = max(SLOWEST_MPS, min(BACKWARD_MPS if backward else FORWARD_MPS, left / SLOW_DOWN_S))
        return -speed if backward else speed, limited(TURN_GAIN_PER_S * difference(aim, pose[2]), TURN_RADPS)

    return [turn_to(facing), step]


def way_to_box(box):
    return [*line(ROVER_START, ROVER_PARKED), *line(ROVER_PARKED, before_box(box))]


def way_to_handoff(pose):
    """Straight back from where the box stood, then over the parking spot, and there a turn toward the mule."""
    free = in_room(pose, (BOX_AHEAD_M - ROVER_LINES_UP_AT_M, 0, 0))
    ways = *line(pose, free, backward=True), *line(free, ROVER_PARKED), *line(ROVER_PARKED, ROVER_HANDOFF)
    return [*ways, turn_to(ROVER_HANDOFF[2])]


def best_side(box):
    """Where the side of the box looks that faces the rover best, for a box seen from the rover, and how far it looks past
    the rover."""
    toward_rover = math.atan2(-box.y_m, -box.x_m)
    past_rad = math.remainder(box.yaw_rad - toward_rover, math.pi / 2)
    return toward_rover + past_rad, past_rad


def before_box_side(pose, box):
    """The pose straight before the side of the box that faces the rover best, for a box seen from this pose."""
    side_rad, _ = best_side(box)
    return in_room(pose, (*before_a_side((box.x_m, box.y_m), side_rad), side_rad + math.pi))


def up_to_box(pose, box):
    """The goal of the straight line that ends ready to pick, for a box seen from this pose."""
    toward = math.atan2(box.y_m, box.x_m)
    run = math.hypot(box.x_m, box.y_m) - BOX_AHEAD_M
    if run < 0:
        raise RuntimeError(f"the box is too near: {box.x_m:.2f} m ahead and {box.y_m:.2f} m to the left")
    return in_room(pose, (run * math.cos(toward), run * math.sin(toward), toward))


class Driver(Rover):
    def __init__(self, node_name="driver", *, sim, start=ROVER_START):
        super().__init__(node_name, sim=sim)
        self.start = start
        self.odometry, self.pose, self.pose_at_s = None, None, None
        self.create_subscription(Odometry, "odometry/filtered", self.on_pose, 10)

    def on_pose(self, message):
        self.odometry = pose_of(message)
        self.pose = in_room(self.start, self.odometry)
        self.pose_at_s = stamp_s(message)

    def stands_at(self, place):
        """From now on odometry/filtered counts from this place, where the rover stands. While it stands, the drift of its
        motion sensor turns odometry/filtered, by 0.01 to 0.03 rad in 90 s in the simulation. The wheels do not drift, so
        this raises when they say that the rover is away from where its programs began. They cannot tell whether it has
        driven and come back."""
        asked_s = self.now_s()
        if not self.wait(
            lambda: self.pose and self.pose_at_s > asked_s and self.odom and stamp_s(self.odom) > asked_s,
            ODOMETRY_LIMIT_S,
        ):
            raise RuntimeError("odometry/filtered or the wheel odometry is silent")
        x, y, turned = pose_of(self.odom)
        if math.hypot(x, y) > NEAR_M or abs(turned) > NEAR_RAD:
            raise RuntimeError(
                f"the rover has already driven, its wheels say {math.hypot(x, y):.2f} m and {turned:.2f} rad. "
                "Put it on its start place and start its programs again"
            )
        x, y, turned = self.odometry
        yaw = difference(place[2], turned)
        self.start = in_room((*place[:2], yaw), (-x, -y, 0))
        self.pose = in_room(self.start, self.odometry)

    def follow(self, way):
        """Drives all steps of a way. Raises when the rover is held or no longer knows its place."""
        if not self.wait(lambda: self.pose, ODOMETRY_LIMIT_S):
            raise RuntimeError("odometry/filtered is silent")
        for step in way:
            moved, moved_at_s = self.pose, self.timer_s()
            while command := step(self.pose):
                if self.now_s() - self.pose_at_s > OLD_POSE_S:
                    self.give_up(f"odometry/filtered is silent for more than {OLD_POSE_S} s")
                if math.dist(self.pose[:2], moved[:2]) > 0.01 or abs(difference(self.pose[2], moved[2])) > 0.01:
                    moved, moved_at_s = self.pose, self.timer_s()
                elif self.timer_s() - moved_at_s > HELD_S:
                    x, y, _ = self.pose
                    self.give_up(f"the rover does not move at ({x:.2f}, {y:.2f}). Does the obstacle stop hold it?")
                self.send(*command)
            self.stop()

    def give_up(self, reason):
        """Stops and raises the reason, also when the wheels do not stop."""
        try:
            self.stop()
        except RuntimeError as problem:
            raise RuntimeError(f"{reason} Also: {problem}") from problem
        raise RuntimeError(reason)

    def stop(self):
        """Sends zero until the wheels stand, at least once, because the last speed stays valid for a while. Raises when
        the wheels do not stand by joint states that are newer than the first zero."""
        end_s = self.timer_s() + STOP_LIMIT_S
        told_s = self.send(0, 0).nanoseconds / 1e9
        while (silent := self.joints_at_s <= told_s) or any(abs(self.velocity[w]) >= STANDS_RADPS for w in WHEELS):
            if self.timer_s() > end_s:
                problem = "no joint states say whether the wheels stand" if silent else "the wheels still turn"
                raise RuntimeError(f"{problem}, {STOP_LIMIT_S:.0f} s after the rover was told to stop")
            self.send(0, 0)
