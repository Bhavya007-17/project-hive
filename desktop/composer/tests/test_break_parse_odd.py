"""One odd word or one long line in one file must not end or stop the reading of a whole robot."""

import os
import time

import pytest

from .test_break_parse import facts_of

pytestmark = pytest.mark.skipif(not os.environ.get("BETTERLEAKS"), reason="BETTERLEAKS is not set: the programs were NOT read")
CPP = """#include <rclcpp/rclcpp.hpp>
#include <std_msgs/msg/bool.hpp>

Own::Own() : Node("own")
{
  ready_ = this->create_publisher<std_msgs::msg::Bool>("/ready", 10);
  %s
}
"""
PYTHON = """from rclpy.action import ActionServer
from rclpy.node import Node
from std_srvs.srv import Trigger


class Other(Node):
    def __init__(self):
        super().__init__("other")
        self.create_service(Trigger, "/stop", self.stop)
        %s
"""


def names(facts):
    return {one["value"] for one in facts["facts"] if one["kind"] in ("topic", "service", "action")}


@pytest.mark.parametrize("name", ["/a b", "/a-b", "/a.b", "9a", "//a", "/", "~", "$(var x)/a"])
def test_a_name_that_ros_does_not_take_is_said_and_the_rest_is_read(tmp_path, name):
    call = f'odd_ = this->create_publisher<std_msgs::msg::Bool>("{name}", 10);'
    facts = facts_of({"own/src/own.cpp": CPP % call}, tmp_path)
    assert names(facts) == {"/ready"}
    said = [one for one in facts["unclear"] if name in one["source"]["quote"]] + [
        one for one in facts["gaps"] if name in one["text"]]
    assert said


@pytest.mark.parametrize("call", ['self.create_service(Trigger, "/a b", self.stop)', 'ActionServer(self, Trigger, "/a b", self.stop)'])
def test_the_same_for_a_service_and_an_action(tmp_path, call):
    facts = facts_of({"own/own/other.py": PYTHON % call}, tmp_path)
    assert names(facts) == {"/stop"}


def test_a_long_line_does_not_hold_up_the_reading(tmp_path):
    began = time.monotonic()
    facts = facts_of({"own/src/own.cpp": CPP % ("int sum = " + " + ".join(["1"] * 1500) + ";")}, tmp_path)
    assert names(facts) == {"/ready"}
    assert time.monotonic() - began < 10


@pytest.mark.parametrize("text", ["1:30", "12:34:56", "1_000"])
def test_a_word_that_ros_reads_as_text_is_no_number(tmp_path, text):
    """ROS takes a number only when the whole word is one for strtoll or strtod; PyYAML makes 90 of 1:30."""
    facts = facts_of({"own/config/own.yaml": f"own:\n  ros__parameters:\n    start: {text}\n"}, tmp_path)
    assert [one["value"] for one in facts["facts"] if one["kind"] == "parameter"] in ([text], [])


@pytest.mark.parametrize("text, value", [
    ("y", True), ("N", False), ("on", True), ("1e-3", 0.001), ("010", 8), ("0x1A", 26), ("09", 9.0), ("-.inf", None),
    ("nan", None), ("0b101", "0b101"), ("+5", 5), ("1e3", 1000.0), ("2001-13-45", "2001-13-45"), ("'y'", "y"), ("9" * 400, "9" * 400), ("18446744073709551616", 2.0**64),
])
def test_a_parameter_is_what_ros_makes_of_the_word(tmp_path, text, value):
    """As get_value in rcl_yaml_param_parser/src/parse.c reads it: ros2/rcl, branch jazzy, commit a8c02c9b, and measured with rcl-yaml-param-parser 9.2.12 in the sandbox image. What ROS
    reads as infinity or as no number is no fact: the facts file takes finite numbers only."""
    facts = facts_of({"own/config/own.yaml": f"own:\n  ros__parameters:\n    start: {text}\n"}, tmp_path)
    found = [one["value"] for one in facts["facts"] if one["kind"] == "parameter"]
    assert found == ([] if value is None else [value]) and [type(one) for one in found] == [type(value)] * len(found)


@pytest.mark.parametrize("name, text", [
    ("up.launch.xml", '<launch><node pkg="own" exec="own"><param from="$(find-pkg-share own)/config/a.yaml"/></node>'
                      '<include file="$(find-pkg-share own)/launch/part.launch.xml"/></launch>'),
    ("up.launch.yaml", "launch:\n- node:\n    pkg: own\n    exec: own\n    param:\n    - from: $(find-pkg-share own)/config/a.yaml\n"
                       "- include:\n    file: $(find-pkg-share own)/launch/part.launch.xml\n"),
])
def test_a_file_found_in_the_share_of_a_package_is_named_as_in_python(tmp_path, name, text):
    facts = facts_of({f"own/launch/{name}": text}, tmp_path)
    include, = (one for one in facts["launch_nodes"] if one["what"] == "include")
    node, = (one for one in facts["launch_nodes"] if one["what"] == "node")
    assert include["file"] == "own/launch/part.launch.xml"
    assert [one.get("file") for one in node["settings"]] == ["own/config/a.yaml"]
