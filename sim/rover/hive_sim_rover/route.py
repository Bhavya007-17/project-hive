"""Drives the rover from its start to the red box and from there beside the mule.

The rough way goes by odometry/filtered alone. Its goals come from the written room and the agreed places in
hive_sim_arena.rooms. The rover turns on the spot and drives straight lines. The odometry is off by 5 to 8 cm after the
turns, so the last part, up to the box and beside the deck, goes by the places of box and deck as seen from the rover."""

import math

from hive_sim_arena.rooms import ROVER_HANDOFF, ROVER_PARKED, ROVER_START
from hive_sim_rover.bench import HANDOFF_GAP_M, ROVER_LEFT_SIDE_M
from hive_sim_rover.rover import WHEELS, Rover
from nav_msgs.msg import Odometry
from rclpy.time import Time

FORWARD_MPS, BACKWARD_MPS, TURN_RADPS = 0.3, 0.1, 0.75  # docs/notes/rover.md and the limits of the wheel controller
SLOWEST_MPS = 0.06  # guess: under 0.05 the obstacle stop takes its wider zone for turning
SLOWEST_RADPS = 0.1  # guess
SLOW_DOWN_S = 1.0  # guess: this long before the end the rover starts to slow down
TURN_GAIN_PER_S = 2.0  # guess
BESIDE_GAIN_RADPM = 1.5  # guess: how much the rover aims back at its line for each meter beside it
BEFORE_BOX_M = 0.55  # guess, base_link to the middle of the box: its corner stays 0.17 m ahead of the stop zone
# Where the box is seen when the rover stands ready to pick. The arm reaches 0.411 m from its axis, and in any turn of
# the box its corner stays outside the stop zone, which ends 0.288 m ahead. The rover stops up to NEAR_M early.
BOX_AHEAD_M, BOX_LEFT_M = 0.38, 0.06  # guess
# Beside the mule the rover has no room to turn. Here it has, and from here it backs straight to the handoff place.
BEFORE_HANDOFF = (ROVER_HANDOFF[0], ROVER_HANDOFF[1] + 0.75, ROVER_HANDOFF[2])  # guess
NEAR_M, NEAR_RAD = 0.02, 0.02  # guess
HELD_S = 3.0  # guess: so long without moving 0.01 m or 0.01 rad, and something holds the rover
OLD_POSE_S = 0.5  # guess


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


def before_box(box):
    """The place on the free lane from the parking spot to the red box where driving by odometry ends."""
    x, y = ROVER_PARKED[:2]
    share = 1 - BEFORE_BOX_M / math.dist((x, y), box)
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


def way_before_handoff(box):
    """Backward to the parking spot first, because only the lane is free of other boxes."""
    back = line(before_box(box), ROVER_PARKED, backward=True)
    return [*back, *line(ROVER_PARKED, BEFORE_HANDOFF), turn_to(BEFORE_HANDOFF[2])]


def up_to_box(pose, box):
    """The goal of the straight line that ends ready to pick, for a box seen from this pose."""
    far = math.hypot(box.x_m, box.y_m)
    run = math.sqrt(far**2 - BOX_LEFT_M**2) - BOX_AHEAD_M
    if run < 0:
        raise RuntimeError(f"the box is too near: {box.x_m:.2f} m ahead and {box.y_m:.2f} m to the left")
    toward = math.atan2(box.y_m, box.x_m) - math.asin(BOX_LEFT_M / far)
    return in_room(pose, (run * math.cos(toward), run * math.sin(toward), toward))


def beside_deck(pose, deck):
    """Two places for a deck seen from this pose: the one with room to turn, and the one beside the deck."""
    x, y, over = in_room(pose, (deck.x_m, deck.y_m, deck.yaw_rad))
    out, heading = ROVER_LEFT_SIDE_M + HANDOFF_GAP_M, over - math.pi / 2
    beside = x - out * math.cos(over), y - out * math.sin(over), heading
    run = math.dist(BEFORE_HANDOFF[:2], ROVER_HANDOFF[:2])
    return (beside[0] + run * math.cos(heading), beside[1] + run * math.sin(heading), heading), beside


class Driver(Rover):
    def __init__(self, node_name="driver", *, sim, start=ROVER_START):
        super().__init__(node_name, sim=sim)
        self.start = start
        self.pose, self.pose_at_s = None, None
        self.create_subscription(Odometry, "odometry/filtered", self.on_pose, 10)

    def on_pose(self, message):
        at, turn = message.pose.pose.position, message.pose.pose.orientation
        yaw = math.atan2(2 * (turn.w * turn.z + turn.x * turn.y), 1 - 2 * (turn.y**2 + turn.z**2))
        self.pose = in_room(self.start, (at.x, at.y, yaw))
        self.pose_at_s = Time.from_msg(message.header.stamp).nanoseconds / 1e9

    def follow(self, way):
        """Drives all steps of a way. Raises when the rover is held or no longer knows its place."""
        if not self.wait(lambda: self.pose, 10):
            raise RuntimeError("odometry/filtered is silent")
        for step in way:
            moved, moved_at_s = self.pose, self.timer_s()
            while command := step(self.pose):
                if self.now_s() - self.pose_at_s > OLD_POSE_S:
                    self.stop()
                    raise RuntimeError(f"odometry/filtered is silent for more than {OLD_POSE_S} s")
                if math.dist(self.pose[:2], moved[:2]) > 0.01 or abs(difference(self.pose[2], moved[2])) > 0.01:
                    moved, moved_at_s = self.pose, self.timer_s()
                elif self.timer_s() - moved_at_s > HELD_S:
                    self.stop()
                    x, y, _ = self.pose
                    raise RuntimeError(f"the rover does not move at ({x:.2f}, {y:.2f}). Does the obstacle stop hold it?")
                self.send(*command)
            self.stop()

    def stop(self):
        self.drive_until(lambda: all(abs(self.velocity[wheel]) < 0.02 for wheel in WHEELS), 0, 0, 2.0)
