"""Stand-in for the wheel board of the rover and the mule. Only the simulation runs it; a real robot has a Pico 2 there.

It sits between the obstacle stop and the wheel controller. It starts locked, like the real board, and while it is locked
no speed gets to the wheels. A person re-arms with hardware/e_stop_reset and presses the red button with
    ros2 param set --no-daemon --spin-time 5 /rover_01/wheel_board button_pressed true

Not like the real board: it brakes with the wheel controller's ramp and not at once, and it does not look for a silent
computer, a blocked wheel, a wrong direction or an overspeed. The real button also cuts the power of the rover's arm, which
then sinks. Here the arm keeps holding."""

import math

import rclpy
from diagnostic_msgs.msg import DiagnosticStatus, KeyValue
from geometry_msgs.msg import TwistStamped
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, qos_profile_sensor_data
from sensor_msgs.msg import JointState
from std_msgs.msg import Bool
from std_srvs.srv import Trigger

# site/notes/software/rover.md and mule.md, "Red button and command timeouts"
STILL_RADPS = 0.05
BUTTON_OUT_S = 0.5
WHEEL_DATA_S = 0.2
COMMAND_S = 0.5  # cmd_vel_timeout of the wheel controllers: after so long without a command they ask the board for zero
RATE_HZ = 50  # contracts/gateway/topics.json
WHEELS = {"fl_wheel_joint", "fr_wheel_joint", "rl_wheel_joint", "rr_wheel_joint"}

OPEN, START, TRIGGER, BUTTON = "", "start-up", "e_stop_trigger", "physical_stop"
RE_ARM = "The wheels stay braked until the operator re-arms."
SENTENCES = {
    OPEN: "Not locked. Speed commands go to the wheels.",
    START: f"Locked since the start. {RE_ARM}",
    TRIGGER: f"Stopped by hardware/e_stop_trigger. {RE_ARM}",
    BUTTON: f"Button pressed or wire broken. {RE_ARM}",
}


class Board:
    """The lock without ROS. Times are in seconds of one clock."""

    def __init__(self, button_pressed):
        self.cause = BUTTON if button_pressed else START
        self.pressed = button_pressed
        self.let_go_at_s = -math.inf
        self.last_command, self.last_command_at_s = (0.0, 0.0), -math.inf
        self.wheels, self.wheels_at_s = {}, -math.inf

    @property
    def locked(self):
        return self.cause != OPEN

    def trigger(self):
        self.cause = self.cause or TRIGGER  # the first cause stays until somebody re-arms

    def button(self, pressed, now_s):
        if pressed:
            self.cause = BUTTON
        elif self.pressed:
            self.let_go_at_s = now_s
        self.pressed = pressed

    def why_not(self, now_s):
        """Why it may not open now, or None."""
        if self.pressed:
            return "button pressed or wire broken"
        if now_s - self.let_go_at_s < BUTTON_OUT_S:
            return f"the button is out for less than {BUTTON_OUT_S} s"
        if any(self.last_command) and now_s - self.last_command_at_s <= COMMAND_S:
            return "the last speed command is not zero"
        if now_s - self.wheels_at_s > WHEEL_DATA_S or not WHEELS <= self.wheels.keys():
            return "wheel data missing"
        if not all(abs(self.wheels[name]) < STILL_RADPS for name in WHEELS):
            return "the wheels are not still"
        return None

    def reset(self, now_s):
        """Opens the lock, or returns why it does not."""
        refused = self.why_not(now_s)
        if refused is None:
            self.cause = OPEN
        return refused


class WheelBoard(Node):
    def __init__(self, **options):
        super().__init__("wheel_board", **options)
        self.board = Board(self.declare_parameter("button_pressed", False).value)
        newest = QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT)
        self.e_stop = self.create_publisher(Bool, "hardware/e_stop", newest)
        self.state = self.create_publisher(DiagnosticStatus, "base/state", newest)
        self.to_wheels = self.create_publisher(TwistStamped, "diff_drive_controller/cmd_vel", 1)
        self.create_subscription(TwistStamped, "cmd_vel_checked", self.on_command, 1)
        self.create_subscription(JointState, "joint_states", self.on_wheels, qos_profile_sensor_data)
        self.create_service(Trigger, "hardware/e_stop_trigger", self.on_trigger)
        self.create_service(Trigger, "hardware/e_stop_reset", self.on_reset)
        self.add_post_set_parameters_callback(self.on_parameters)
        self.create_timer(1 / RATE_HZ, self.tell)

    def now_s(self):
        return self.get_clock().now().nanoseconds * 1e-9

    def on_command(self, command):
        self.board.last_command = (command.twist.linear.x, command.twist.angular.z)
        self.board.last_command_at_s = self.now_s()
        if not self.board.locked:
            self.to_wheels.publish(command)

    def on_wheels(self, joints):
        self.board.wheels = dict(zip(joints.name, joints.velocity))
        self.board.wheels_at_s = joints.header.stamp.sec + joints.header.stamp.nanosec * 1e-9

    def on_parameters(self, parameters):
        for parameter in parameters:
            if parameter.name == "button_pressed":
                self.board.button(parameter.value, self.now_s())
                self.get_logger().warning("The button is pressed." if parameter.value else "The button is out.")
                self.tell()

    def on_trigger(self, _, answer):
        self.board.trigger()
        self.tell()
        answer.success, answer.message = True, SENTENCES[self.board.cause]
        self.get_logger().warning(answer.message)
        return answer

    def on_reset(self, _, answer):
        refused = self.board.reset(self.now_s())
        self.tell()
        answer.success = refused is None
        answer.message = f"Re-arm refused: {refused}." if refused else SENTENCES[OPEN]
        self.get_logger().info(answer.message)
        return answer

    def tell(self):
        """The two state messages and, while it is locked, speed zero for the wheels."""
        locked, cause = self.board.locked, self.board.cause
        if locked:
            stop = TwistStamped()
            stop.header.stamp = self.get_clock().now().to_msg()
            self.to_wheels.publish(stop)
        self.e_stop.publish(Bool(data=locked))
        self.state.publish(
            DiagnosticStatus(
                level=DiagnosticStatus.WARN if locked else DiagnosticStatus.OK,
                name="wheel_board",
                hardware_id=self.get_namespace().strip("/"),
                message=SENTENCES[cause],
                values=[KeyValue(key="e_stop", value="on" if locked else "off"), KeyValue(key="cause", value=cause)],
            )
        )


def main():
    rclpy.init()
    node = WheelBoard()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()
