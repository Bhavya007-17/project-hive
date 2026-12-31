"""`-r __ns:=/x` moves every relative topic of a node, and `-r node:__ns:=/x` only those of the node with that name.
A spawner hands both on to its controllers. Written by the matcher; every name is made up."""

import pytest

from .test_break_ros_arguments import FILES, LAUNCH, OLD, names, plain, walked

MOVED = "/left" + OLD
CASES = {  # what the manager and the spawner get, and where the controller then listens
    "manager": ({"arguments": ["--ros-args", "-r", "__ns:=/left"]}, [], MOVED),
    "manager, for another node": ({"arguments": ["--ros-args", "-r", "lidar:__ns:=/left"]}, [], OLD),
    "manager, new name for another node": ({"arguments": ["--ros-args", "-r", "lidar:__node:=front"]}, [], OLD),
    # controller_manager.cpp of ros2_control, determine_controller_node_options: such a rule of the manager is not handed on
    "manager, for the controller": ({"arguments": ["--ros-args", "-r", "diff_cont:__ns:=/left"]}, [], OLD),
    "spawner": ({}, ["--controller-ros-args", "-r __ns:=/left"], MOVED),
    "spawner, for another controller": ({}, ["--controller-ros-args", "-r lidar:__ns:=/left"], OLD),
    "spawner, new name": ({}, ["--controller-ros-args", "-r __node:=drive"], "/drive/cmd_vel"),
    "manager before spawner": ({"arguments": ["--ros-args", "-r", f"{OLD}:=/first/cmd_vel"]},
                               ["--controller-ros-args", f"-r {OLD}:=/second/cmd_vel"], "/first/cmd_vel"),
    "a topic by its address": ({"arguments": ["--ros-args", "-r", f"rostopic://{OLD}:=/drive/cmd_vel"]}, [], "/drive/cmd_vel"),
}


@pytest.mark.parametrize("way", ["plain code", "after the sandbox"])
@pytest.mark.parametrize("case", CASES)
def test_the_controller_listens_where_ros_puts_it(case, way, tmp_path, monkeypatch):
    manager, spawner, right = CASES[case]
    known, gaps = names(tmp_path, monkeypatch, FILES | {LAUNCH: plain(manager, spawner)},
                        walked(manager, spawner) if way != "plain code" else ())
    assert known == {right} or (not known and gaps), known
