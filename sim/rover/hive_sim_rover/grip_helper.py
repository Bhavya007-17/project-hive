"""Simulation only: holds the box between the jaws, because Gazebo cannot judge a grip, and stands in for seeing.

It holds whichever box is there: a rover that takes a gray box by mistake has a gray box in its jaws.

While the rover drives, it holds nothing: a box in the jaws falls out. This is a rule that Bhavya set for the simulation,
not a measurement of a real grip.

It reads Gazebo's true places. In place of the wrist camera it tells the rover's scripts where the red box and the front
edge of the mule's deck are, only as seen from the rover and only near it, never a place in the room. Whether the box is
held the scripts learn from the jaws alone.
"""

import math
import re
import subprocess

import rclpy
from action_msgs.msg import GoalStatus, GoalStatusArray
from geometry_msgs.msg import PoseStamped
from hive_sim_arena.rooms import BOX_NAMES
from hive_sim_arena.true_places import Place, TruePlaces
from hive_sim_rover.bench import DECK_HEIGHT_M
from hive_sim_rover.rover import NAME
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.qos import qos_profile_action_status_default, qos_profile_sensor_data
from rclpy.time import Time
from sensor_msgs.msg import JointState
from std_msgs.msg import Empty, String

BOX = "red_box"  # the only one whose place it tells
MULE = "mule_01"
DECK_FRONT_M = 0.254  # from the middle of the mule to the front edge of its deck, as in mule_description
SEEN_WITHIN_M = 1.0  # guess
BOX_IN_GRIPPER_M = (0.138, 0.0, 0.0)  # middle of a well gripped box ahead of joint_5, as in rover_description
OFF_M = (0.015, 0.005, 0.015)  # guess: how far off it may be along the jaws, across them and in height
GRIPPED_GAP_M = (0.124, 0.128)  # the box is 0.127 m wide
OPEN_GAP_M = 0.130  # from here on the jaws have let go
STILL_MPS, STILL_RADPS = 0.005, 0.017  # M-still and M-still-yaw in contracts/executive/lists.json: below both the rover stands


def joint(box):
    """Each box has a joint and two orders of its own. What became of an order comes on one topic for all."""
    return (
        f"<parent_link>gripper_body</parent_link><child_model>{box}</child_model><child_link>link</child_link>"
        f"<attach_topic>/{NAME}/grip/{box}/attach</attach_topic><detach_topic>/{NAME}/grip/{box}/detach</detach_topic>"
        f"<output_topic>/{NAME}/grip/state</output_topic>"
    )


def has_ended(goals):
    """Whether the jaws have done the newest of their goals."""
    newest = max(goals, key=lambda goal: (goal.goal_info.stamp.sec, goal.goal_info.stamp.nanosec), default=None)
    return newest is not None and newest.status == GoalStatus.STATUS_SUCCEEDED


def speed(before, now, time_s):
    """How fast something drives and turns between two of its Places."""
    way_m, turned_rad = math.dist(now[:2], before[:2]), math.remainder(now.yaw_rad - before.yaw_rad, math.tau)
    return way_m / time_s, abs(turned_rad) / time_s


def drives(forward_mps, turn_radps):
    return forward_mps >= STILL_MPS or turn_radps >= STILL_RADPS


def is_between_jaws(box_in_gripper):
    return all(abs(is_m - should_m) <= off_m for is_m, should_m, off_m in zip(box_in_gripper, BOX_IN_GRIPPER_M, OFF_M))


def decide(held, may_hold, ended, gap_m, box_in_gripper):
    """"attach", "detach" or None for a gap between the jaws and the place of the box seen from the gripper.
    may_hold: the rover stands, and since it last dropped the box the jaws have been open.

    The controller ends a grip when the jaws stand still at the box. Only then the box may be attached: jaws that press on
    a box that is already fixed to the gripper can tremble without end in Gazebo, and the grip counts as failed."""
    if held:
        return "detach" if gap_m > OPEN_GAP_M or not may_hold else None
    gripped = ended and GRIPPED_GAP_M[0] <= gap_m <= GRIPPED_GAP_M[1]
    return "attach" if may_hold and gripped and is_between_jaws(box_in_gripper) else None


def seen_from(place, x_m, y_m, z_m):
    """A point as seen from something that stands level at this Place."""
    ahead, left = x_m - place.x_m, y_m - place.y_m
    cos, sin = math.cos(place.yaw_rad), math.sin(place.yaw_rad)
    return ahead * cos + left * sin, left * cos - ahead * sin, z_m - place.z_m


def deck_edge(mule):
    """The middle of the deck's front edge. Its yaw points from the edge over the deck."""
    x_m, y_m = mule.x_m + DECK_FRONT_M * math.cos(mule.yaw_rad), mule.y_m + DECK_FRONT_M * math.sin(mule.yaw_rad)
    return Place(x_m, y_m, mule.z_m + DECK_HEIGHT_M, mule.yaw_rad + math.pi, mule.tilt_rad)


def sight(rover, place):
    """x, y, z and yaw of a place as seen from the rover, or None when it is too far away."""
    x_m, y_m, z_m = seen_from(rover, place.x_m, place.y_m, place.z_m)
    if math.hypot(x_m, y_m) > SEEN_WITHIN_M:
        return None
    return x_m, y_m, z_m, math.remainder(place.yaw_rad - rover.yaw_rad, math.tau)


def gazebo(*command):
    done = subprocess.run(["gz", *command], capture_output=True, text=True, timeout=20)
    return done.stdout + done.stderr


def rover_number():
    said = gazebo("model", "-m", NAME, "-p")
    number = re.search(r"Model: \[(\d+)\]", said)
    if not number:
        raise RuntimeError(f"Gazebo does not know {NAME}: {said}")
    return number[1]


def add_joint(world, number, box):
    """Gazebo's detachable joint holds the box from the moment it is added. In the model of the rover it would
    already do that at the start, and drag the box through the room while the arm goes to its first pose. Adding it takes
    about 0.4 s, and the arm lifts sooner than that after the end of a grip. So the helper adds it while the jaws close for
    the first time around this box, when box and arm rest, and lets go at once."""
    plugin = f'name: "gz::sim::systems::DetachableJoint", filename: "gz-sim-detachable-joint-system", innerxml: "{joint(box)}"'
    said = gazebo(
        *("service", "-s", f"/world/{world}/entity/system/add", "--timeout", "10000"),
        *("--reqtype", "gz.msgs.EntityPlugin_V", "--reptype", "gz.msgs.Boolean"),
        *("--req", f"entity {{id: {number}}}, plugins {{{plugin}}}"),
    )
    if "data: true" not in said:
        raise RuntimeError(f"Gazebo did not add the joint that holds the box: {said}")


class GripHelper(Node):
    def __init__(self):
        super().__init__("grip_helper", namespace=NAME)
        self.world = self.declare_parameter("world", "hive_arena").value
        self.truth = TruePlaces(self.world)
        self.looked_at_s = None  # the time of the places that were used last
        self.number = None  # of the rover in Gazebo, asked for before the first grip, because it takes a while
        self.gap_m = None
        self.ended = False
        self.box = None  # the one between the jaws, or the last one that was there
        self.joints_added = set()
        self.joints_ready = set()  # the boxes whose joint has let go once after it was added
        self.held = False
        self.dropped = False  # the rover has driven with the box, and the jaws have not been open since
        self.rover_before = None  # its last place
        self.orders = {
            (box, order): self.create_publisher(Empty, f"grip/{box}/{order}", 1)
            for box in BOX_NAMES
            for order in ("attach", "detach")
        }
        self.seen = {}  # the topics for the scripts, made when the rover's number is known
        self.create_subscription(String, "grip/state", self.on_state, 10)
        self.create_subscription(JointState, "joint_states", self.on_joints, qos_profile_sensor_data)
        goals = "gripper_controller/gripper_cmd/_action/status"
        self.create_subscription(GoalStatusArray, goals, self.on_goals, qos_profile_action_status_default)
        self.create_timer(0.05, self.look)

    def on_state(self, message):
        """Only the joint of the box between the jaws gets orders, so the answer is about this box."""
        if self.box not in self.joints_ready:
            if message.data == "detached":
                self.joints_ready.add(self.box)
            else:
                self.orders[self.box, "detach"].publish(Empty())
            return
        self.held = message.data == "attached"
        self.get_logger().info(f"{self.box}: {message.data}")

    def on_goals(self, message):
        self.ended = has_ended(message.status_list)

    def on_joints(self, message):
        if "gripper_joint" in message.name:
            self.gap_m = message.position[message.name.index("gripper_joint")]

    def show(self, name, seen, at_s):
        if not seen:
            return
        message = PoseStamped()
        message.header.stamp = Time(seconds=at_s).to_msg()
        message.header.frame_id = f"{NAME}/base_link"
        at, turn = message.pose.position, message.pose.orientation
        at.x, at.y, at.z, yaw_rad = seen
        turn.z, turn.w = math.sin(yaw_rad / 2), math.cos(yaw_rad / 2)
        self.seen[name].publish(message)

    def look(self):
        """Uses each of Gazebo's messages once. A place carries the time at which it was true, not the time of sending."""
        at_s = self.truth.at_s  # before the places, so that it is never newer than they are
        rover, gripper, mule = (self.truth.of(name) for name in (NAME, "gripper_body", MULE))
        boxes = {name: place for name in BOX_NAMES if (place := self.truth.of(name))}
        if at_s == self.looked_at_s:
            return
        time_s, self.looked_at_s = at_s - (self.looked_at_s or 0.0), at_s
        if rover and not self.number:
            self.number = rover_number()
            # A script takes these topics for the sign that somebody sends, and the question above stops this program.
            self.seen = {name: self.create_publisher(PoseStamped, f"seen/{name}", 1) for name in ("box", "deck")}
        if rover and BOX in boxes:
            self.show("box", sight(rover, boxes[BOX]), at_s)
        if rover and mule:
            self.show("deck", sight(rover, deck_edge(mule)), at_s)
        before, self.rover_before = self.rover_before, rover
        if None in (rover, before, gripper, self.gap_m):
            return
        # a link's place is given as seen from its model
        in_gripper = {name: seen_from(gripper, *seen_from(rover, box.x_m, box.y_m, box.z_m)) for name, box in boxes.items()}
        if not self.held:
            self.box = next((name for name, at in in_gripper.items() if is_between_jaws(at)), self.box)
        if self.box not in in_gripper:
            return
        forward_mps, turn_radps = speed(before, rover, time_s)
        moves = drives(forward_mps, turn_radps)
        if self.gap_m > OPEN_GAP_M:
            self.dropped = False
        elif self.held and moves and not self.dropped:
            self.dropped = True
            self.get_logger().error(
                f"{self.box}: DROPPED. The rover drives while it holds the box ({forward_mps:.3f} m/s, {turn_radps:.3f} rad/s), "
                "so the box falls. The jaws can hold it again after they have opened and gripped again"
            )
        closes_on_box = self.gap_m <= OPEN_GAP_M and is_between_jaws(in_gripper[self.box])
        if self.box not in self.joints_added and not moves and closes_on_box:
            add_joint(self.world, self.number, self.box)
            self.joints_added.add(self.box)
        order = decide(self.held, not (moves or self.dropped), self.ended, self.gap_m, in_gripper[self.box])
        if order and self.box in self.joints_ready:
            self.orders[self.box, order].publish(Empty())


def main():
    rclpy.init()
    helper = GripHelper()
    try:
        with helper.truth:
            rclpy.spin(helper)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        helper.destroy_node()
        rclpy.try_shutdown()  # Ctrl+C has done it already


if __name__ == "__main__":
    main()
