"""ROS gives a node its new name first, and a rule for one node (`-r drive:__ns:=/left`) is then compared with that new name:
rcl/src/rcl/node.c:209-229 and remap.c:122 of ros2/rcl, commit a8c02c9b. Only `x:__node:=y` itself is compared with the name
that stands in the code. Every name is made up."""

import os

import pytest

from .test_break_parse import facts_of
from .test_break_ros_arguments import FILES, LAUNCH, names, plain

pytestmark = pytest.mark.skipif(not os.environ.get("BETTERLEAKS"), reason="BETTERLEAKS is not set: the programs were NOT read")
SPAWNER = {  # what the spawner hands to diff_cont, whose topic is ~/cmd_vel, and where it then listens
    "namespace for the new name": ("-r __node:=drive -r drive:__ns:=/left", "/left/drive/cmd_vel"),
    "the other way around": ("-r drive:__ns:=/left -r __node:=drive", "/left/drive/cmd_vel"),
    "namespace for the old name": ("-r __node:=drive -r diff_cont:__ns:=/left", "/drive/cmd_vel"),
    "topic for the new name": ("-r __node:=drive -r drive:/drive/cmd_vel:=/moved", "/moved"),
    "topic for the old name": ("-r __node:=drive -r diff_cont:/drive/cmd_vel:=/moved", "/drive/cmd_vel"),
}
NODE = ("from launch import LaunchDescription\nfrom launch_ros.actions import Node\n\n\ndef generate_launch_description():\n"
        "    return LaunchDescription([Node(package='own', executable='own', name='own', arguments={})])\n")


@pytest.mark.parametrize("case", SPAWNER)
def test_a_rule_for_one_controller_means_its_new_name(case, tmp_path, monkeypatch):
    words, right = SPAWNER[case]
    known, gaps = names(tmp_path, monkeypatch, FILES | {LAUNCH: plain({}, ["--controller-ros-args", words])}, ())
    assert known == {right} or (not known and gaps), known


@pytest.mark.parametrize(("rules", "name", "namespace"), [
    (["__node:=drive", "drive:__ns:=/left"], "drive", "/left"),
    (["__node:=drive", "own:__ns:=/left"], "drive", ""),
    (["own:__ns:=/left"], "own", "/left"),
])
def test_a_rule_for_one_node_of_a_launch_file_means_its_new_name(tmp_path, rules, name, namespace):
    words = ["--ros-args"] + [word for rule in rules for word in ("-r", rule)]
    [node] = facts_of({"own/launch/own.launch.py": NODE.format(words)}, tmp_path)["launch_nodes"]
    assert (node.get("name", ""), node.get("namespace", "")) == (name, namespace)


def test_a_new_name_for_a_name_in_the_code_that_nobody_knows_is_open(tmp_path):
    """The launch file calls the node `own`. Whether its code does too is not known here, so the rule may hold or not."""
    facts = facts_of({"own/launch/own.launch.py": NODE.format(["--ros-args", "-r", "own:__node:=drive"])}, tmp_path)
    [node] = facts["launch_nodes"]
    assert node.get("name", "") != "drive" and any("{" in one["from"] for one in node["renames"])
