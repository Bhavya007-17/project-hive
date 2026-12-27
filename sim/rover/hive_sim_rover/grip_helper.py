"""Simulation only: holds the red box in the gripper, because Gazebo cannot judge a grip.

It reads Gazebo's true places. The rover's scripts never see them: for them the box is held when the jaws say so.
"""

import math
import re
import subprocess

import rclpy
from hive_sim_arena.true_places import TruePlaces
from hive_sim_rover.rover import NAME
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from sensor_msgs.msg import JointState
from std_msgs.msg import Empty, String

BOX = "red_box"  # the only one that the model of the rover can hold
BOX_IN_GRIPPER_M = (0.0, 0.0, -0.1335)  # middle of a well gripped box below the wrist flange
OFF_M = (0.020, 0.005, 0.015)  # guess: how far off it may be along the jaws, across them and in height
GRIPPED_GAP_M = (0.124, 0.128)  # the box is 0.127 m wide
OPEN_GAP_M = 0.130  # from here on the jaws have let go
JOINT = (
    f"<parent_link>gripper_body</parent_link><child_model>{BOX}</child_model><child_link>link</child_link>"
    f"<attach_topic>/{NAME}/grip/attach</attach_topic><detach_topic>/{NAME}/grip/detach</detach_topic>"
    f"<output_topic>/{NAME}/grip/state</output_topic>"
)


def decide(held, gap_m, box_in_gripper):
    """"attach", "detach" or None for a gap between the jaws and the place of the box seen from the gripper."""
    if held:
        return "detach" if gap_m > OPEN_GAP_M else None
    between = all(abs(is_m - should_m) <= off_m for is_m, should_m, off_m in zip(box_in_gripper, BOX_IN_GRIPPER_M, OFF_M))
    return "attach" if between and GRIPPED_GAP_M[0] <= gap_m <= GRIPPED_GAP_M[1] else None


def seen_from(place, x_m, y_m, z_m):
    """A point as seen from something that stands level at this Place."""
    ahead, left = x_m - place.x_m, y_m - place.y_m
    cos, sin = math.cos(place.yaw_rad), math.sin(place.yaw_rad)
    return ahead * cos + left * sin, left * cos - ahead * sin, z_m - place.z_m


def gazebo(*command):
    done = subprocess.run(["gz", *command], capture_output=True, text=True, timeout=20)
    return done.stdout + done.stderr


def add_joint(world):
    """Gazebo's detachable joint holds the box from the moment it is added. In the model of the rover it would
    already do that at the start, and drag the box through the room while the arm goes to its first pose."""
    said = gazebo("model", "-m", NAME, "-p")
    number = re.search(r"Model: \[(\d+)\]", said)
    if not number:
        raise RuntimeError(f"Gazebo does not know {NAME}: {said}")
    plugin = f'name: "gz::sim::systems::DetachableJoint", filename: "gz-sim-detachable-joint-system", innerxml: "{JOINT}"'
    said = gazebo(
        *("service", "-s", f"/world/{world}/entity/system/add", "--timeout", "10000"),
        *("--reqtype", "gz.msgs.EntityPlugin_V", "--reptype", "gz.msgs.Boolean"),
        *("--req", f"entity {{id: {number[1]}}}, plugins {{{plugin}}}"),
    )
    if "data: true" not in said:
        raise RuntimeError(f"Gazebo did not add the joint that holds the box: {said}")


class GripHelper(Node):
    def __init__(self):
        super().__init__("grip_helper", namespace=NAME)
        self.world = self.declare_parameter("world", "hive_arena").value
        self.truth = TruePlaces(self.world)
        self.gap_m = None
        self.joint_added = False
        self.held = False
        self.orders = {name: self.create_publisher(Empty, f"grip/{name}", 1) for name in ("attach", "detach")}
        self.create_subscription(String, "grip/state", self.on_state, 10)
        self.create_subscription(JointState, "joint_states", self.on_joints, 10)
        self.create_timer(0.05, self.look)

    def on_state(self, message):
        self.held = message.data == "attached"
        self.get_logger().info(f"{BOX}: {message.data}")

    def on_joints(self, message):
        if "gripper_joint" in message.name:
            self.gap_m = message.position[message.name.index("gripper_joint")]

    def look(self):
        rover, gripper, box = (self.truth.of(name) for name in (NAME, "gripper_body", BOX))
        if None in (rover, gripper, box, self.gap_m):
            return
        # a link's place is given as seen from its model
        box_in_gripper = seen_from(gripper, *seen_from(rover, box.x_m, box.y_m, box.z_m))
        order = decide(self.held, self.gap_m, box_in_gripper)
        if order == "attach" and not self.joint_added:
            add_joint(self.world)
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


if __name__ == "__main__":
    main()
