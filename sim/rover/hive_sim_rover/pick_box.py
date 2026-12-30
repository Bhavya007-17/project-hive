"""ros2 run hive_sim_rover pick_box: lifts one box off the floor and holds it up. The rover stands still."""

import argparse
import sys

import rclpy
from hive_sim_rover.bench import BOX_START
from hive_sim_rover.picker import Box, Picker, run


def main():
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("--box", nargs=3, type=float, metavar=("X_M", "Y_M", "YAW_RAD"), help="middle of the box, seen from the rover")
    given = options.parse_args(rclpy.utilities.remove_ros_args(sys.argv)[1:])
    box = Box(*(given.box or (BOX_START["x_m"], BOX_START["y_m"], BOX_START["yaw_rad"])))

    def work(picker):
        picker.wait_until_ready()
        picker.pick(box)
        picker.get_logger().info("the box is up, as far as the jaws can tell")

    rclpy.init()
    sys.exit(run(Picker(sim=True), work))


if __name__ == "__main__":
    main()
