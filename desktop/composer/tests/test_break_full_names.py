"""A parameter file gives its values to the node whose full name fits the key: is_node_name_matched in
rclcpp/src/rclcpp/parameter_map.cpp, branch jazzy. `own:` is /own and not /left/own, and a key may be a pattern. A value that
the node never gets must not stand as its speed limit: it then drives with the default of its code. For that default a gap is
right too: a file sets the value, and no node gets it. Every name is made up."""

import os

import pytest

from hive_composer.describe import startup

from .test_break_parse import facts_of

pytestmark = pytest.mark.skipif(not os.environ.get("BETTERLEAKS"), reason="BETTERLEAKS is not set: the programs were NOT read")
IN_CODE, IN_FILE, OPEN = [2.0], [0.3], None
FILES = {
    "own/package.xml": "<package><name>own</name><version>1.0.0</version></package>\n",
    "own/CMakeLists.txt": "project(own)\nadd_executable(own src/own.cpp)\ninstall(TARGETS own DESTINATION lib/own)\n",
    "own/src/own.cpp": '#include <rclcpp/rclcpp.hpp>\nOwn::Own() : Node("own")\n{\n  declare_parameter("speed", 2.0);\n}\n',
}
LAUNCH = ("from launch import LaunchDescription\nfrom launch.actions import DeclareLaunchArgument\n"
          "from launch.substitutions import LaunchConfiguration\nfrom launch_ros.actions import Node\n\n\n"
          "def generate_launch_description():\n    return LaunchDescription([DeclareLaunchArgument('side'), Node(package='own', "
          "executable='own', {}parameters=['config/own.yaml'])])\n")
NAME, LEFT, SIDE = "name='own', ", "namespace='left', ", "namespace=LaunchConfiguration('side'), "


@pytest.mark.parametrize(("node", "key", "right"), [
    (NAME, "own", IN_FILE), (NAME, "/own", IN_FILE), (NAME, "/**", IN_FILE), (NAME, "other", IN_CODE), (NAME, "/*", IN_FILE),
    (NAME + LEFT, "own", IN_CODE), (NAME + LEFT, "/own", IN_CODE), (NAME + LEFT, "/left/own", IN_FILE),
    (NAME + LEFT, "left/own", IN_FILE), (NAME + LEFT, "/right/own", IN_CODE), (NAME + LEFT, "/**", IN_FILE),
    (NAME + LEFT, "/**/own", IN_FILE), (NAME + LEFT, "/*/own", IN_FILE), (NAME + LEFT, "/left/*", IN_FILE),
    (NAME + LEFT, "/*", IN_CODE), (NAME + LEFT, "/left/**", IN_FILE), (NAME, "/**/own", IN_FILE), (NAME, "/*/own", IN_CODE),
    (NAME + SIDE, "own", OPEN), (NAME + SIDE, "/**", IN_FILE), (NAME + SIDE, "/**/own", IN_FILE), (NAME + SIDE, "/left/own", OPEN),
    (NAME + SIDE, "other", IN_CODE), (LEFT, "own", IN_CODE), (LEFT, "/**", IN_FILE), ("", "/**", IN_FILE),
], ids=str)
def test_the_value_that_ros_takes(tmp_path, node, key, right):
    facts = facts_of(FILES | {"own/launch/own.launch.py": LAUNCH.format(node),
                              "own/config/own.yaml": f"{key}:\n  ros__parameters:\n    speed: 0.3\n"}, tmp_path)
    entries = [one for one in facts["facts"] if one["kind"] == "parameter" and one["name"] == "speed"]
    assert len(entries) == 2
    found = startup.values_of(facts, entries)
    assert (found and [one.value for one in found]) == right or right == IN_CODE and found is None
