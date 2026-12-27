"""For test_topics.py: the drone stands in the demo room. No PX4, because GitHub's machine does not have it."""

import os
import tempfile

from hive_sim_arena.make_room import write_room
from hive_sim_drone.start import model_and_bridges
from launch import LaunchDescription
from launch.actions import ExecuteProcess


def generate_launch_description():
    world_file, _ = write_room(1, tempfile.mkdtemp(prefix="hive_room_"))
    gazebo = ExecuteProcess(cmd=["gz", "sim", "-r", "-s", "--headless-rendering", str(world_file)], output="screen")
    return LaunchDescription([gazebo, *model_and_bridges(os.environ["ROS_DOMAIN_ID"])])
