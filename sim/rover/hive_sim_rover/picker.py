"""Lifts a box off the floor and sets it on a deck, planned by MoveIt. The places of box and deck are given.

The jaws stay level and come from the front. The arm cannot turn its hand to the side, so a side of the box has to look
toward the arm. All heights are those of the grip point, which is the middle of a held box."""

import math
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

import rclpy
from ament_index_python.packages import get_package_share_directory
from geometry_msgs.msg import Pose
from hive_sim_rover.planned_arm import PlannedArm
from moveit_msgs.msg import AttachedCollisionObject, CollisionObject, PlanningScene
from moveit_msgs.srv import ApplyPlanningScene
from shape_msgs.msg import SolidPrimitive

BOX_M = 0.127
FREE_POSE_M = (0.28, 0.38)  # guess: reach and height where the arm can turn, over the wheels and a deck, also with a box
# From above the box down to its middle. The jaws come down around it, because the arm cannot come level from behind: the
# rover's own body is in the way. In these steps they sway less than 2 mm, in one straight joint motion it would be 15 mm.
DOWN_TO_BOX_M = (0.18, 0.15, 0.12, 0.09, BOX_M / 2)  # guess: over the first height the jaws are free of the box
# So far a side of the box may be turned away from the arm. Measured in the simulation: the jaws turn the box only a little and
# stop at a gap of 127.6 mm when it was turned by 0.03 rad, and of 128.1 mm at 0.04 rad, which is wider than HELD_GAP_M.
SQUARE_RAD = 0.035
CARRY_OVER_DECK_M = 0.030  # guess: free space between box and deck on the way
RELEASE_OVER_DECK_M = 0.003  # guess: the box falls the last bit instead of being pressed on the deck
OFF_BOX_M = 0.0985  # guess: so far the open jaws go back from a box that stands, 15 mm more than they need
# The middle of the mule's cargo zone. The notes of rover and mule want the box 15 mm inside the zone, 0.129 m behind the edge.
# With this arm that would be a reach of 0.25 m, and the open jaws could not go back from the box afterwards.
BOX_BEHIND_EDGE_M = 0.254
DECK_SIZE_M = (0.60, 0.40)  # along the front edge and behind it, for the collision check
# Jaws
OPEN_GAP_M = 0.140  # guess: 1 mm less than fully open, which is 141 mm in contracts/package/examples/package--rover-01.json
GRIP_GAP_M = 0.117  # guess: 10 mm less than the box, so the jaws press and stop at the box
HELD_GAP_M = (BOX_M - 0.003, BOX_M + 0.001)  # site/notes/rover.md, gap window
GAP_ERROR_M = 0.001  # goal_tolerance of the gripper in controllers.yaml, a guess there
FOLDED_ERROR_RAD = 0.05  # guess


def folded_arm():
    """The joints of the folded arm. They stand in one place, next to what may touch what."""
    file = Path(get_package_share_directory("rover_bringup")) / "config" / "rover.srdf"
    joints = ET.parse(file).getroot().find("group_state[@name='folded']")
    return {joint.get("name"): float(joint.get("value")) for joint in joints}


@dataclass(frozen=True)
class Box:
    x_m: float
    y_m: float
    yaw_rad: float = 0.0


@dataclass(frozen=True)
class Deck:
    """Middle of the front edge, seen from the rover. The yaw points from the edge over the deck."""

    x_m: float
    y_m: float
    z_m: float
    yaw_rad: float

    def behind_edge(self, distance_m):
        return self.x_m + distance_m * math.cos(self.yaw_rad), self.y_m + distance_m * math.sin(self.yaw_rad)

    def box_place(self):
        return self.behind_edge(BOX_BEHIND_EDGE_M)


class Picker(PlannedArm):
    def __init__(self, node_name="pick_box", *, sim):
        super().__init__(node_name, sim=sim)
        self.scene = self.create_client(ApplyPlanningScene, "apply_planning_scene")
        self.folded = folded_arm()
        self.stalled = None  # whether something stopped the jaws when they closed last. None: another program closed them

    def wait_until_ready(self, limit_s=60):
        super().wait_until_ready(limit_s)
        if not self.wait(self.scene.service_is_ready, limit_s):
            raise RuntimeError("move_group takes no changes of its scene")

    # ----- jaws -----

    def open_jaws(self):
        self.new_joints()
        if self.position["gripper_joint"] < OPEN_GAP_M - GAP_ERROR_M:
            self.plan_and_move("gripper", {"gripper_joint": OPEN_GAP_M})
        if self.position["gripper_joint"] < OPEN_GAP_M - GAP_ERROR_M:
            raise RuntimeError(f"the jaws are only {self.position['gripper_joint'] * 1000:.1f} mm open")

    def close_on_box(self):
        self.close_jaws()
        self.check_held("after closing the jaws")

    def close_jaws(self):
        """Not through MoveIt, because it keeps the gripper's own result for itself."""
        self.stalled = self.move_gripper(GRIP_GAP_M).stalled

    def gap_fits_a_box(self):
        self.new_joints()
        return HELD_GAP_M[0] <= self.position["gripper_joint"] <= HELD_GAP_M[1]

    def holds(self):
        """A box stops the jaws, and it does so at its own width. The driver of the real gripper sends no force."""
        if self.gap_fits_a_box() and self.stalled is None:
            self.close_jaws()
        return self.gap_fits_a_box() and self.stalled

    def check_held(self, when):
        if not self.holds():
            gap_mm = self.position["gripper_joint"] * 1000
            stopped = "something stopped" if self.stalled else "nothing stopped"
            raise RuntimeError(f"no box between the jaws {when}: gap {gap_mm:.1f} mm, {stopped} them")

    # ----- what MoveIt has to know about -----

    def change_scene(self, scene):
        scene.is_diff = True
        scene.robot_state.is_diff = True
        answer = self.scene.call_async(ApplyPlanningScene.Request(scene=scene))
        if not self.wait(answer.done, 10) or not answer.result().success:  # guess
            raise RuntimeError("MoveIt did not take the change of its scene")

    def empty_scene(self, jaws_too):
        """A script that ended with an error may have left the deck or the box behind. An empty id means all things."""
        everything = CollisionObject(operation=CollisionObject.REMOVE)
        scene = PlanningScene()
        scene.world.collision_objects = [everything]
        if jaws_too:
            scene.robot_state.attached_collision_objects = [AttachedCollisionObject(object=everything)]
        self.change_scene(scene)

    def show_deck(self, deck):
        long, deep = DECK_SIZE_M
        x, y = deck.behind_edge(deep / 2)
        block = solid("deck", "base_link", (deep, long, deck.z_m), (x, y, deck.z_m / 2), deck.yaw_rad)
        scene = PlanningScene()
        scene.world.collision_objects = [block]
        self.change_scene(scene)

    def forget_deck(self):
        """MoveIt keeps the deck where it stands seen from the rover, so it has to go before the rover drives."""
        scene = PlanningScene()
        scene.world.collision_objects = [CollisionObject(id="deck", operation=CollisionObject.REMOVE)]
        self.change_scene(scene)

    def show_box_in_jaws(self):
        box = solid("box", "gripper", (BOX_M,) * 3, (0.0, 0.0, 0.0))
        scene = PlanningScene()
        scene.robot_state.attached_collision_objects = [
            AttachedCollisionObject(link_name="gripper_body", object=box, touch_links=["gripper_body", "left_jaw", "right_jaw"])
        ]
        self.change_scene(scene)

    def forget_box(self):
        gone = CollisionObject(id="box", operation=CollisionObject.REMOVE)
        scene = PlanningScene()
        scene.robot_state.attached_collision_objects = [AttachedCollisionObject(link_name="gripper_body", object=gone)]
        scene.world.collision_objects = [gone]  # a box that is let go turns into an obstacle; the script opens the jaws around it
        self.change_scene(scene)

    # ----- pick and place -----

    def swing(self, joint_1):
        """Turns the arm where also a held box clears the wheels, the LiDAR's side and a deck in front of the rover."""
        self.move_arm(self.geometry.joints_at(*FREE_POSE_M, self.position["joint_1"]))
        self.move_arm(self.geometry.joints_at(*FREE_POSE_M, joint_1))

    def fold_arm(self):
        """The arm ends low over the rover's own deck, where a held box has no room."""
        if self.holds():
            raise RuntimeError("the jaws hold a box, and with a box the arm cannot fold")
        self.swing(self.folded["joint_1"])
        self.move_arm(self.folded)

    def is_folded(self):
        self.new_joints()
        return all(abs(self.position[joint] - goal) <= FOLDED_ERROR_RAD for joint, goal in self.folded.items())

    def pick(self, box):
        """Ends with the box held up where the arm can turn."""
        arm = self.geometry
        _, bearing_rad = arm.polar(box.x_m, box.y_m)
        askew_rad = math.remainder(box.yaw_rad - bearing_rad, math.pi / 2)
        if abs(askew_rad) > SQUARE_RAD:
            raise RuntimeError(f"no side of the box looks toward the arm, the best one is turned by {askew_rad:+.2f} rad")
        down = [arm.joints_over(box.x_m, box.y_m, z_m) for z_m in DOWN_TO_BOX_M]
        self.new_joints()
        if self.holds():
            raise RuntimeError("the jaws already hold a box")
        self.empty_scene(jaws_too=True)
        self.open_jaws()
        self.swing(-bearing_rad)
        for place in down:
            self.move_arm(place)
        self.close_on_box()
        self.show_box_in_jaws()
        for place in reversed(down[:-1]):
            self.move_arm(place)
        self.check_held("after lifting")
        self.move_arm(arm.joints_at(*FREE_POSE_M, -bearing_rad))

    def over_deck(self, deck, free_m, back_m=0.0):
        """The arm with a box over its place on the deck, with this much free space below it, or this far back from there."""
        reach_m, bearing_rad = self.geometry.polar(*deck.box_place())
        return self.geometry.joints_at(reach_m - back_m, deck.z_m + free_m + BOX_M / 2, -bearing_rad)

    def place(self, deck):
        """Ends with open jaws before the box on the deck, up where the arm can turn."""
        over, down, back = (
            self.over_deck(deck, *to) for to in ((CARRY_OVER_DECK_M,), (RELEASE_OVER_DECK_M,), (RELEASE_OVER_DECK_M, OFF_BOX_M))
        )
        self.show_deck(deck)
        self.swing(over["joint_1"])
        self.move_arm(over)
        self.check_held("over the deck")
        self.move_arm(down)
        self.open_jaws()
        self.forget_box()
        self.move_arm(back)
        self.move_arm(self.geometry.joints_at(*FREE_POSE_M, back["joint_1"]))


def solid(name, frame, size_m, at_m, yaw_rad=0.0):
    pose = Pose()
    pose.position.x, pose.position.y, pose.position.z = (float(part) for part in at_m)
    pose.orientation.z, pose.orientation.w = math.sin(yaw_rad / 2), math.cos(yaw_rad / 2)
    thing = CollisionObject(id=name, operation=CollisionObject.ADD)
    thing.header.frame_id = frame
    thing.pose = pose
    thing.primitives = [SolidPrimitive(type=SolidPrimitive.BOX, dimensions=[float(part) for part in size_m])]
    thing.primitive_poses = [Pose()]
    return thing


def run(node, work):
    """For the scripts: 0 when the work is done, 1 with the reason when it is not."""
    try:
        work(node)
    except (RuntimeError, ValueError) as problem:
        node.get_logger().error(str(problem))
        return 1
    finally:
        node.destroy_node()
        rclpy.try_shutdown()  # Ctrl+C has done it already
    return 0
