"""A file of a few hundred bytes must not grow into millions of entries, or hours, when it is read. Shown with small sizes.

ROS takes no alias in a parameter file at all: "Will not support aliasing at line", rcl_yaml_param_parser/src/parse.c:884 of
ros2/rcl, commit a8c02c9b. So no value of such a file is one that the robot has. In a launch file ROS does take one
(yaml.safe_load in launch_yaml/parser.py, branch jazzy), so there it is a limit of the Composer, and the gap must say so."""

import os
import time

import pytest

from .test_break_parse import facts_of

pytestmark = pytest.mark.skipif(not os.environ.get("BETTERLEAKS"), reason="BETTERLEAKS is not set: the programs were NOT read")
SETTINGS = "own:\n  ros__parameters:\n    l0: &l0 {a: 1, b: 2}\n"
GROUPS = "launch:\n- group: &g0\n  - node: {pkg: own, exec: own}\n  - node: {pkg: own, exec: other}\n"


def said_about(facts, name):
    return [one for one in facts["gaps"] if name in one["text"] and one["kind"] == "unreadable_source"]


@pytest.mark.parametrize("levels", [1, 8])
def test_a_parameter_file_with_an_alias_gives_no_value_and_a_gap(tmp_path, levels):
    text = SETTINGS + "".join(f"    l{n}: &l{n} {{a: *l{n - 1}, b: *l{n - 1}}}\n" for n in range(1, levels + 1))
    facts = facts_of({"own/config/own.yaml": text, "own/config/good.yaml": "own:\n  ros__parameters:\n    speed: 0.3\n"}, tmp_path)
    assert [one["name"] for one in facts["facts"] if one["kind"] == "parameter"] == ["speed"]
    assert said_about(facts, "own/config/own.yaml")


def test_a_merged_setting_is_not_named_after_the_sign_that_merges(tmp_path):
    text = SETTINGS + "    right:\n      <<: *l0\n      c: 3\n"
    facts = facts_of({"own/config/own.yaml": text}, tmp_path)
    assert not [one for one in facts["facts"] if "<<" in one.get("name", "")]
    assert said_about(facts, "own/config/own.yaml")


@pytest.mark.parametrize("later", ["b: &one {c: 1}\nd: *one\n", "b: [\n"], ids=["an alias", "broken"])
def test_a_later_part_that_ros_refuses_takes_the_whole_parameter_file_with_it(tmp_path, later):
    facts = facts_of({"own/config/own.yaml": "own:\n  ros__parameters:\n    speed: 0.3\n---\n" + later}, tmp_path)
    assert not [one for one in facts["facts"] if one["kind"] == "parameter"]
    assert said_about(facts, "own/config/own.yaml")


def test_groups_of_a_launch_file_that_repeat_through_an_alias_are_not_followed(tmp_path):
    text = GROUPS + "".join(f"- group: &g{n}\n  - group: *g{n - 1}\n  - group: *g{n - 1}\n" for n in range(1, 9))
    facts = facts_of({"own/launch/own.launch.yaml": text}, tmp_path)
    assert len(facts["launch_nodes"]) < 20
    said = said_about(facts, "own/launch/own.launch.yaml")
    assert len(said) == 1 and "alias" in said[0]["text"] and "not readable" not in said[0]["text"]


def test_a_list_of_lists_in_a_launch_file_is_followed_once(tmp_path):
    """16 levels took about 7 seconds, and each one more doubles it."""
    text = ("from launch import LaunchDescription\nfrom launch_ros.actions import Node\n\n\ndef generate_launch_description():\n"
            "    v0 = Node(package='own', executable='own')\n" + "".join(f"    v{n} = [v{n - 1}, v{n - 1}]\n" for n in range(1, 17))
            + "    return LaunchDescription(v16)\n")
    began = time.monotonic()
    facts = facts_of({"own/launch/own.launch.py": text}, tmp_path)
    assert [one["program"] for one in facts["launch_nodes"]] == ["own"]
    assert time.monotonic() - began < 3
