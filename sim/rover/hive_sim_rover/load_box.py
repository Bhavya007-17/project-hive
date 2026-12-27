"""ros2 run hive_sim_rover load_box: sets the held box on the deck of the mule that stands beside the rover."""

import sys

import rclpy
from hive_sim_rover.loader import Loader
from hive_sim_rover.picker import run


def main():
    def work(loader):
        loader.wait_until_ready()
        loader.load()
        loader.get_logger().info("the box is on the deck, seen from the rover")

    rclpy.init()
    sys.exit(run(Loader("load_box", sim=True), work))


if __name__ == "__main__":
    main()
