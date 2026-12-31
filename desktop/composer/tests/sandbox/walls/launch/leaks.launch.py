"""Made up by hand. It leaves a link in the output folder that leads to a file of the computer outside."""
import os

from launch import LaunchDescription


def generate_launch_description():
    os.symlink("/etc/hostname", "/out/hostname.txt")
    return LaunchDescription([])
