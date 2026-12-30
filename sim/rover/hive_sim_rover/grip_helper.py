"""Simulation only: holds the red box in the gripper, because Gazebo cannot judge a grip, and stands in for seeing.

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
from hive_sim_arena.true_places import Place, TruePlaces
from hive_sim_rover.bench import DECK_HEIGHT_M
from hive_sim_rover.rover import NAME
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.qos import qos_profile_action_status_default
from rclpy.time import Time
from sensor_msgs.msg import JointState
from std_msgs.msg import Empty, String

BOX = "red_box"  # the only one that the model of the rover can hold
MULE = "mule_01"
DECK_FRONT_M = 0.254  # from the middle of the mule to the front edge of its deck, as in mule_description
SEEN_WITHIN_M = 1.0  # guess
BOX_IN_GRIPPER_M = (0.138, 0.0, 0.0)  # middle of a well gripped box ahead of joint_5, as in rover_description
OFF_M = (0.015, 0.005, 0.015)  # guess: how far off it may be along the jaws, across them and in height
GRIPPED_GAP_M = (0.124, 0.128)  # the box is 0.127 m wide
OPEN_GAP_M = 0.130  # from here on the jaws have let go
JOINT = (
    f"<parent_link>gripper_body</parent_link><child_model>{BOX}</child_model><child_link>link</child_link>"
    f"<attach_topic>/{NAME}/grip/attach</attach_topic><detach_topic>/{NAME}/grip/detach</detach_topic>"
    f"<output_topic>/{NAME}/grip/state</output_topic>"
)


def has_ended(goals):
    """Whether the jaws have done the newest of their goals."""
    newest = max(goals, key=lambda goal: (goal.goal_info.stamp.sec, goal.goal_info.stamp.nanosec), default=None)
    return newest is not None and newest.status == GoalStatus.STATUS_SUCCEEDED


def decide(held, ended, gap_m, box_in_gripper):
    """"attach", "detach" or None for a gap between the jaws and the place of the box seen from the gripper.

    The controller ends a grip when the jaws stand still at the box. Only then the box may be attached: jaws that press on
    a box that is already fixed to the gripper can tremble without end in Gazebo, and the grip counts as failed."""
    if held:
        return "detach" if gap_m > OPEN_GAP_M else None
    between = all(abs(is_m - should_m) <= off_m for is_m, should_m, off_m in zip(box_in_gripper, BOX_IN_GRIPPER_M, OFF_M))
    return "attach" if ended and between and GRIPPED_GAP_M[0] <= gap_m <= GRIPPED_GAP_M[1] else None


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


def add_joint(world, number):
    """Gazebo's detachable joint holds the box from the moment it is added. In the model of the rover it would
    already do that at the start, and drag the box through the room while the arm goes to its first pose."""
    plugin = f'name: "gz::sim::systems::DetachableJoint", filename: "gz-sim-detachable-joint-system", innerxml: "{JOINT}"'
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
        self.joint_added = False
        self.held = False
        self.orders = {name: self.create_publisher(Empty, f"grip/{name}", 1) for name in ("attach", "detach")}
        self.seen = {}  # the topics for the scripts, made when the rover's number is known
        self.create_subscription(String, "grip/state", self.on_state, 10)
        self.create_subscription(JointState, "joint_states", self.on_joints, 10)
        goals = "gripper_controller/gripper_cmd/_action/status"
        self.create_subscription(GoalStatusArray, goals, self.on_goals, qos_profile_action_status_default)
        self.create_timer(0.05, self.look)

    def on_state(self, message):
        self.held = message.data == "attached"
        self.get_logger().info(f"{BOX}: {message.data}")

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
        rover, gripper, box, mule = (self.truth.of(name) for name in (NAME, "gripper_body", BOX, MULE))
        if at_s == self.looked_at_s:
            return
        self.looked_at_s = at_s
        if rover and not self.number:
            self.number = rover_number()
            # A script takes these topics for the sign that somebody sends, and the question above stops this program.
            self.seen = {name: self.create_publisher(PoseStamped, f"seen/{name}", 1) for name in ("box", "deck")}
        if rover and box:
            self.show("box", sight(rover, box), at_s)
        if rover and mule:
            self.show("deck", sight(rover, deck_edge(mule)), at_s)
        if None in (rover, gripper, box, self.gap_m):
            return
        # a link's place is given as seen from its model
        box_in_gripper = seen_from(gripper, *seen_from(rover, box.x_m, box.y_m, box.z_m))
        order = decide(self.held, self.ended, self.gap_m, box_in_gripper)
        if order == "attach" and not self.joint_added:
            add_joint(self.world, self.number)
            self.joint_added = self.held = True
            self.get_logger().info(f"{BOX}: held for the first time")
        elif order:
            self.orders[order].publish(Empty())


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
