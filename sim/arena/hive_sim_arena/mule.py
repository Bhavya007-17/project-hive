"""A helper for tests and measurements, not the brain of the robot: nothing here decides where the mule goes.
It drives as a robot's program would: commands on autonomous/cmd_vel, position only from the mule's own filter."""

import math
import time

from geometry_msgs.msg import TwistStamped
from nav_msgs.msg import Odometry
from rclpy.node import Node
from rclpy.parameter import Parameter
from rclpy.qos import qos_profile_sensor_data
from rclpy.executors import SingleThreadedExecutor
from std_srvs.srv import Trigger

COMMAND_PERIOD_S = 0.05
SPEED_MPS = 0.3
TURN_RADPS = 0.7
BRAKING_MPS2 = 0.5  # half of what the wheel controller may do, so the end of a drive is smooth
BRAKING_RADPS2 = 0.75
# When a program joins, the filter's positions skip for a while. Measured in the simulation in 75 starts: by up to 0.54 s, and
# the last skip ended 1.6 s after the first position. A drive that begins in that time ends with "no fresh position".
SETTLE_S = 2.0
ZEROS_S = 0.3  # speed zero for so long before a re-arm, site/notes/software/rover.md


def seconds(stamp):
    return stamp.sec + stamp.nanosec * 1e-9


def angle_between(a, b):
    return math.remainder(a - b, math.tau)


class Mule(Node):
    def __init__(self, context=None):
        super().__init__(
            "mule_driver",
            namespace="mule_01",
            context=context,
            parameter_overrides=[Parameter("use_sim_time", value=True)],
        )
        self.executor_ = SingleThreadedExecutor(context=context)
        self.executor_.add_node(self)
        self.commands = self.create_publisher(TwistStamped, "autonomous/cmd_vel", 1)
        self.create_subscription(Odometry, "odometry/filtered", self.on_position, qos_profile_sensor_data)
        self.board = {what: self.create_client(Trigger, f"hardware/e_stop_{what}") for what in ("trigger", "reset")}
        self.place = None  # x_m, y_m, yaw_rad from the mule's own filter, zero where it started
        self.speed = (0.0, 0.0)
        self.position_at = -math.inf
        self.last_command_at = None

    def close(self):
        """Before the context is shut down, and before the simulation stops. rclpy may hang on a node that is left."""
        self.executor_.shutdown()
        self.destroy_node()

    def on_position(self, odometry):
        pose = odometry.pose.pose
        yaw = 2 * math.atan2(pose.orientation.z, pose.orientation.w)
        self.place = (pose.position.x, pose.position.y, yaw)
        self.speed = (odometry.twist.twist.linear.x, odometry.twist.twist.angular.z)
        self.position_at = seconds(odometry.header.stamp)

    def now(self):
        return self.get_clock().now().nanoseconds * 1e-9

    def wait(self, condition, limit_s):
        """Waits in real time, because simulation time may stand still."""
        end = time.monotonic() + limit_s
        while not condition():
            if time.monotonic() > end:
                raise TimeoutError(f"the mule did not get there within {limit_s} s")
            self.executor_.spin_once(timeout_sec=0.05)

    def pause(self, duration_s, limit_s=120):
        """Waits in simulation time."""
        end = self.now() + duration_s
        self.wait(lambda: self.now() >= end, limit_s)

    def wait_until_ready(self, limit_s=120):
        self.wait(lambda: self.place and self.commands.get_subscription_count() and self.now() > 0, limit_s)
        self.pause(SETTLE_S, limit_s)

    def ask_board(self, what):
        """"trigger" locks the wheels, "reset" opens the lock. Returns the wheel board's answer."""
        self.wait(self.board[what].service_is_ready, 30)
        answer = self.board[what].call_async(Trigger.Request())
        self.wait(answer.done, 30)
        return answer.result()

    def re_arm(self):
        """The board starts locked and locks after every stop. Opening it is up to a person, so nothing here does it alone."""
        end = self.now() + ZEROS_S
        while self.now() < end:
            self.command(0, 0)
            self.pause(COMMAND_PERIOD_S)
        answer = self.ask_board("reset")
        if not answer.success:
            raise RuntimeError(answer.message)

    def command(self, speed_mps, turn_radps):
        message = TwistStamped()
        message.header.stamp = self.get_clock().now().to_msg()
        message.header.frame_id = "mule_01/base_link"
        message.twist.linear.x, message.twist.angular.z = float(speed_mps), float(turn_radps)
        self.commands.publish(message)
        self.last_command_at = seconds(message.header.stamp)

    def steer(self, rule, limit_s=180):
        """Asks rule() for (speed, turning rate) 20 times a second until it returns None. Then the mule stands."""
        end = self.now() + limit_s
        while (wanted := rule()) is not None:
            if self.now() > end:
                raise TimeoutError(f"the mule did not get there within {limit_s} s. Its obstacle stop or wheel board may hold it")
            if self.now() - self.position_at > 0.5:
                raise RuntimeError("no fresh position from the mule's filter")
            self.command(*wanted)
            self.pause(COMMAND_PERIOD_S, limit_s)
        self.command(0, 0)
        self.wait(lambda: abs(self.speed[0]) < 0.005 and abs(self.speed[1]) < 0.01, limit_s)

    def turn_to(self, yaw_rad, rate_radps=TURN_RADPS):
        def rule():
            left = angle_between(yaw_rad, self.place[2])
            if abs(left) < 0.01:
                return None
            rate = min(rate_radps, math.sqrt(2 * BRAKING_RADPS2 * abs(left)))
            return 0, math.copysign(max(rate, 0.05), left)

        self.steer(rule)

    def drive_to(self, x_m, y_m, speed_mps=SPEED_MPS, backward=False):
        """Straight to a place that lies ahead (or behind). Corrects the heading on the way."""
        start = self.place
        heading = math.atan2(y_m - start[1], x_m - start[0])

        def rule():
            x, y, yaw = self.place
            left = (x_m - x) * math.cos(heading) + (y_m - y) * math.sin(heading)
            if left < 0.005:
                return None
            aside = -(x_m - x) * math.sin(heading) + (y_m - y) * math.cos(heading)
            speed = max(min(speed_mps, math.sqrt(2 * BRAKING_MPS2 * left)), 0.03)
            aim = heading + max(-0.4, min(0.4, 1.5 * aside)) + (math.pi if backward else 0)
            turn = max(-0.5, min(0.5, 2 * angle_between(aim, yaw)))
            return (-speed if backward else speed), turn

        self.steer(rule)
