"""More made-up files against the fixes that follow the held-out score: a node that only looks started, a value that the
preprocessor chooses, and a parameter in XML whose type is written. Less is fine, wrong is not."""

import os

import pytest

from .test_break_full_names import FILES, facts_of
from .test_break_held_out import XML, launched, said

pytestmark = pytest.mark.skipif(not os.environ.get("BETTERLEAKS"), reason="BETTERLEAKS is not set: the programs were NOT read")
HEAD = "from launch import LaunchDescription\nfrom launch.actions import OpaqueFunction\nfrom launch_ros.actions import Node\n\n\n"


def sure(facts: dict) -> set:
    return {one.get("name") for one in facts["launch_nodes"] if not one.get("hangs_on")}


@pytest.mark.parametrize("text", [
    "def old():\n    return Node(package='own', executable='own', name='second')\n\n\n"
    "def generate_launch_description():\n    first = Node(package='own', executable='own', name='first')\n"
    "    return LaunchDescription([first])\n",
    "def old(context):\n    node = Node(package='own', executable='own', name='second')\n    return 1\n\n\n"
    "def generate_launch_description():\n    node = Node(package='own', executable='own', name='first')\n"
    "    return LaunchDescription([node])\n",
    "def generate_launch_description():\n    node = Node(package='own', executable='own', name='second')\n"
    "    node = Node(package='own', executable='own', name='first')\n    return LaunchDescription([node])\n",
    "def generate_launch_description():\n    first = Node(package='own', executable='own', name='first')\n"
    "    nodes = [first, Node(package='own', executable='own', name='second')]\n    nodes = [first]\n"
    "    return LaunchDescription(nodes)\n",
], ids=["a function that nobody calls", "the same name in another function", "a name used twice", "a list made anew"])
def test_a_node_that_only_looks_started_is_no_sure_node(tmp_path, text):
    found = sure(launched(HEAD + text, tmp_path))
    assert "first" in found
    assert "second" not in found


@pytest.mark.parametrize("text", [
    "def setup(context):\n    return [Node(package='own', executable='own', name='first')]\n\n\n"
    "def generate_launch_description():\n    return LaunchDescription([OpaqueFunction(function=setup)])\n",
    "def make(name):\n    return Node(package='own', executable='own', name='first')\n\n\n"
    "def generate_launch_description():\n    made = LaunchDescription()\n    made.add_action(make('x'))\n    return made\n",
    "def generate_launch_description():\n    return LaunchDescription(\n        [Node(package='own', executable='own', name='first')]\n"
    "        + [OpaqueFunction(function=print)])\n",
], ids=["a function that the launch calls later", "a function that makes it", "a sum of lists"])
def test_a_node_that_a_function_gives_stays_sure(tmp_path, text):
    assert "first" in sure(launched(HEAD + text, tmp_path))


CHOSEN = """#include <rclcpp/rclcpp.hpp>
#include <geometry_msgs/msg/twist.hpp>
Own::Own() : Node("own")
{
  speed_ = create_publisher<geometry_msgs::msg::Twist>(
#ifdef OLD_NAMES
    "old_cmd",
#else
    "new_cmd",
#endif
    10);
  declare_parameter("limit",
#if FAST
    9.0
#else
    1.0
#endif
  );
}
"""


def test_a_value_that_the_preprocessor_chooses_is_not_sure(tmp_path):
    facts = facts_of(FILES | {"own/src/own.cpp": CHOSEN}, tmp_path)
    found = [one for one in facts["facts"] if one["value"] in ("old_cmd", "new_cmd", "/old_cmd", "/new_cmd", 9.0, 1.0)]
    assert [one for one in found if one["status"] == "confirmed" and not one.get("hangs_on")] == []


@pytest.mark.parametrize("line", [5, 12], ids=["topic", "parameter"])
def test_a_value_that_the_preprocessor_chooses_is_said(tmp_path, line):
    facts = facts_of(FILES | {"own/src/own.cpp": CHOSEN}, tmp_path)
    assert said(facts, "own.cpp", line) or [one for one in facts["facts"] if one["sources"][0].get("lines", [0])[0] == line]


def test_a_condition_counts_in_a_file_that_cannot_be_read_whole(tmp_path):
    code = ('#include <rclcpp/rclcpp.hpp>\n}}} ) what is this\nOwn::Own() : Node("own")\n{\n#ifdef FAST\n'
            '  declare_parameter("speed", 2.0);\n#endif\n}\n(((\n')
    facts = facts_of(FILES | {"own/src/own.cpp": code}, tmp_path)
    found = [one for one in facts["facts"] if one["kind"] == "parameter" and one.get("name") == "speed"]
    assert all(one.get("hangs_on") or one["status"] != "confirmed" for one in found)


@pytest.mark.parametrize("written, right", [
    ('value="5" type="str"', "5"), ("value=\"'5'\"", "5"), ('value="5" type="float"', 5.0), ('value="5"', 5),
    ('value="true" type="str"', "true"), ('value="[1, 2]"', [1, 2])],
    ids=["a number as text", "a number in quotes", "a whole number as a float", "a number", "yes as text", "a list"])
def test_a_parameter_in_xml_has_the_type_that_is_written(tmp_path, written, right):
    text = XML.format(f'  <node pkg="own" exec="own" name="own">\n    <param name="port" {written} />\n  </node>')
    facts = launched(text, tmp_path, "own.launch.xml")
    values = [one.get("value") for node in facts["launch_nodes"] for one in node["settings"] if one.get("name") == "port"]
    known = [one for one in values if one is not None]
    assert all(one == right and isinstance(one, type(right)) for one in known)
    assert known or said(facts, "own.launch.xml", 3)


def test_parameters_inside_a_parameter_in_xml_are_read_or_said(tmp_path):
    text = XML.format('  <node pkg="own" exec="own" name="own">\n    <param name="wheel">\n'
                      '      <param name="radius" value="0.1" />\n    </param>\n  </node>')
    facts = launched(text, tmp_path, "own.launch.xml")
    settings = {one.get("name"): one.get("value") for node in facts["launch_nodes"] for one in node["settings"]}
    assert settings.get("wheel.radius") == 0.1 or said(facts, "own.launch.xml", 3) or said(facts, "own.launch.xml", 4)


def test_a_component_in_a_container_that_a_condition_starts_is_not_sure(tmp_path):
    text = XML.format('  <node_container pkg="rclcpp_components" exec="component_container" name="box" namespace="" if="$(var go)">\n'
                      '    <composable_node pkg="own" plugin="own::Eye" name="eye" />\n  </node_container>')
    assert not {"box", "eye"} & sure(launched(text, tmp_path, "own.launch.xml"))
