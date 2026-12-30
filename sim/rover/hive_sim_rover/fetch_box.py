"""ros2 run hive_sim_rover fetch_box --box 4.70 1.70: drives from its start to the red box, picks it up and brings it to
the handoff place. There it waits, with the box in the folded arm. The rover has to stand at its start place, and it must
not have driven since its programs began."""

import argparse
import sys

import rclpy
from hive_sim_rover.loader import Loader
from hive_sim_rover.picker import run


def main():
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("--box", nargs=2, type=float, required=True, metavar=("X_M", "Y_M"), help="rough place in the room")
    given = options.parse_args(rclpy.utilities.remove_ros_args(sys.argv)[1:])

    def work(loader):
        loader.wait_until_ready()
        loader.fetch(tuple(given.box))
        loader.get_logger().info("the box is at the handoff place, the jaws still hold it")

    rclpy.init()
    sys.exit(run(Loader("fetch_box", sim=True), work))


if __name__ == "__main__":
    main()
