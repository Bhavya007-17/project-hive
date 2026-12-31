"""A person picked a setup and the sandbox could not expand it. The pick still holds: the run must not say that nobody
picked, and the other launch files are not the robot's. Found by library on SO-101 and turtlebot3_manipulation."""

from pathlib import Path

import pytest

import hive_models.clean_copy
from hive_composer.read import facts, parse
from hive_composer.read.intake import Intake, Taken
from hive_composer.read.parse_setup import Job, add

LAUNCH = (
    "from launch import LaunchDescription\nfrom launch_ros.actions import Node\n\n\n"
    "def generate_launch_description():\n"
    "    return LaunchDescription([Node(package='own', executable='{name}', name='{name}')])\n"
)


@pytest.fixture(autouse=True)
def no_scanner(monkeypatch):
    monkeypatch.setattr(hive_models.clean_copy, "scan", lambda program, folder: [])


def test_the_other_setups_do_not_count_after_a_pick_that_could_not_be_expanded(tmp_path):
    code_folder = tmp_path / "code"
    code_folder.mkdir()
    (code_folder / "package.xml").write_text('<package format="3"><name>own</name></package>', "utf-8")
    for name in ("real", "sim"):
        (code_folder / f"{name}.launch.py").write_text(LAUNCH.format(name=name), "utf-8")
    code = Taken("code1", "code", ".", content_hash="sha256:" + "0" * 64, commit="7" * 40,
                 repository="https://example.org/made-up/r", folder=code_folder)  # fmt: skip
    intake = Intake("rover-01", (code,), (), (), ())
    failed = Job(("code1",), "launch", "1", "code1/real.launch.py", {}, {}, "No sandbox here.")
    found, taken, _ = add(parse.read_folder(code_folder), intake, [failed], tmp_path / "place", Path("betterleaks"))
    started = facts.build(found, taken, "rover-01")["launch_nodes"]
    assert [node["name"] for node in started] == ["real"]
