"""A helper for tests and measurements, not the brain of the robot. seen/box and seen/deck exist only in the simulation.

It is what the rover can do with a box and a deck that it sees: drive up to the box, and set a held box on the deck of a
mule that stands before it. Picking is in picker.py. Every ability stands for itself, and none knows a place in the room.

They need the places of box and deck as seen from the rover: PoseStamped in base_link on seen/box and seen/deck. The grip
helper sends them from Gazebo's true places. The real rover has no such topics: there a program that looks at the
pictures has to find both."""

import math

from geometry_msgs.msg import PoseStamped
from hive_sim_rover.bench import ROVER_FRONT_M
from hive_sim_rover.picker import BOX_M, Box, Deck, Picker
from hive_sim_rover.planned_arm import rounded
from hive_sim_rover.route import (
    LINED_UP_RAD,
    Driver,
    before_box_side,
    best_side,
    line,
    turn_to,
    up_to_box,
)
from rclpy.time import Time

LOOK_S = 1.0  # guess: so long the rover looks before it says that nothing is there
LINE_UPS = 3  # guess: so often the rover may drive to the place before the box until it stands square to it
GAP_M = (0.050, 0.095)  # site/notes/rover.md, between the rover and the front edge of the deck
BOX_OFF_M, BOX_HEIGHT_OFF_M = 0.015, 0.005  # guess: the box has to stand on the deck like this


def check_gap(deck):
    gap_m = deck.x_m - ROVER_FRONT_M
    if not GAP_M[0] <= gap_m <= GAP_M[1]:
        raise RuntimeError(f"the mule's deck is {gap_m * 1000:.0f} mm before the rover, allowed are 50 to 95 mm")


class Loader(Driver, Picker):
    def __init__(self, node_name="loader", *, sim):
        super().__init__(node_name, sim=sim)
        self.seen = {}
        for name in ("box", "deck"):
            self.create_subscription(PoseStamped, f"seen/{name}", lambda message, name=name: self.seen.update({name: message}), 1)

    def wait_until_ready(self, limit_s=60):
        """Without a sender a look would find nothing, and that would pass for "nothing is in sight"."""
        super().wait_until_ready(limit_s)
        if not self.wait(lambda: all(self.count_publishers(f"seen/{name}") for name in ("box", "deck")), limit_s):
            raise RuntimeError("nobody sends seen/box and seen/deck. Does the grip helper run?")

    def look_for(self, name):
        """x, y, z and yaw of the box or the deck, seen after this call began. None when it is not in sight. Raises when
        nobody sends its place any more, because then nobody knows whether it is in sight."""
        asked_s = self.now_s()

        def is_new():
            return name in self.seen and Time.from_msg(self.seen[name].header.stamp).nanoseconds / 1e9 > asked_s

        if not self.wait(is_new, LOOK_S):
            if not self.count_publishers(f"seen/{name}"):
                raise RuntimeError(f"nobody sends seen/{name} any more. Has the grip helper ended?")
            return None
        at, turn = self.seen[name].pose.position, self.seen[name].pose.orientation
        return at.x, at.y, at.z, 2 * math.atan2(turn.z, turn.w)

    def look_for_box(self):
        seen = self.look_for("box")
        if not seen:
            raise RuntimeError("the red box is not in sight")
        x, y, _, yaw = seen
        return Box(x, y, yaw)

    def follow(self, way):
        if not self.is_folded():
            stands = rounded({joint: self.position[joint] for joint in self.folded})
            raise RuntimeError(f"the arm is not folded, so the rover does not drive. It stands at {stands}")
        super().follow(way)

    def line_up(self):
        """Drives to the place straight before the best side of the box. Returns the box as seen from there."""
        box = self.look_for_box()
        for _ in range(LINE_UPS):
            goal = before_box_side(self.pose, box)
            self.follow([*line(self.pose, goal), turn_to(goal[2])])
            box = self.look_for_box()
            _, past_rad = best_side(box)
            if abs(past_rad) <= LINED_UP_RAD:
                return box
        raise RuntimeError(f"the rover does not get square to the box, its side still looks {past_rad:+.2f} rad past the rover")

    def drive_up_to_box(self):
        """Ends where the arm reaches the box. Returns the box as seen from there."""
        box = self.line_up()
        self.follow(line(self.pose, up_to_box(self.pose, box)))
        return self.look_for_box()

    def load(self):
        """Sets the held box on the deck of the mule that stands before the rover."""
        self.empty_scene(jaws_too=False)
        seen = self.look_for("deck")
        if not seen:
            raise RuntimeError("no mule in sight")
        deck = Deck(*seen)
        check_gap(deck)
        self.check_held("before loading")
        self.place(deck)
        self.fold_arm()
        self.forget_deck()
        self.check_on(deck)

    def check_on(self, deck):
        seen = self.look_for("box")
        if not seen:
            raise RuntimeError("the box is not in sight after loading")
        x, y, z, _ = seen
        off_m, too_high_m = math.dist((x, y), deck.box_place()), z - BOX_M / 2 - deck.z_m
        if off_m > BOX_OFF_M or abs(too_high_m) > BOX_HEIGHT_OFF_M:
            raise RuntimeError(f"the box is not on its place: {off_m * 1000:.0f} mm beside it, {too_high_m * 1000:+.0f} mm over the deck")
