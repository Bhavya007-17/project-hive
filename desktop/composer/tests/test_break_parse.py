"""Small programs that are easy to read wrongly. Written by the reviewer, not by the owner of the parsers."""

import os

import pytest
from hive_composer.read import pipeline

PROGRAM = os.environ.get("BETTERLEAKS")
pytestmark = pytest.mark.skipif(not PROGRAM, reason="BETTERLEAKS is not set: the programs were NOT read")
PACKAGE = """<?xml version="1.0"?>
<package format="3">
  <name>own</name>
  <version>1.0.0</version>
  <description>x</description>
  <maintainer email="nobody@example.org">x</maintainer>
  <license>MIT</license>
</package>
"""
LIST = """#include <rclcpp/rclcpp.hpp>
#include <geometry_msgs/msg/twist.hpp>
#include <nav_msgs/msg/odometry.hpp>
#include <std_msgs/msg/bool.hpp>

class Own : public rclcpp::Node
{
public:
  Own(std::string prefix) :
    Node("own"),
    first_{0},
    second_{0},
    third_{false},
    fourth_{false},
    fifth_{false},
    light_{this->create_publisher<std_msgs::msg::Bool>(prefix + "light", 10)},
    horn_{this->create_publisher<std_msgs::msg::Bool>(prefix + "horn", 10)},
    odom_{this->create_publisher<nav_msgs::msg::Odometry>("/odom", 10)},
    ready_{this->create_publisher<std_msgs::msg::Bool>("/ready", 10)}
  {
  }
};
"""
BODY = """#include <rclcpp/rclcpp.hpp>
#include <std_msgs/msg/bool.hpp>

Own::Own() : Node("own")
{
  ready_ = this->create_publisher<std_msgs::msg::Bool>("/ready", 10);
}
"""
PYTHON = """from rclpy.node import Node
from std_msgs.msg import Bool


class Other(Node):
    def __init__(self):
        super().__init__("other")
        self.create_publisher(Bool, "/ready", 10)
"""


def facts_of(files, place):
    def fetch(repo, commit, folder):
        for name, text in ({"own/package.xml": PACKAGE} | files).items():
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_text(text, "utf-8")
    message = {"schema": "hive.intake/v1", "robot_id": "rover-01", "not_provided": ["deploy_config"], "by": "Tester",
               "security": "none", "other_command_sources": [],
               "inputs": [{"kind": "code", "path": ".", "repo": "https://example.org/x", "commit": "7" * 40}]}
    return pipeline.read(message, place / "run", PROGRAM, "own", None, fetch).facts


def test_the_quote_of_every_name_in_a_list_of_members_shows_that_name(tmp_path):
    facts = facts_of({"own/src/own.cpp": LIST}, tmp_path)
    found = {one["value"]: source["quote"] for one in facts["facts"] if one["kind"] == "topic" for source in one["sources"]}
    assert set(found) == {"/odom", "/ready"}
    assert all(name in quote for name, quote in found.items())
    asked = {one["id"]: one["source"]["quote"] for one in facts["unclear"] if one["id"].endswith(".topic")}
    assert len(asked) == 2
    assert {word for word in ("light", "horn") for ident, quote in asked.items() if word in ident and word in quote} == {
        "light", "horn"}


def test_a_topic_that_two_programs_send_keeps_both_places(tmp_path):
    facts = facts_of({"own/src/own.cpp": BODY, "own/own/other.py": PYTHON}, tmp_path)
    places = {source["file"] for one in facts["facts"] if one["value"] == "/ready" for source in one["sources"]}
    assert places == {"own/src/own.cpp", "own/own/other.py"}
