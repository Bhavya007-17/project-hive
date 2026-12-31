"""Code that is written down but does not run, and names that a launch group changes. Written by the matcher, who checked the
parsers. A confirmed fact that hangs on nothing says: this is so on the robot. None of the lines below is that.
"""

import pytest
from hive_composer.read import parse, pipeline

import hive_models.clean_copy

PACKAGE = """<package format="3"><name>{name}</name><version>1.0.0</version><description>x</description>
<maintainer email="nobody@example.org">x</maintainer><license>MIT</license>
<depend>rclcpp</depend>
<depend condition="$ROS_VERSION == 1">roscpp</depend>
</package>
"""
CODE = """#include <rclcpp/rclcpp.hpp>
#include <geometry_msgs/msg/twist.hpp>
#if 0
void old(rclcpp::Node * n) { a_ = n->create_publisher<geometry_msgs::msg::Twist>("/dead", 1); }
#endif
void now(rclcpp::Node * n) {
#ifdef OLD_BOARD
  b_ = n->create_publisher<geometry_msgs::msg::Twist>("/old_board", 1);
#else
  b_ = n->create_publisher<geometry_msgs::msg::Twist>("/new_board", 1);
#endif
  c_ = n->create_publisher<geometry_msgs::msg::Twist>("/always", 1);
}
"""
GUARDED = """#ifndef OWN__A_HPP_
#define OWN__A_HPP_
#include <geometry_msgs/msg/twist.hpp>
void now(rclcpp::Node * n) { c_ = n->create_publisher<geometry_msgs::msg::Twist>("/guarded", 1); }
#endif
"""
LAUNCH = """<launch>
  <group>
    <push-ros-namespace namespace="left"/>
    <node pkg="own" exec="drive" name="drive"/>
  </group>
</launch>
"""
LAUNCH_YAML = """launch:
- group:
    - push_ros_namespace:
        namespace: left
    - node:
        pkg: own
        exec: drive
        name: drive
"""
LAUNCH_PY = """from launch import LaunchDescription
from launch.actions import GroupAction
from launch_ros.actions import Node, PushRosNamespace

def generate_launch_description():
    drive = Node(package="own", executable="drive", name="drive")
    return LaunchDescription([GroupAction([PushRosNamespace("left"), drive])])
"""
REMAP_PY = LAUNCH_PY.replace("PushRosNamespace(\"left\")", "SetRemap(\"/raw\", \"/cooked\")").replace(
    "PushRosNamespace", "SetRemap")
BODY = """<robot name="r" xmlns:xacro="http://www.ros.org/wiki/xacro">
  <link name="base"/>
  <xacro:if value="$(arg with_mast)">
    <link name="mast"/>
  </xacro:if>
</robot>
"""


@pytest.fixture
def read(tmp_path, monkeypatch):
    monkeypatch.setattr(hive_models.clean_copy, "scan", lambda program, folder: [])

    def facts(files):
        def fetch(repo, commit, folder):
            for name, text in ({"own/package.xml": PACKAGE.format(name="own")} | files).items():
                (folder / name).parent.mkdir(parents=True, exist_ok=True)
                (folder / name).write_text(text, "utf-8")

        message = {"schema": "hive.intake/v1", "robot_id": "rover-01", "not_provided": ["deploy_config"], "by": "Tester",
                   "inputs": [{"kind": "code", "repo": "https://example.org/made-up/r", "commit": "1" * 40, "path": "."}]}
        return pipeline.read(message, tmp_path, "betterleaks", "Made Up", fetcher=fetch).facts
    return facts


def sure(facts, kind):
    return {one["value"] for one in facts["facts"]
            if one["kind"] == kind and one["status"] == "confirmed" and "hangs_on" not in one}


def test_code_that_the_compiler_may_leave_out_is_not_sure(read):
    facts = read({"own/src/a.cpp": CODE, "own/include/own/a.hpp": GUARDED})
    assert sure(facts, "topic") == {"/always", "/guarded"}
    assert "/dead" not in {one["value"] for one in facts["facts"]}


@pytest.mark.parametrize("mark", ["COLCON_IGNORE", "AMENT_IGNORE", "CATKIN_IGNORE"])
def test_a_folder_that_colcon_does_not_build_gives_no_fact(read, mark):
    """The three files that colcon_ros/package_identification/ros.py and colcon_core/package_identification/ignore.py know."""
    code = 'void f(rclcpp::Node * n) { n->create_publisher<std_msgs::msg::Bool>("/unbuilt", 1); }\n'
    facts = read({f"old/{mark}": "", "old/package.xml": PACKAGE.format(name="old"), "old/src/a.cpp": code})
    assert not sure(facts, "topic") and [one["name"] for one in facts["packages"]] == ["own"]


@pytest.mark.parametrize("name, text", [("a.launch.xml", LAUNCH), ("a.launch.yaml", LAUNCH_YAML), ("a.launch.py", LAUNCH_PY)])
def test_the_namespace_of_a_launch_group_is_kept_or_the_node_hangs(read, name, text):
    node, = read({f"own/launch/{name}": text})["launch_nodes"]
    assert node.get("namespace", "").strip("/") == "left" or node.get("hangs_on")


def test_a_rename_for_a_whole_launch_group_is_kept_or_the_node_hangs(read):
    node, = read({"own/launch/a.launch.py": REMAP_PY})["launch_nodes"]
    assert node.get("renames") or node.get("hangs_on")


def test_a_yaml_launch_file_gives_every_node_with_its_line_and_its_changes(read):
    text = LAUNCH_YAML + """- node:
    pkg: own
    exec: turn
    name: turn
    remap:
      - from: /raw
        to: /cooked
    param:
      - name: rate
        value: 5
"""
    nodes = {one["name"]: one for one in read({"own/launch/a.launch.yaml": text})["launch_nodes"]}
    assert {name: one["source"]["lines"][0] for name, one in nodes.items()} == {"drive": 5, "turn": 9}
    turn = nodes["turn"]
    assert [(one["from"], one["to"]) for one in turn["renames"]] == [("/raw", "/cooked")] or turn.get("hangs_on")
    assert [(one["name"], one["value"]) for one in turn["settings"]] == [("rate", 5)] or turn.get("hangs_on")


def test_a_dependency_of_ros_1_is_none(read):
    package, = read({})["packages"]
    assert [one["name"] for one in package["depends"]] == ["rclcpp"]


def test_a_link_inside_a_xacro_condition_is_not_sure(read):
    assert sure(read({"own/urdf/r.urdf.xacro": BODY}), "link") == {"base"}


@pytest.mark.parametrize("text, value", [("1e-3", 0.001), ("+2E2", 200.0), ("10e-2", 0.1), ("'1e-3'", "1e-3")])
def test_a_number_that_ros_reads_as_a_number_is_one(tmp_path, text, value):
    (tmp_path / "p.yaml").write_text(f"node:\n  ros__parameters:\n    limit: {text}\n", "utf-8")
    (found, ) = parse.read_folder(tmp_path).settings
    assert found[1] == value and type(found[1]) is type(value)
