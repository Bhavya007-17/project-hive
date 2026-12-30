"""Fetches the red box and loads it on the mule. Drives, picks and sets down.

The rough way goes by odometry. For the last centimeters the script needs the places of box and deck as seen from the
rover: PoseStamped in base_link on seen/box and seen/deck. In the simulation the grip helper sends them."""

import math

from geometry_msgs.msg import PoseStamped
from hive_sim_arena.rooms import ROVER_HANDOFF
from hive_sim_rover.picker import BOX_M, CARRY_OVER_DECK_M, Box, Deck, Picker
from hive_sim_rover.route import (
    BEFORE_HANDOFF,
    Driver,
    beside_deck,
    line,
    turn_to,
    up_to_box,
    way_before_handoff,
    way_to_box,
)
from rclpy.time import Time

LOOK_S = 1.0  # guess: so long the rover looks before it says that nothing is there
BOX_OFF_M, BOX_HEIGHT_OFF_M = 0.015, 0.005  # guess: the box has to stand on the deck like this. 15 mm more and it leaves its zone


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
        """x, y, z and yaw of the box or the deck, seen after this call began. None when it is not in sight."""
        asked_s = self.now_s()

        def is_new():
            return name in self.seen and Time.from_msg(self.seen[name].header.stamp).nanoseconds / 1e9 > asked_s

        if not self.wait(is_new, LOOK_S):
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
            raise RuntimeError("the arm is not folded, so the rover does not drive")
        super().follow(way)

    def fetch(self, rough_box):
        """From the start to the box, and with the box to the handoff place."""
        self.follow(way_to_box(rough_box))
        self.follow(line(self.pose, up_to_box(self.pose, self.look_for_box())))
        self.pick(self.look_for_box())
        self.fold_arm()
        self.follow(way_before_handoff(rough_box))
        self.back_to_handoff()
        self.check_held("at the handoff place")

    def back_to_handoff(self):
        """Beside the mule when it is there already. Otherwise to the agreed place, and the mule comes to the rover."""
        seen = self.look_for("deck")
        if not seen:
            self.get_logger().info("no mule in sight, the rover takes the agreed place")
            self.follow(line(BEFORE_HANDOFF, ROVER_HANDOFF, backward=True))
            return
        free, _ = beside_deck(self.pose, Deck(*seen))
        self.follow([*line(self.pose, free), turn_to(free[2])])
        seen = self.look_for("deck")  # the turns have moved the rover more than its odometry knows
        if not seen:
            raise RuntimeError("the deck is no longer in sight")
        free, beside = beside_deck(self.pose, Deck(*seen))
        self.follow(line(free, beside, backward=True))

    def load(self):
        """Sets the held box on the deck of the mule beside the standing rover."""
        seen = self.look_for("deck")
        if not seen:
            raise RuntimeError("no mule in sight")
        deck = Deck(*seen)
        self.check_held("before loading")
        over = self.over_deck(deck, CARRY_OVER_DECK_M)
        self.show_deck(deck)
        self.swing(over["joint_1"], over["joint_4"])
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
