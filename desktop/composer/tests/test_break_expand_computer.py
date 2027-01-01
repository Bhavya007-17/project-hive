"""What the sandbox's own computer must not say in place of the robot's. Needs gVisor and runs like test_break_expand.py."""

import pytest
from hive_composer.sandbox import setups

from .test_break_expand import programs, read, said
from .test_sandbox_expand import asked  # noqa: F401

pytestmark = pytest.mark.sandbox
ASKING = """import os
import socket

from launch import LaunchDescription
from launch.substitutions import EnvironmentVariable
from launch_ros.actions import Node


def generate_launch_description():
    return LaunchDescription([
        Node(package="small_robot", executable="base", namespace=os.environ.get("HOSTNAME", "")),
        Node(package="small_robot", executable="arm", namespace=socket.gethostname()),
        Node(package="small_robot", executable="map", parameters=[{"folder": [EnvironmentVariable("HOME"), "/maps"]}]),
        Node(package="small_robot", executable="lidar", parameters=[{"for_distro": os.environ["ROS_DISTRO"]}]),
    ])
"""


def test_the_name_the_home_and_the_distribution_of_the_sandbox_are_not_those_of_the_robot(asked, tmp_path):  # noqa: F811
    """Launch files take a namespace from the host name and a file from the home folder, and choose settings by ROS_DISTRO."""
    facts = read(tmp_path, "", **{"launch/up.launch.py": ASKING})
    assert programs(facts) == {"base", "arm", "map", "lidar"}
    namespaces = {one["program"]: one.get("namespace") for one in facts["launch_nodes"]}
    quiet = [word for word in ("HOSTNAME", "HOME", "ROS_DISTRO") if not said(facts, word)]
    if "box" in f"{namespaces['arm']}" and not said(facts, "host"):
        quiet.append("gethostname")
    assert not quiet, f"taken from the sandbox without a word: {quiet}, namespaces {namespaces}"


def test_a_package_with_a_launch_folder_that_python_can_import(asked, tmp_path):  # noqa: F811
    """`launch/__init__.py` is common. It starts nothing, so it is no setup to choose from. And the robot's folder comes first in
    the path here, so `import launch` finds that empty file, and the real launch file fails for a reason that no robot has."""
    try:
        facts = read(tmp_path, 'Node(package="small_robot", executable="base")', **{"small_robot/__init__.py": "", "launch/__init__.py": ""})
    except setups.Several as several:
        pytest.fail(f"{[one['title'] for one in several.listed]}")
    assert programs(facts) == {"base"} and not said(facts, "could not be expanded")
