"""One odd value in one field that a format checks must never cost the whole reading of a robot."""

import os

import pytest

from .test_break_parse import facts_of
from .test_break_parse_odd import CPP, PYTHON, names

pytestmark = pytest.mark.skipif(not os.environ.get("BETTERLEAKS"), reason="BETTERLEAKS is not set: the programs were NOT read")

URDF = '<robot name="own">\n<link name="base"/>\n<link name="arm"/>\n%s\n</robot>\n'
JOINT = '<joint name="%s" type="revolute"><parent link="base"/><child link="arm"/><axis xyz="0 0 1"/>%s</joint>'
LIMIT = '<limit lower="%s" upper="%s" velocity="%s" effort="%s"/>'


@pytest.mark.parametrize("body", [
    JOINT % ("turn", LIMIT % (1, -1, 1, 1)),
    JOINT % ("turn", LIMIT % (-1, 1, -2, 1)),
    JOINT % ("turn", LIMIT % (-1, 1, 1, -5)),
    JOINT % ("turn", LIMIT % ("nan", 1, "inf", 1)),
    JOINT % ("", LIMIT % (-1, 1, 1, 1)),
    JOINT % ("  ", LIMIT % (-1, 1, 1, 1)),
    '<link name=""/>',
    '<link name=" "/>',
])
def test_an_odd_body_file(tmp_path, body):
    facts = facts_of({"own/urdf/own.urdf": URDF % body, "own/src/own.cpp": CPP % ""}, tmp_path)
    assert names(facts) == {"/ready"}


@pytest.mark.parametrize("text", [
    "x: " + "9" * 400, "x: [" + "9" * 400 + "]", '"": 1', "x: []", "x: [[a]]", "x: [1, null]",
    'x: ""', "? [a]\n    : 1", "x: 2001-13-45", "x: !!python/name:os.system ''",
])
def test_an_odd_parameter_file(tmp_path, text):
    body = f"own:\n  ros__parameters:\n    {text}\n"
    facts = facts_of({"own/config/own.yaml": body, "own/src/own.cpp": CPP % ""}, tmp_path)
    assert names(facts) == {"/ready"}


@pytest.mark.parametrize("call", [
    'this->declare_parameter("", 1);',
    'this->declare_parameter("  ", 1);',
    'this->declare_parameter("x", %s);' % ("9" * 400),
    'odd_ = this->create_publisher<std_msgs::msg::Bool>("", 10);',
    'odd_ = this->create_publisher<std_msgs::msg::Bool>("/ok", -1);',
    'msg.header.frame_id = "";\n  ready_->publish(msg);',
    'msg.header.frame_id = "  ";\n  ready_->publish(msg);',
    'auto n = std::make_shared<rclcpp::Node>("");',
])
def test_an_odd_call_in_cpp(tmp_path, call):
    facts = facts_of({"own/src/own.cpp": CPP % call}, tmp_path)
    assert "/ready" in names(facts)


@pytest.mark.parametrize("call", ['self.declare_parameter("", 1)', f'self.declare_parameter("x", {"9" * 400})',
                                  'self.declare_parameter(" ", [None])'])
def test_an_odd_call_in_python(tmp_path, call):
    facts = facts_of({"own/own/other.py": PYTHON % call}, tmp_path)
    assert names(facts) == {"/stop"}


@pytest.mark.parametrize("node", [
    'Node(package="", executable="own", name="")',
    'Node(package="own", executable="", namespace="")',
    'Node(package="own", executable="own", remappings=[("", "")], parameters=[{"": 1}], arguments=[""])',
    'Node(package="own", executable="own", parameters=[{"x": %s}])' % ("9" * 400),
    'IncludeLaunchDescription("")',
])
def test_an_odd_launch_file(tmp_path, node):
    text = f"""from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    return LaunchDescription([{node}])
"""
    facts = facts_of({"own/launch/own.launch.py": text, "own/src/own.cpp": CPP % ""}, tmp_path)
    assert names(facts) == {"/ready"}


@pytest.mark.parametrize("inner", [
    "<name></name>", "<name>own</name><version></version><depend></depend>", "<name>own</name><license></license>",
    "<name>  </name>",
])
def test_an_odd_package_file(tmp_path, inner):
    facts = facts_of({"own/package.xml": f"<package>{inner}</package>", "own/src/own.cpp": CPP % ""}, tmp_path)
    assert names(facts) == {"/ready"}
