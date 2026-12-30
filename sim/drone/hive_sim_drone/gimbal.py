"""Holds the down camera level, in place of the Pico on the gimbal. PX4 has no part in it, as on the real drone.

The real Pico reads a motion sensor on the camera's plate. This program reads the one in the body, and turns both joints by
the opposite angles.
"""

import math

import rclpy
from rclpy.executors import ExternalShutdownException
from sensor_msgs.msg import Imu
from std_msgs.msg import Float64


def level(w, x, y, z):
    """The angles of the roll and of the pitch joint for a level camera, from the body's rotation as a quaternion.

    The roll joint sits on the body and the pitch joint on the roll joint. So they undo the drone's roll first and then
    its pitch, and its yaw stays.
    """
    roll = math.atan2(2 * (w * x + y * z), 1 - 2 * (x * x + y * y))
    pitch = math.asin(max(-1.0, min(1.0, 2 * (w * y - z * x))))
    return -roll, -pitch


def main():
    rclpy.init()
    node = rclpy.create_node("gimbal")
    joints = [node.create_publisher(Float64, name, 1) for name in ("roll", "pitch")]

    def steer(sensed):
        turn = sensed.orientation
        for joint, angle_rad in zip(joints, level(turn.w, turn.x, turn.y, turn.z), strict=True):
            joint.publish(Float64(data=angle_rad))

    node.create_subscription(Imu, "body_sensor", steer, 1)
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
