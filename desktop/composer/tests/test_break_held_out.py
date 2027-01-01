"""What the one score on the held-out robots showed, rebuilt with made-up files. A fix for a test of this file was made because of
a held-out result, and the report names it so. Every name and every file here is made up."""

import os

import pytest

from hive_composer import compose
from hive_composer.library import load

from .test_break_full_names import FILES
from .test_break_parse import facts_of

pytestmark = pytest.mark.skipif(not os.environ.get("BETTERLEAKS"), reason="BETTERLEAKS is not set: the programs were NOT read")
PYTHON = """from launch import LaunchDescription
from launch.actions import TimerAction
from launch_ros.actions import Node


def generate_launch_description():
    first = Node(package='own', executable='own', name='first')
    second = Node(package='own', executable='own', name='second')
{}
"""
XML = "<launch>\n{}\n</launch>\n"
CODE = '#include <rclcpp/rclcpp.hpp>\nOwn::Own() : Node("own")\n{{\n{}\n}}\n'


def launched(text: str, tmp_path, name: str = "own.launch.py") -> dict:
    return facts_of(FILES | {f"own/launch/{name}": text}, tmp_path)


def said(facts: dict, file: str, line: int) -> bool:
    """Whether a gap or an unclear spot tells of this line of the file."""
    sources = [one["source"] for one in facts["gaps"] + facts["unclear"] if one.get("source")]
    return any(one["file"].endswith(file) and one["lines"][0] <= line <= one["lines"][1] for one in sources if "lines" in one)


def test_two_parameter_files_with_an_unreadable_line_of_the_same_number(tmp_path):
    bad = "# a list for a drone\n1\t1\tMPC_XY_VEL_MAX\tfast\t9\n"
    facts = launched(XML.format(""), tmp_path, "own.launch.xml")
    assert facts["facts"]
    both = facts_of(FILES | {"own/config/a.params": bad, "own/config/b.params": bad}, tmp_path / "two")
    idents = [one["id"] for one in both["gaps"]]
    assert len(idents) == len(set(idents))


@pytest.mark.parametrize("end", [
    "    return LaunchDescription([first])\n    # second stays out",
    "    nodes = [\n        first,\n        # second,\n    ]\n    return LaunchDescription(nodes)",
    "    made = LaunchDescription()\n    made.add_action(first)\n    # made.add_action(second)\n    return made",
    "    later = TimerAction(period=5.0, actions=[second])\n    return LaunchDescription([first])",
], ids=["not in the list", "line commented out", "add_action commented out", "only in a timer that nobody starts"])
def test_a_node_that_the_launch_file_never_starts_is_no_sure_node(tmp_path, end):
    facts = launched(PYTHON.format(end), tmp_path)
    sure = {one.get("name") for one in facts["launch_nodes"] if not one.get("hangs_on")}
    assert "first" in sure
    assert "second" not in sure


@pytest.mark.parametrize("end", [
    "    return LaunchDescription([first, second])",
    "    nodes = [first]\n    nodes.append(second)\n    return LaunchDescription(nodes)",
    "    nodes = [first] + [second]\n    return LaunchDescription(nodes)",
    "    made = LaunchDescription()\n    for one in (first, second):\n        made.add_action(one)\n    return made",
    "    later = TimerAction(period=5.0, actions=[second])\n    return LaunchDescription([first, later])",
], ids=["list", "append", "two lists", "loop", "timer"])
def test_a_node_that_is_started_in_another_way_stays(tmp_path, end):
    facts = launched(PYTHON.format(end), tmp_path)
    assert {"first", "second"} <= {one.get("name") for one in facts["launch_nodes"]}


@pytest.mark.parametrize(("kind", "right"), [("int64_t", 0), ("int", 0), ("double", 0.0), ("bool", False), ("std::string", "")])
def test_an_empty_default_is_the_empty_value_of_its_type(tmp_path, kind, right):
    code = CODE.format(f'  declare_parameter<{kind}>("size", {{}});')
    facts = facts_of(FILES | {"own/src/own.cpp": code}, tmp_path)
    found = [one["value"] for one in facts["facts"] if one["kind"] == "parameter" and one.get("name") == "size"]
    assert all(one == right and type(one) is type(right) for one in found)
    assert found or said(facts, "own.cpp", 4)


def test_code_behind_a_closed_condition_of_the_preprocessor_is_sure(tmp_path):
    code = ('#include <rclcpp/rclcpp.hpp>\nOwn::Own() : Node("own"),\n#if HAS_MORE\n  more(this->base()),\n#else\n  more(this),\n#endif\n'
            '  less(this),\n  kept(\n#ifdef HAS_NEW\n    add(1)\n#else\n    add(2)\n#endif\n  )\n{\n  declare_parameter("speed", 2.0);\n}\n')
    facts = facts_of(FILES | {"own/src/own.cpp": code}, tmp_path)
    found = [one for one in facts["facts"] if one["kind"] == "parameter" and one.get("name") == "speed"]
    assert [one["value"] for one in found] == [2.0]
    assert not found[0].get("hangs_on")


def test_components_in_a_launch_file_in_xml_are_read_or_said(tmp_path):
    text = XML.format('  <node_container pkg="rclcpp_components" exec="component_container" name="box" namespace="">\n'
                      '    <composable_node pkg="own" plugin="own::Eye" name="eye">\n'
                      '      <remap from="image" to="image_gray" />\n    </composable_node>\n  </node_container>')
    facts = launched(text, tmp_path, "own.launch.xml")
    names = {one.get("name") for one in facts["launch_nodes"]}
    assert "box" in names or said(facts, "own.launch.xml", 2)
    assert "eye" in names or said(facts, "own.launch.xml", 3)


def test_settings_of_a_node_in_a_launch_file_in_xml_are_read_or_said(tmp_path):
    text = XML.format('  <node pkg="own" exec="own" name="own">\n    <param name="speed" value="0.4" />\n  </node>')
    facts = launched(text, tmp_path, "own.launch.xml")
    settings = {one.get("name"): one.get("value") for node in facts["launch_nodes"] for one in node["settings"]}
    assert settings.get("speed") == 0.4 or said(facts, "own.launch.xml", 3)


def test_a_rename_for_a_whole_group_is_read_or_said(tmp_path):
    text = PYTHON.replace("from launch_ros.actions import Node", "from launch.actions import GroupAction\n"
                          "from launch_ros.actions import Node, SetRemap")
    end = "    return LaunchDescription([GroupAction([\n        SetRemap(src='/a/cmd', dst='/b/cmd'),\n        first, second])])"
    text = text.format(end)
    line = next(number for number, one in enumerate(text.splitlines(), 1) if "SetRemap(" in one)
    facts = launched(text, tmp_path)
    renames = {(one["from"], one["to"]) for node in facts["launch_nodes"] for one in node["renames"]}
    assert ("/a/cmd", "/b/cmd") in renames or said(facts, "own.launch.py", line)


LEGS = """#include <rclcpp/rclcpp.hpp>
#include <geometry_msgs/msg/twist.hpp>
#include <nav_msgs/msg/odometry.hpp>
#include <trajectory_msgs/msg/joint_trajectory.hpp>
Walker::Walker() : Node("walker")
{
  speed_ = create_subscription<geometry_msgs::msg::Twist>("cmd_vel", 10, std::bind(&Walker::heard, this, _1));
  steps_ = create_publisher<nav_msgs::msg::Odometry>("odom", 10);
  legs_ = create_publisher<trajectory_msgs::msg::JointTrajectory>("legs", 10);
}
"""
LEG = ('<joint name="{0}_hip" type="revolute"><parent link="body"/><child link="{0}_thigh"/><limit lower="-1" upper="1" effort="2" '
       'velocity="3"/></joint><joint name="{0}_knee" type="revolute"><parent link="{0}_thigh"/><child link="{0}_shin"/>'
       '<limit lower="-2" upper="0" effort="2" velocity="3"/></joint><link name="{0}_thigh"/><link name="{0}_shin"/>\n')
BODY = '<robot name="own">\n<link name="body"/>\n' + "".join(map(LEG.format, ("fl", "fr", "rl", "rr"))) + "</robot>\n"


def test_a_robot_that_walks_is_not_said_to_have_wheels(tmp_path):
    """A speed command and an odometry say that it moves, and nothing says on what."""
    facts = facts_of(FILES | {"own/src/own.cpp": LEGS, "own/urdf/own.urdf": BODY}, tmp_path)
    try:
        body = compose.body_of(facts, {}, load(drafts=True))
    except compose.NotRead:
        return
    assert not body.startswith("wheeled")


WHEEL = ('<joint name="{0}_wheel_joint" type="continuous"><parent link="body"/><child link="{0}_wheel"/><axis xyz="0 1 0"/></joint>'
         '<link name="{0}_wheel"/>\n')


def test_a_robot_with_wheels_keeps_its_kind_of_body(tmp_path):
    body = '<robot name="own">\n<link name="body"/>\n' + "".join(map(WHEEL.format, ("left", "right"))) + "</robot>\n"
    facts = facts_of(FILES | {"own/src/own.cpp": LEGS.replace("legs", "marks"), "own/urdf/own.urdf": body}, tmp_path)
    assert compose.body_of(facts, {}, load(drafts=True)) == "wheeled_base"
