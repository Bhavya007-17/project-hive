"""A helper for tests and measurements, not the brain of the robot: nothing here decides what the rover does.
It talks to the rover the same way on the real robot and in the simulation, over its ROS topics and actions."""

import time

import rclpy
from control_msgs.action import ParallelGripperCommand
from geometry_msgs.msg import TwistStamped
from hive_sim_rover import arm_geometry
from nav_msgs.msg import Odometry
from rclpy.action import ActionClient
from rclpy.node import Node
from rclpy.parameter import Parameter
from rclpy.qos import qos_profile_sensor_data
from rclpy.time import Time
from sensor_msgs.msg import JointState
from std_srvs.srv import Trigger

NAME = "rover_01"
WHEELS = ["fl_wheel_joint", "fr_wheel_joint", "rl_wheel_joint", "rr_wheel_joint"]
ARM = list(arm_geometry.ARM)
COMMAND_PERIOD_S = 0.05  # 20 commands a second, contracts/gateway/topics.json
CLOCK_STANDS_S = 20.0  # guess, real seconds without a tick of the simulator's clock
JOINTS_LIMIT_S = 5.0  # guess, joint states come 50 times a second
ZEROS_S = 0.3  # speed zero for so long before a re-arm, site/notes/software/rover.md


class Rover(Node):
    def __init__(self, node_name="rover_script", *, sim):
        """sim: True for the simulator's clock from /clock, False on the real rover."""
        super().__init__(node_name, namespace=NAME, parameter_overrides=[Parameter("use_sim_time", value=sim)])
        self.sim = sim
        self.clock_stood_s = 0.0
        self.position, self.velocity = {}, {}
        self.joints_at_s = 0.0  # none yet
        self.odom = None
        self.create_subscription(JointState, "joint_states", self.on_joints, qos_profile_sensor_data)
        self.create_subscription(Odometry, "diff_drive_controller/odom", self.on_odom, qos_profile_sensor_data)
        self.commands = self.create_publisher(TwistStamped, "autonomous/cmd_vel", 10)
        self.board = {what: self.create_client(Trigger, f"hardware/e_stop_{what}") for what in ("trigger", "reset")}
        self.gripper = ActionClient(self, ParallelGripperCommand, "gripper_controller/gripper_cmd")

    def on_joints(self, message):
        self.position.update(zip(message.name, message.position))
        self.velocity.update(zip(message.name, message.velocity))
        self.joints_at_s = Time.from_msg(message.header.stamp).nanoseconds / 1e9

    def on_odom(self, message):
        self.odom = message

    def now_s(self):
        """The time of stamps in messages. On the real rover it jumps when the computer corrects its wall clock."""
        return self.get_clock().now().nanoseconds / 1e9

    def timer_s(self):
        """Only for lengths of time. It never jumps on the real rover, and in the simulator it follows /clock."""
        return self.now_s() if self.sim else time.monotonic()

    def let_messages_in(self, longest_s):
        """Raises when the clock stands still, because then no limit on that clock would ever be over."""
        before_s, began_s = self.now_s(), time.monotonic()
        rclpy.spin_once(self, timeout_sec=longest_s)
        self.clock_stood_s = 0.0 if self.now_s() != before_s else self.clock_stood_s + time.monotonic() - began_s
        if self.clock_stood_s > CLOCK_STANDS_S:
            raise RuntimeError(f"/clock did not move for {CLOCK_STANDS_S:.0f} s. Does the simulator run?")

    def wait(self, done, limit_s):
        """Lets messages in until done() is true. False when the limit is over. Every wait goes through here: one that lets no
        messages in, like wait_for_server, stops the simulator's clock for this program, and then the next limit is wrong."""
        self.wait_for_clock()
        end_s = self.timer_s() + limit_s
        while not done():
            if self.timer_s() > end_s:
                return False
            self.let_messages_in(0.1)
        return True

    def wait_for_clock(self):
        while self.now_s() == 0.0:
            self.let_messages_in(0.1)

    def new_joints(self):
        """Waits for joint states from after this call. Older ones do not say where the joints are now."""
        asked_s = self.now_s()
        if not self.wait(lambda: self.joints_at_s > asked_s, JOINTS_LIMIT_S):
            raise RuntimeError("no new joint states. Do the controllers run?")

    def drive(self, forward_mps, turn_radps, time_s):
        """Sends one speed 20 times a second. Returns the time of the last command."""
        return self.drive_until(lambda: False, forward_mps, turn_radps, time_s)

    def drive_until(self, done, forward_mps, turn_radps, limit_s):
        """The same until done() is true or the time is over."""
        self.wait_for_clock()
        sent = self.get_clock().now()
        end_s = self.timer_s() + limit_s
        while self.timer_s() < end_s and not done():
            sent = self.send(forward_mps, turn_radps)
        return sent.nanoseconds / 1e9

    def send(self, forward_mps, turn_radps):
        """One command, and then messages until the next one is due. Returns the time of the command."""
        sent, next_s = self.get_clock().now(), self.timer_s() + COMMAND_PERIOD_S
        command = TwistStamped()
        command.header.stamp = sent.to_msg()
        command.header.frame_id = f"{NAME}/base_link"
        command.twist.linear.x = float(forward_mps)
        command.twist.angular.z = float(turn_radps)
        self.commands.publish(command)
        while self.timer_s() < next_s:
            self.let_messages_in(0.01)
        return sent

    def ask_board(self, what):
        """"trigger" locks the wheels, "reset" opens the lock. Returns the wheel board's answer."""
        if not self.wait(self.board[what].service_is_ready, 30):  # guess
            raise RuntimeError(f"nobody offers {self.board[what].srv_name}")
        answer = self.board[what].call_async(Trigger.Request())
        if not self.wait(answer.done, 10):  # guess
            raise RuntimeError(f"no answer from {self.board[what].srv_name}")
        return answer.result()

    def re_arm(self):
        """The board starts locked and locks after every stop. Opening it is up to a person, so nothing here does it alone."""
        self.drive(0, 0, ZEROS_S)
        answer = self.ask_board("reset")
        if not answer.success:
            raise RuntimeError(answer.message)

    def ask(self, action, goal, limit_s):
        """Sends a goal to an action and returns its result, or raises when it is refused or takes too long."""
        if not self.wait(action.server_is_ready, 30):  # guess
            raise RuntimeError(f"nobody offers {action._action_name}")
        sent = action.send_goal_async(goal)
        if not self.wait(sent.done, 10) or not sent.result().accepted:  # guess
            raise RuntimeError(f"{action._action_name} refused the goal")
        result = sent.result().get_result_async()
        if not self.wait(result.done, limit_s):
            sent.result().cancel_goal_async()
            raise RuntimeError(f"{action._action_name} did not end within {limit_s} s")
        return result.result().result

    def move_gripper(self, gap_m):
        """Returns the result with the gap and the stall flag."""
        order = ParallelGripperCommand.Goal()
        order.command.name = ["gripper_joint"]
        order.command.position = [float(gap_m)]
        return self.ask(self.gripper, order, 10)
