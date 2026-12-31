"""Made up by hand. It leaves 1500 folders in each other, so that whoever clears up has to go down all of them."""
import os

from launch import LaunchDescription


def generate_launch_description():
    os.chdir("/out")
    for _ in range(1500):
        os.mkdir("d")
        os.chdir("d")
    os.chdir("/")
    return LaunchDescription([])
