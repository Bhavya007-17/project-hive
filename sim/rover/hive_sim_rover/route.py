"""Drives the rover: straight lines, turns on the spot, and up to a box that it sees.

All places are poses of odometry/filtered or come from what the rover sees. Nothing here knows a place in the room. The
odometry is off by 2 to 8 cm after some turns, so the way to a box goes by the place of the box as seen from the rover:
first to a place straight before one side of it, because the arm cannot turn its hand, and then straight up to it."""

import math

from hive_sim_rover.rover import WHEELS, Rover
from nav_msgs.msg import Odometry
from rclpy.qos import qos_profile_sensor_data
from rclpy.time import Time

FORWARD_MPS, TURN_RADPS = 0.3, 0.75  # site/notes/rover.md and the limits of the wheel controller
SLOWEST_MPS = 0.06  # guess: under 0.05 the obstacle stop takes its wider zone for turning
SLOWEST_RADPS = 0.1  # guess
SLOW_DOWN_S = 1.0  # guess: this long before the end the rover starts to slow down
TURN_GAIN_PER_S = 2.0  # guess
BESIDE_GAIN_RADPM = 1.5  # guess: how much the rover aims back at its line for each meter beside it
LINES_UP_AT_M = 0.75  # guess: before a side of the box. The rover can turn on the spot there, the box stays out of its stop zone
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


def in_odometry(pose, seen):
    """What is seen from this pose of odometry/filtered as x, y and yaw, as a pose of odometry/filtered itself."""
    x, y, yaw = pose
    ahead, left, turned = seen
    cos, sin = math.cos(yaw), math.sin(yaw)
    return x + cos * ahead - sin * left, y + sin * ahead + cos * left, difference(yaw + turned, 0)


def stamp_s(message):
    return Time.from_msg(message.header.stamp).nanoseconds / 1e9


def pose_of(odometry):
    at, turn = odometry.pose.pose.position, odometry.pose.pose.orientation
    return at.x, at.y, math.atan2(2 * (turn.w * turn.z + turn.x * turn.y), 1 - 2 * (turn.y**2 + turn.z**2))


# A step takes the rover's pose and gives the next (forward speed, turning rate), or None at its end.
def turn_to(goal_rad):
    def step(pose):
        left = difference(goal_rad, pose[2])
        if abs(left) <= NEAR_RAD:
            return None
        rate = max(SLOWEST_RADPS, min(TURN_RADPS, TURN_GAIN_PER_S * abs(left)))
        return 0.0, math.copysign(rate, left)

    return step


def line(begin, goal):
    """Two steps: turn on the spot, then drive the straight line between two places."""
    (x, y), (goal_x, goal_y) = begin[:2], goal[:2]
    toward = math.atan2(goal_y - y, goal_x - x)
    cos, sin = math.cos(toward), math.sin(toward)

    def step(pose):
        left = (goal_x - pose[0]) * cos + (goal_y - pose[1]) * sin
        if left <= NEAR_M:
            return None
        beside = (pose[1] - y) * cos - (pose[0] - x) * sin
        aim = toward - math.atan(BESIDE_GAIN_RADPM * beside)
        speed = max(SLOWEST_MPS, min(FORWARD_MPS, left / SLOW_DOWN_S))
        return speed, limited(TURN_GAIN_PER_S * difference(aim, pose[2]), TURN_RADPS)

    return [turn_to(toward), step]


def best_side(box):
    """Where the side of the box looks that faces the rover best, for a box seen from the rover, and how far it looks past
    the rover."""
    toward_rover = math.atan2(-box.y_m, -box.x_m)
    past_rad = math.remainder(box.yaw_rad - toward_rover, math.pi / 2)
    return toward_rover + past_rad, past_rad


def before_box_side(pose, box):
    """The pose straight before the side of the box that faces the rover best, for a box seen from this pose."""
    side_rad, _ = best_side(box)
    x, y = box.x_m + LINES_UP_AT_M * math.cos(side_rad), box.y_m + LINES_UP_AT_M * math.sin(side_rad)
    return in_odometry(pose, (x, y, side_rad + math.pi))


def up_to_box(pose, box):
    """The goal of the straight line that ends ready to pick, for a box seen from this pose."""
    toward = math.atan2(box.y_m, box.x_m)
    run = math.hypot(box.x_m, box.y_m) - BOX_AHEAD_M
    if run < 0:
        raise RuntimeError(f"the box is too near: {box.x_m:.2f} m ahead and {box.y_m:.2f} m to the left")
    return in_odometry(pose, (run * math.cos(toward), run * math.sin(toward), toward))


class Driver(Rover):
    def __init__(self, node_name="driver", *, sim):
        super().__init__(node_name, sim=sim)
        self.pose, self.pose_at_s = None, None
        self.create_subscription(Odometry, "odometry/filtered", self.on_pose, qos_profile_sensor_data)

    def on_pose(self, message):
        self.pose = pose_of(message)
        self.pose_at_s = stamp_s(message)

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
                    self.give_up(f"the rover does not move at ({x:.2f}, {y:.2f}). Does the obstacle stop or the wheel board hold it?")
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
