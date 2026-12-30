"""Lifts a box off the floor and sets it on a deck, planned by MoveIt. The places of box and deck are given."""

import math
from dataclasses import dataclass

import rclpy
from geometry_msgs.msg import Pose
from hive_sim_rover.planned_arm import PlannedArm
from moveit_msgs.msg import AttachedCollisionObject, CollisionObject, PlanningScene
from moveit_msgs.srv import ApplyPlanningScene
from shape_msgs.msg import SolidPrimitive

BOX_M = 0.127
# Heights of the wrist flange, docs/notes/rover.md
FLANGE_OVER_BOX_BOTTOM_M = 0.197
FLANGE_ABOVE_BOX_M = 0.335  # over the floor: the open jaws end 21 mm over the box
FREE_POSE_M = (0.26, 0.545)  # reach and height where the empty gripper clears the LiDAR and a box on the deck
FOLDED = {"joint_1": -math.pi / 2, "joint_2": 0.0, "joint_3": -0.17, "joint_4": 0.0}  # as in rover_description, for driving
CARRY_OVER_DECK_M = 0.030  # guess: free space between box and deck on the way
RELEASE_OVER_DECK_M = 0.003  # guess: the box falls the last bit instead of being pressed on the deck
# Where the box goes, docs/notes/mule.md: the cargo zone starts behind the front edge, the box stands inside it
CARGO_ZONE_BEHIND_EDGE_M = 0.0508
BOX_INSIDE_ZONE_M = 0.015
DECK_SIZE_M = (0.60, 0.40)  # along the front edge and behind it, for the collision check
# Jaws
OPEN_GAP_M = 0.146  # guess: 1 mm less than fully open, which is 147 mm in docs/notes/rover.md
GRIP_GAP_M = 0.117  # guess: 10 mm less than the box, so the jaws press and stop at the box
HELD_GAP_M = (BOX_M - 0.003, BOX_M + 0.001)  # docs/notes/rover.md, gap window
HELD_EFFORT_N = 2.5  # guess: half of the jaws' force
GAP_ERROR_M = 0.001  # goal_tolerance of the gripper in controllers.yaml, a guess there
FOLDED_ERROR_RAD = 0.05  # guess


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
        return self.behind_edge(CARGO_ZONE_BEHIND_EDGE_M + BOX_INSIDE_ZONE_M + BOX_M / 2)


class Picker(PlannedArm):
    def __init__(self, node_name="pick_box", *, sim):
        super().__init__(node_name, sim=sim)
        self.scene = self.create_client(ApplyPlanningScene, "apply_planning_scene")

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
        self.plan_and_move("gripper", {"gripper_joint": GRIP_GAP_M})
        self.check_held("after closing the jaws")

    def holds(self):
        self.new_joints()
        gap_m, effort_n = self.position["gripper_joint"], abs(self.effort["gripper_joint"])
        return HELD_GAP_M[0] <= gap_m <= HELD_GAP_M[1] and effort_n >= HELD_EFFORT_N

    def check_held(self, when):
        if not self.holds():
            gap_mm, effort_n = self.position["gripper_joint"] * 1000, self.effort["gripper_joint"]
            raise RuntimeError(f"no box between the jaws {when}: gap {gap_mm:.1f} mm, force {effort_n:.1f} N")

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
        middle_z = BOX_M / 2 - FLANGE_OVER_BOX_BOTTOM_M
        box = solid("box", "gripper_body", (BOX_M,) * 3, (0.0, 0.0, middle_z))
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

    def swing(self, joint_1, joint_4):
        """Turns the arm at the height where also a held box clears the LiDAR."""
        self.move_arm(self.geometry.joints_at(*FREE_POSE_M, self.position["joint_1"], self.position["joint_4"]))
        self.move_arm(self.geometry.joints_at(*FREE_POSE_M, joint_1, joint_4))

    def fold_arm(self):
        """For driving. A held box ends over the rover's own body. It first turns straight to the arm, because a corner of
        a turned box would touch the forearm when the arm goes up."""
        self.move_arm({joint: self.position[joint] for joint in FOLDED} | {"joint_4": FOLDED["joint_4"]})
        self.swing(FOLDED["joint_1"], FOLDED["joint_4"])
        self.move_arm(FOLDED)

    def is_folded(self):
        self.new_joints()
        return all(abs(self.position[joint] - goal) <= FOLDED_ERROR_RAD for joint, goal in FOLDED.items())

    def pick(self, box):
        """Ends with the box held above its place."""
        arm = self.geometry
        above, half_way, on_floor = (
            arm.joints_over(box.x_m, box.y_m, z, box.yaw_rad)
            for z in (FLANGE_ABOVE_BOX_M, (FLANGE_ABOVE_BOX_M + FLANGE_OVER_BOX_BOTTOM_M) / 2, FLANGE_OVER_BOX_BOTTOM_M)
        )
        self.empty_scene(jaws_too=True)
        self.open_jaws()
        self.swing(above["joint_1"], above["joint_4"])
        self.move_arm(above)
        self.move_arm(half_way)  # two steps, because one straight joint motion would sway 7 mm to the side
        self.move_arm(on_floor)
        self.close_on_box()
        self.show_box_in_jaws()
        self.move_arm(above)
        self.check_held("after lifting")

    def over_deck(self, deck, free_m):
        """The arm with a held box over its place on the deck, with this much free space below the box."""
        return self.geometry.joints_over(*deck.box_place(), deck.z_m + FLANGE_OVER_BOX_BOTTOM_M + free_m, deck.yaw_rad)

    def place(self, deck):
        """Ends with open jaws above the box on the deck."""
        over, down = self.over_deck(deck, CARRY_OVER_DECK_M), self.over_deck(deck, RELEASE_OVER_DECK_M)
        self.show_deck(deck)
        self.move_arm(over | {joint: self.position[joint] for joint in ("joint_1", "joint_4")})
        self.move_arm(over)
        self.check_held("over the deck")
        self.move_arm(down)
        self.open_jaws()
        self.forget_box()
        # up and back at once: the jaws slide along the sides of the box, straight up is out of reach
        self.move_arm(self.geometry.joints_at(*FREE_POSE_M, down["joint_1"], down["joint_4"]))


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
