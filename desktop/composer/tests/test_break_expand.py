"""What a walked launch file leaves out without a word. The launch files are written here by hand. Needs gVisor, like
test_sandbox_expand.py, and runs in the same way."""

import os
import shutil
from pathlib import Path

import pytest
from hive_composer.read import pipeline
from hive_composer.sandbox import setups

from .test_sandbox_expand import BOX, CODE, asked  # noqa: F401

pytestmark = pytest.mark.sandbox
PACKAGE = "<package><name>small_robot</name></package>"
TOP = """import os
from launch import LaunchDescription
from launch.actions import RegisterEventHandler
from launch.substitutions import EnvironmentVariable, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    return LaunchDescription([
"""


def read(folder: Path, body: str, **files):
    """The findings of a robot with one launch file, whose description holds `body`."""
    code = folder / "code/small_robot"
    for name, text in {"package.xml": PACKAGE, "launch/up.launch.py": TOP + body + "\n    ])\n", **files}.items():
        (code / name).parent.mkdir(parents=True, exist_ok=True)
        (code / name).write_text(text, "utf-8", newline="\n")
    message = {"schema": "hive.intake/v1", "robot_id": "rover-01", "by": "Maya",
               "not_provided": ["urdf", "param_file", "deploy_config", "user_doc"],
               "inputs": [{"kind": "code", "path": "small_robot"} | CODE]}
    return pipeline.read(message, folder / "work", Path(os.environ["BETTERLEAKS"]), "rover-01", None,
                         lambda repo, commit, target: shutil.copytree(code, target / "small_robot"),
                         jobs=lambda taken, cleaned: setups.jobs(message, taken, cleaned, "", folder / "setups.json", BOX)).facts


def said(facts, word: str) -> list[str]:
    return [one["text"] for one in facts["gaps"] if word in one["text"]]


def programs(facts) -> set[str]:
    return {one["program"] for one in facts["launch_nodes"]}


def test_a_settings_file_that_is_not_there_is_a_gap(asked, tmp_path):  # noqa: F811
    """`install` may put a file elsewhere than the code holds it. launch only warns, and the node runs without its settings."""
    facts = read(tmp_path, """Node(package="small_robot", executable="base", name="base",
        parameters=[PathJoinSubstitution([FindPackageShare("small_robot"), "installed", "base.yaml"])])""",
                 **{"config/base.yaml": "base:\n  ros__parameters:\n    max_speed: 0.3\n"})
    assert programs(facts) == {"base"} and said(facts, "base.yaml")


def test_a_node_that_starts_after_another_one_ended_is_read(asked, tmp_path):  # noqa: F811
    facts = read(tmp_path, """Node(package="small_robot", executable="calibrate",
        on_exit=[Node(package="small_robot", executable="base")])""")
    assert programs(facts) == {"calibrate", "base"} or said(facts, "on_exit")


@pytest.mark.parametrize("word", [
    'EnvironmentVariable("ROBOT_MODEL", default_value="small")', 'os.environ.get("ROBOT_MODEL", "small")'])
def test_a_default_in_place_of_a_variable_of_the_robot_is_a_gap(asked, tmp_path, word):  # noqa: F811
    """Only the robot knows the variable. What its launch file takes without it is a guess about this robot."""
    facts = read(tmp_path, f"""Node(package="small_robot", executable="base", parameters=[{{"model": {word}}}])""")
    assert said(facts, "ROBOT_MODEL")


def test_a_variable_that_the_start_script_sets_counts(asked, tmp_path):  # noqa: F811
    facts = read(tmp_path, """Node(package="small_robot", executable=os.environ.get("ROBOT_MODEL", "small"))""",
                 **{"start.sh": "#!/bin/bash\nexport ROBOT_MODEL=large\nros2 launch small_robot up.launch.py\n"})
    assert programs(facts) == {"large"} or said(facts, "ROBOT_MODEL")
