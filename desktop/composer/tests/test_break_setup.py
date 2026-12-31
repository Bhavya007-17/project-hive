"""Programs that a launch file starts in another way than as a node of the robot, plain and walked in the sandbox."""

import json

import pytest

from hive_composer.read.parse_setup import Job

from . import test_read_parse_setup as made
from .test_read_parse_setup import no_scanner  # noqa: F401

TELEOP = ["ros2", "run", "teleop_twist_keyboard", "teleop_twist_keyboard"]


def senders(facts):
    return [one["text"] for one in facts["gaps"] if one["kind"] == "command_source"]


def walked(tmp_path, **changes):
    result = json.dumps(made.RESULT | changes, indent=1) + "\n"
    return made.run(tmp_path, [made.job("launch", {"result.json": result.encode()})])


def test_a_known_sender_started_as_a_process_is_a_source_of_commands(tmp_path):
    assert senders(walked(tmp_path, processes=[{"command": TELEOP}]))


def test_a_known_sender_started_as_a_process_in_the_plain_file_is_one_too(tmp_path, monkeypatch):
    text = f'ExecuteProcess(cmd={TELEOP!r}, output="screen")\nNode(package="p", executable="drive")\n'
    monkeypatch.setitem(made.PLAIN, "p/launch/a.launch.py", text)
    assert senders(made.run(tmp_path, []))


def test_an_unknown_program_in_the_plain_file_is_told(tmp_path, monkeypatch):
    text = 'ExecuteProcess(cmd=["python3", "/opt/robot/drive_all_day.py"])\nNode(package="p", executable="drive")\n'
    monkeypatch.setitem(made.PLAIN, "p/launch/a.launch.py", text)
    found = made.run(tmp_path, [])
    said = [one["text"] for one in found["gaps"]] + [one["question"] for one in found["unclear"]]
    assert any("drive_all_day" in one for one in said)


@pytest.mark.parametrize("name", ["../a.yaml", ".hidden", "a/b.yaml"])
def test_a_file_name_that_leaves_the_folder_is_refused(tmp_path, name):
    with pytest.raises(ValueError, match="plain name"):
        made.run(tmp_path, [made.job("launch", {name: b"x"})])


@pytest.mark.parametrize("value", [float("nan"), {"deep": [1]}, None, [None]])
def test_a_setting_that_is_no_value_is_asked_and_never_a_fact(tmp_path, value):
    node = made.RESULT["nodes"][0] | {"settings": [{"name": "max_speed", "value": value}]}
    found = walked(tmp_path, nodes=[node])
    assert "value" not in found["launch_nodes"][0]["settings"][0]
    assert "max_speed" in [one["name"] for one in found["unclear"]]


def test_a_password_in_an_expanded_file_is_hidden(tmp_path):
    node = made.RESULT["nodes"][0] | {"settings": [{"name": "wifi_password", "value": "made-up-secret-77"}]}
    assert "made-up-secret-77" not in json.dumps(walked(tmp_path, nodes=[node]))


def test_what_a_failed_launch_file_says_stays_when_another_was_walked(tmp_path, monkeypatch):
    text = 'Node(package="teleop_twist_joy", executable="teleop_node")\n'
    monkeypatch.setitem(made.PLAIN, "p/launch/b.launch.py", text)
    walked_a = made.both()[1]
    failed_b = Job(("code1",), "launch", "1", "p/launch/b.launch.py", {}, {}, "A package is missing.")
    assert senders(made.run(tmp_path / "failed", [failed_b]))
    assert senders(made.run(tmp_path / "mixed", [walked_a, failed_b]))


def test_an_expanded_body_does_not_take_away_the_body_that_failed(tmp_path, monkeypatch):
    monkeypatch.setitem(made.PLAIN, "p/urdf/arm.urdf", '<robot name="arm"><link name="arm_base"/></robot>')
    failed = Job(("code1",), "xacro", "1", "p/urdf/arm.urdf", {}, {}, "The file is broken.")
    found = made.run(tmp_path, [made.both()[0], failed])
    assert "arm_base" in made.values(found, "link")
