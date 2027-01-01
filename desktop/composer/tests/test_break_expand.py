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


def read(folder: Path, body: str, picked: str = "", **files):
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
                         jobs=lambda taken, cleaned: setups.jobs(message, taken, cleaned, picked, folder / "setups.json", BOX)).facts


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
    robot = ("""Node(package="small_robot", executable=os.environ.get("ROBOT_MODEL", "small"))""",)
    script = {"start.sh": "#!/bin/bash\nexport ROBOT_MODEL=large\nros2 launch small_robot up.launch.py\n"}
    with pytest.raises(setups.Several) as several:  # the launch file alone starts another robot
        read(tmp_path / "list", *robot, **script)
    first = several.value.listed[0]
    assert first["title"].startswith("small_robot/start.sh: ROBOT_MODEL=large ")
    facts = read(tmp_path / "picked", *robot, first["setup_id"], **script)
    assert programs(facts) == {"large"} and not said(facts, "ROBOT_MODEL")


def test_a_file_that_cannot_go_on_without_a_variable_says_how_to_hand_it_in(asked, tmp_path):  # noqa: F811
    facts = read(tmp_path, """Node(package="small_robot", executable=os.environ["ROBOT_MODEL"])""")
    assert any("export ROBOT_MODEL=..." in one for one in said(facts, "could not be expanded"))


DESCRIBED = """        Node(package="robot_state_publisher", executable="robot_state_publisher", NAMEDparameters=[{"robot_description": "<robot name='a'/>", "rate": 5.0}]),
        TimerAction(period=3.0, actions=[Node(package="controller_manager", executable="ros2_control_node", parameters=[
            {"robot_description": Command(["ros2 param get --hide-type /robot_state_publisher robot_description"])}])])"""


@pytest.mark.parametrize(("body", "asks"), [
    (DESCRIBED.replace("NAMED", ""), False),
    (DESCRIBED.replace("NAMED", 'name="robot_state_publisher", '), False),
    (DESCRIBED.replace("NAMED", 'name="other", '), True),
    (DESCRIBED.replace("NAMED", 'namespace="left", '), True),
    (DESCRIBED.replace("NAMED", "").replace("publisher robot_description", "publisher gone"), True),
    (DESCRIBED.replace("NAMED", "").replace("publisher robot_description", "publisher rate"), True),
    (DESCRIBED.replace("NAMED", "").replace("--hide-type ", ""), True),
])
def test_a_launch_file_that_asks_a_node_it_has_started_gets_the_setting(asked, tmp_path, body, asks):  # noqa: F811
    """Two of 32 robots, and the course that many small robots follow. No node runs here, but what the file gives it is known.
    Anything else that a launch file asks a running robot stays a gap in plain words."""
    top = TOP.replace("import RegisterEventHandler", "import RegisterEventHandler, TimerAction").replace("import Env", "import Command, Env")
    facts = read(tmp_path, "", **{"launch/up.launch.py": f"{top}{body}\n    ])\n"})
    assert bool(said(facts, "asks the running robot")) == asks
    if not asks:
        first, second = ([one["file"] for one in node["settings"] if "file" in one] for node in facts["launch_nodes"])
        assert programs(facts) == {"robot_state_publisher", "ros2_control_node"} and first == second == ["robot_1.urdf"]
