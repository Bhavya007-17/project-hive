"""Stands in for the pilot's transmitter: eight channels, 20 times a second, sticks in the middle, all switches off.

Only for PX4 in the simulation. A person works it while it runs:

    ros2 param set --no-daemon /pilot_radio transmitter false    the transmitter goes off
    ros2 param set --no-daemon /pilot_radio kill_switch true     the kill switch cuts the motors

It sends no heartbeat, because PX4 would take that for a ground station and never notice that the desktop is gone.
"""

import socket

import rclpy
from pymavlink.dialects.v20 import common as mavlink
from rclpy.clock import Clock, ClockType
from rclpy.executors import ExternalShutdownException

# PX4's link for a camera computer (px4-rc.mavlink). We have none. PX4 answers whoever spoke last on a link, so on the
# links of the desktop (14580) and of QGroundControl (18570) this program would push them out
PX4_ADDRESS = ("127.0.0.1", 14280)
PX4_SYSTEM, PX4_COMPONENT = 1, 1
GROUND_STATION = 255  # the number that ground stations send under, by habit
RATE_HZ = 20  # RC_CHANNELS in contracts/gateway/topics.json
OFF_US, MIDDLE_US, ON_US = 1000, 1500, 2000  # RC1_MIN, RC1_TRIM and RC1_MAX of PX4, the same for every channel
STICKS, CHANNELS, KILL_CHANNEL = 4, 8, 5  # as in config/px4_simulation.yaml


def channels_us(kill_switch):
    channels = [MIDDLE_US] * STICKS + [OFF_US] * (CHANNELS - STICKS)
    channels[KILL_CHANNEL - 1] = ON_US if kill_switch else OFF_US
    return channels


def main():
    rclpy.init()
    node = rclpy.create_node("pilot_radio")
    node.declare_parameter("transmitter", True)
    node.declare_parameter("kill_switch", False)
    line = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    link = mavlink.MAVLink(None, srcSystem=GROUND_STATION)

    def send():
        if node.get_parameter("transmitter").value:
            channels = channels_us(node.get_parameter("kill_switch").value)
            message = link.rc_channels_override_encode(PX4_SYSTEM, PX4_COMPONENT, *channels)
            line.sendto(message.pack(link), PX4_ADDRESS)

    def tell(changed):
        for one in changed:
            node.get_logger().warning(f"{one.name} is {'on' if one.value else 'off'}")

    node.add_post_set_parameters_callback(tell)
    # A real transmitter does not know the simulator's clock
    node.create_timer(1 / RATE_HZ, send, clock=Clock(clock_type=ClockType.STEADY_TIME))
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
