"""Moves arm and jaws with MoveIt. A path is planned, checked for the elbow, and only then driven."""

from hive_sim_rover.arm_geometry import Arm, check_elbow
from hive_sim_rover.rover import ARM, Rover
from moveit_msgs.action import ExecuteTrajectory, MoveGroup
from moveit_msgs.msg import Constraints, JointConstraint
from rclpy.action import ActionClient
from rclpy.qos import DurabilityPolicy, QoSProfile
from std_msgs.msg import String

PLANNER = {"arm": ("pilz_industrial_motion_planner", "PTP"), "gripper": ("ompl", "RRTConnect")}
SPEED_SCALE = 0.8  # guess: leaves the controllers some room
ARM_ERROR_RAD = 0.01
STILL_RADPS = 0.02
DONE = 1  # MoveIt's error code for success


def rounded(joints):
    return {name: round(float(value), 4) for name, value in joints.items()}


class PlannedArm(Rover):
    def __init__(self, node_name="planned_arm", *, sim):
        super().__init__(node_name, sim=sim)
        self.planner = ActionClient(self, MoveGroup, "move_action")
        self.driver = ActionClient(self, ExecuteTrajectory, "execute_trajectory")
        self.geometry = None
        latched = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.create_subscription(String, "robot_description", self.on_description, latched)

    def on_description(self, message):
        self.geometry = Arm.from_urdf(message.data)

    def wait_until_ready(self, limit_s=60):
        if not self.wait(lambda: self.geometry and set(ARM) <= self.position.keys(), limit_s):
            raise RuntimeError("no robot description or no joint states")
        for action in (self.planner, self.driver):
            if not action.wait_for_server(timeout_sec=limit_s):
                raise RuntimeError("move_group does not run")

    def plan(self, group, goal):
        order = MoveGroup.Goal()
        order.request.group_name = group
        order.request.pipeline_id, order.request.planner_id = PLANNER[group]
        order.request.num_planning_attempts = 1
        order.request.allowed_planning_time = 5.0
        order.request.max_velocity_scaling_factor = SPEED_SCALE
        order.request.max_acceleration_scaling_factor = SPEED_SCALE
        order.request.start_state.is_diff = True
        order.request.goal_constraints = [
            Constraints(
                joint_constraints=[
                    JointConstraint(joint_name=name, position=float(to), tolerance_above=1e-4, tolerance_below=1e-4, weight=1.0)
                    for name, to in goal.items()
                ]
            )
        ]
        order.planning_options.plan_only = True
        order.planning_options.planning_scene_diff.is_diff = True
        order.planning_options.planning_scene_diff.robot_state.is_diff = True
        answer = self.ask(self.planner, order, 15)
        if answer.error_code.val != DONE or not answer.planned_trajectory.joint_trajectory.points:
            raise RuntimeError(f"MoveIt error {answer.error_code.val}: no path of {group} to {rounded(goal)}")
        return answer.planned_trajectory

    def plan_and_move(self, group, goal, limit_s=30):
        """Counts only with error code 1. The caller checks the joint states."""
        trajectory = self.plan(group, goal)
        if group == "arm":
            names = trajectory.joint_trajectory.joint_names
            check_elbow([dict(zip(names, point.positions)) for point in trajectory.joint_trajectory.points])
        code = self.ask(self.driver, ExecuteTrajectory.Goal(trajectory=trajectory), limit_s).error_code
        if code.val != DONE:
            raise RuntimeError(f"MoveIt error {code.val} on the way of {group} to {rounded(goal)}")
        ended_s = self.now_s()
        if not self.wait(lambda: self.joints_at_s > ended_s, 5):
            raise RuntimeError("no joint states after the motion")

    def move_arm(self, goal):
        self.plan_and_move("arm", goal)

        def there():
            return all(abs(self.position[j] - goal[j]) <= ARM_ERROR_RAD and abs(self.velocity[j]) <= STILL_RADPS for j in ARM)

        if not self.wait(there, 1.0):
            raise RuntimeError(f"the arm stands at {rounded({j: self.position[j] for j in ARM})}, not at {rounded(goal)}")
