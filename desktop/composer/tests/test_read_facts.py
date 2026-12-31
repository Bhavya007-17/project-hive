"""The facts file of the made-up tiny robot, and of the three robots of task s3 when their clones are here."""

import hashlib
import json
import os
import shutil
from pathlib import Path

import pytest

import hive_models.clean_copy
from hive_models.code_readers import read_spots
from hive_composer import shapes
from hive_composer.read import pipeline

TINY = Path(__file__).parent / "shapes/tiny_robot"
REPOS = Path.home() / "composer-work/repos"


@pytest.fixture
def no_scanner(monkeypatch):
    monkeypatch.setattr(hive_models.clean_copy, "scan", lambda program, folder: [])


def run(tmp_path, source, path=".", robot="Tiny Base"):
    def fetch(repo, commit, folder):
        for file in source.rglob("*"):
            if file.is_file() and ".git" not in file.relative_to(source).parts:
                target = folder / file.relative_to(source)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(file.read_bytes())

    message = {"schema": "hive.intake/v1", "robot_id": "rover-01", "not_provided": ["deploy_config"], "by": "Tester",
               "inputs": [{"kind": "code", "repo": "https://example.org/made-up/r", "commit": "1" * 40, "path": path}]}
    return pipeline.read(message, tmp_path, Path("betterleaks"), robot, fetcher=fetch)


def entries(facts):
    """Every entry, settled or not."""
    return facts["facts"] + facts["unclear"]


def test_the_tiny_robot(tmp_path, no_scanner):
    facts = run(tmp_path, TINY).facts
    by_value = {(one["kind"], one["value"]) for one in facts["facts"] if isinstance(one["value"], str)}
    assert ("topic", "/cmd_vel") in by_value and ("joint", "mast_joint") in by_value
    limit, = [one for one in facts["facts"] if one["kind"] == "position_limit"]
    assert (limit["value"], limit["unit"]) == ([-1.5, 1.5], "rad")
    odometry, = [one for one in facts["unclear"] if one["why"] == "variable"]
    assert (odometry["message_type"], odometry["direction"]) == ("nav_msgs/msg/Odometry", "publishes")
    package, = facts["packages"]
    assert [program["name"] for program in package["programs"]] == ["tiny_base_node"]
    publish, = [node for node in facts["launch_nodes"] if node.get("package") == "robot_state_publisher"]
    assert publish["hangs_on"]
    assert any(one["why"] == "launch_argument" for one in facts["unclear"])


def test_the_same_code_gives_the_same_facts_file(tmp_path, no_scanner):
    assert shapes.write(run(tmp_path / "1", TINY).facts) == shapes.write(run(tmp_path / "2", TINY).facts)


def test_the_spots_of_the_unclear_list_pass_read_spots(tmp_path, no_scanner):
    facts = run(tmp_path, TINY).facts
    spots = shapes.spots(facts, "code1", ["https://example.org/made-up/r"])
    (tmp_path / "spots.json").write_text(json.dumps(spots))
    assert len(read_spots(tmp_path / "spots.json").spots) == len(facts["unclear"])


@pytest.mark.skipif(not REPOS.is_dir() or "BETTERLEAKS" not in os.environ,
                    reason="NOT RUN: needs the clones of the three robots and $BETTERLEAKS")
@pytest.mark.parametrize(("name", "path", "parameters", "publishers"), [
    ("agilexrobotics__bunker_ros2", ".", 7, 2),
    ("nasa-jpl__osr-rover-code", "ROS/osr_control", 45, 9),
    ("ros-physical-ai__ros2_so_arm", "so_arm101_description", None, None)])
def test_three_real_robots_give_a_valid_facts_file(tmp_path, name, path, parameters, publishers):
    message = {"schema": "hive.intake/v1", "robot_id": "rover-01", "not_provided": [], "by": "Tester",
               "inputs": [{"kind": "code", "repo": "https://example.org/made-up/r", "commit": "1" * 40, "path": path}]}

    def fetch(repo, commit, folder):
        shutil.copytree(REPOS / name, folder, ignore=shutil.ignore_patterns(".git"), symlinks=True)

    facts = pipeline.read(message, tmp_path, Path(os.environ["BETTERLEAKS"]), name, fetcher=fetch).facts
    if not publishers:
        assert [one for one in facts["facts"] if one["kind"] == "position_limit" and one["value"] == [-1.91986, 1.91986]]
        assert not [gap for gap in facts["gaps"] if gap["id"].startswith("quote")]
        return
    assert not [gap for gap in facts["gaps"] if gap["id"].startswith("quote")]
    in_code = []  # (kind, direction) of every entry that the Python or C++ code of the robot states, outside launch files
    for one in entries(facts):
        source = one["sources"][0] if "sources" in one else one["source"]
        file = source["file"]
        if file.startswith("" if path == "." else path) and file.endswith((".py", ".cpp", ".hpp")) and "launch" not in file:
            if "why" not in one or one["why"] in ("variable", "no_value", "built_name"):
                in_code.append((one["id"].rpartition(".")[2], one.get("direction")))
    assert in_code.count(("topic", "publishes")) == publishers
    assert in_code.count(("parameter", None)) == parameters


def test_a_drone_gives_a_valid_facts_file(tmp_path, no_scanner):
    params = (Path(__file__).parent / "drone/made_up_px4_1.18.0.params").read_bytes()
    name = hashlib.sha256(params).hexdigest()
    (tmp_path / name).write_bytes(params)
    message = {"schema": "hive.intake/v1", "robot_id": "drone-01", "not_provided": ["code", "deploy_config"],
               "firmware": {"autopilot": "px4", "version": "1.18.0", "build_target": "x", "airframe": "4001_quad_x"},
               "by": "Tester",
               "inputs": [{"kind": "param_file", "path": "d.params", "content_hash": "sha256:" + name}]}
    facts = pipeline.read(message, tmp_path / "place", Path("betterleaks"), "made-up drone", uploads=tmp_path).facts
    speed, = [one for one in facts["facts"] if one.get("name") == "MPC_XY_VEL_MAX"]
    assert speed["value"] == 1.0 and "unit m/s" in speed["hint"] and speed["sources"][0]["kind"] == "param_file"


def made(tmp_path, files):
    for name, text in files.items():
        (tmp_path / "src" / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / "src" / name).write_bytes(text.encode())
    return run(tmp_path / "place", tmp_path / "src").facts


def test_a_setting_that_nobody_can_read_does_not_make_its_node_hang(tmp_path, no_scanner):
    facts = made(tmp_path, {"a.launch.py": (
        'Node(package="p", executable="e", parameters=[LaunchConfiguration("params_file"),\n'
        '     {"use_sim_time": LaunchConfiguration("sim")}])\n')})
    node, = facts["launch_nodes"]
    assert "hangs_on" not in node
    assert [sorted(one) for one in node["settings"]] == [["source"], ["name", "source"]]
    names = [one["name"] for one in facts["unclear"]]  # the parameter file named at run time is open too
    assert names == ["use_sim_time", 'LaunchConfiguration("params_file")']


def test_a_bare_type_name_and_a_limit_upside_down_become_gaps(tmp_path, no_scanner):
    facts = made(tmp_path, {
        "a.cpp": 'void f() { create_publisher<T>("/a", 1); create_subscription<T>(topic_, 1, cb); }\n',
        "r.urdf": ('<robot name="r"><joint name="j" type="revolute">\n'
                   '<limit lower="2" upper="1" effort="-1" velocity="1"/></joint></robot>\n')})
    assert not [one for one in facts["facts"] if one["kind"] in ("topic", "position_limit", "effort_limit")]
    asked, = facts["unclear"]
    assert "message_type" not in asked
    assert any("message type" in gap["text"] for gap in facts["gaps"])
    assert any("lower, upper" in gap["text"] or "effort" in gap["text"] for gap in facts["gaps"])
