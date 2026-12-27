"""ros2 run hive_sim_rover pick_box: lifts one box off the floor and sets it on a deck. The rover stands still."""

import argparse
import sys

import rclpy
from hive_sim_rover.bench import BOX_START, DECK
from hive_sim_rover.picker import Box, Deck, Picker, run


def main():
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("--box", nargs=3, type=float, metavar=("X_M", "Y_M", "YAW_RAD"), help="middle of the box, seen from the rover")
    options.add_argument("--deck", nargs=4, type=float, metavar=("X_M", "Y_M", "Z_M", "YAW_RAD"), help="middle of the front edge")
    given = options.parse_args(rclpy.utilities.remove_ros_args(sys.argv)[1:])
    box = Box(*(given.box or (BOX_START["x_m"], BOX_START["y_m"], BOX_START["yaw_rad"])))
    deck = Deck(*(given.deck or DECK))

    def work(picker):
        picker.wait_until_ready()
        picker.pick(box)
        picker.place(deck)
        picker.get_logger().info("the box is on the deck, as far as the jaws can tell")

    rclpy.init()
    sys.exit(run(Picker(sim=True), work))


if __name__ == "__main__":
    main()
