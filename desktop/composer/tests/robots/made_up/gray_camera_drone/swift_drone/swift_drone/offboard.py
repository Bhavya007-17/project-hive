import rclpy
from px4_msgs.msg import OffboardControlMode, TrajectorySetpoint, VehicleCommand, VehicleLocalPosition, VehicleStatus
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data


class Offboard(Node):
    def __init__(self):
        super().__init__("offboard")
        self.mode_pub = self.create_publisher(OffboardControlMode, "/fmu/in/offboard_control_mode", 10)
        self.setpoint_pub = self.create_publisher(TrajectorySetpoint, "/fmu/in/trajectory_setpoint", 10)
        self.command_pub = self.create_publisher(VehicleCommand, "/fmu/in/vehicle_command", 10)
        self.create_subscription(VehicleLocalPosition, "/fmu/out/vehicle_local_position", self.on_position,
                                 qos_profile_sensor_data)
        self.create_subscription(VehicleStatus, "/fmu/out/vehicle_status", self.on_status, qos_profile_sensor_data)

    def on_position(self, message):
        self.position = message

    def on_status(self, message):
        self.status = message


def main():
    rclpy.init()
    rclpy.spin(Offboard())
