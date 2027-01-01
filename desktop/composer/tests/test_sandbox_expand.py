"""From a person's files to the facts of the picked setup, through the real sandbox and a small robot made by hand.

It needs gVisor; HIVE_TEST_GVISOR_PLATFORM as in test_sandbox_walls.py.
"""

import json
import os
import shutil
from pathlib import Path

import pytest
from hive_composer.read import pipeline
from hive_composer.sandbox import box, setups
from hive_composer.sandbox.box import Box, JobFailed

pytestmark = pytest.mark.sandbox
ROBOT = Path(__file__).parent / "sandbox/robot"
BOX = Box(platform=os.environ.get("HIVE_TEST_GVISOR_PLATFORM", box.PLATFORM))
CODE = {"repo": "https://example.com/small_robot", "commit": "a" * 40}
BRINGUP = "small_robot/launch/bringup.launch.py"


def read(folder: Path, picked: str = "", **more):
    message = {"schema": "hive.intake/v1", "robot_id": "rover-01", "by": "Maya", "not_provided": ["param_file", "deploy_config", "user_doc"],
               "inputs": [{"kind": "code", "path": "small_robot"} | CODE,
                          {"kind": "urdf", "path": "small_robot/urdf/small.urdf.xacro"} | CODE | more]}
    shutil.rmtree(folder / "work", ignore_errors=True)
    return pipeline.read(message, folder / "work", Path(os.environ["BETTERLEAKS"]), "rover-01", None,
                         lambda repo, commit, target: shutil.copytree(ROBOT, target / "small_robot"),
                         jobs=lambda taken, cleaned: setups.jobs(message, taken, cleaned, picked, folder / "setups.json", BOX))


def joints(done) -> list[dict]:
    return [one for one in done.facts["facts"] if one["kind"] == "joint"]


@pytest.fixture(scope="module")
def asked(tmp_path_factory):
    """The folder of a first reading, and the setups that it found."""
    if not os.environ.get("BETTERLEAKS"):
        pytest.skip("BETTERLEAKS IS NOT SET, NOTHING WAS EXPANDED")
    folder = tmp_path_factory.mktemp("run")
    try:
        BOX.run({"do": "xacro", "file": "robot/urdf/small.urdf.xacro", "arguments": {}}, {"robot": ROBOT})
    except JobFailed as wrong:
        if wrong.why == "no_box":
            pytest.skip(f"NO SANDBOX, NOTHING WAS EXPANDED: {wrong}")
        raise
    with pytest.raises(setups.Several) as several:
        read(folder)
    return folder, {one["title"]: one["setup_id"] for one in several.value.listed}


def test_every_different_setup_is_listed_once(asked):
    assert list(asked[1]) == [
        f"small_robot/start.sh: {BRINGUP} arm:=true port:=/dev/ttyACM0", BRINGUP,
        "small_robot/launch/needs.launch.py", f"{BRINGUP} arm:=true"]  # `log` changes nothing


def test_the_picked_setup_gives_the_facts(asked):
    folder, listed = asked
    done = read(folder, next(iter(listed.values())))
    [expanded] = [one for one in done.facts["inputs"] if "recipe" in one]
    assert expanded["recipe"]["arguments"] == {"arm": "true", "port": "/dev/ttyACM0"} and expanded["recipe"]["version"]
    assert {(one["package"], one["program"]) for one in done.facts["launch_nodes"]} == {
        ("robot_state_publisher", "robot_state_publisher"), ("small_robot", "base"), ("small_robot", "arm")}
    [joint] = joints(done)
    assert joint["value"] == "arm_joint" and joint["sources"][0]["input"] == expanded["id"]
    assert read(folder, next(iter(listed.values()))).facts == done.facts


def test_a_settings_file_of_a_package_that_nobody_has_is_a_gap(asked):
    folder, listed = asked
    done = read(folder, listed["small_robot/launch/needs.launch.py"])
    assert "node gets its settings from a.yaml of the package gone, which is neither in the code nor in the sandbox." in [
        one["text"] for one in done.facts["gaps"]]


def test_the_arguments_of_the_real_robot_stand_against_the_launch_file(asked):
    folder, listed = asked
    done = read(folder, listed[BRINGUP], xacro_args=["arm:=true"])
    assert joints(done) == [] and any("another body" in one["text"] for one in done.facts["gaps"])


def run(folder: Path, name: str, text: str) -> dict:
    """result.json of one file with this content."""
    (folder / name).write_text(text, "utf-8", newline="\n")
    return json.loads(BOX.run({"do": name.rpartition(".")[2].replace("py", "launch"), "file": f"code1/{name}", "arguments": {}},
                              {"code1": folder})["result.json"])


def test_a_body_that_asks_for_a_variable_of_the_robot_says_so(asked, tmp_path):
    result = run(tmp_path, "body.xacro", '<robot name="$(optenv ROBOT_MODEL small)" xmlns:xacro="http://www.ros.org/wiki/xacro"/>')
    assert ["ROBOT_MODEL" in one for one in result["unsure"]] == [True]


def test_words_for_ros_come_out_as_words_for_ros(asked, tmp_path):
    """Without the marker that ROS puts before them, a new name in `ros_arguments` reads like a word of the program."""
    result = run(tmp_path, "up.launch.py", """from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    return LaunchDescription([
        Node(package="a", executable="both", arguments=["--fast"], ros_arguments=["-r", "/cmd_vel:=/base/cmd_vel"]),
        Node(package="a", executable="own", arguments=["--fast"]),
    ])
""")
    assert {one["program"]: one["arguments"] for one in result["nodes"]} == {
        "both": ["--fast", "--ros-args", "-r", "/cmd_vel:=/base/cmd_vel", "--"], "own": ["--fast"]}


def test_only_what_the_files_of_the_robot_ask_for_is_unsure(asked, tmp_path):
    """launch itself and the other packages ask for many variables, and a program whose end stops everything starts nothing."""
    result = run(tmp_path, "up.launch.py", """import os
from launch import LaunchDescription
from launch.actions import Shutdown
from launch_ros.actions import Node


def generate_launch_description():
    model = os.environ["ROBOT_MODEL"] if "ROBOT_MODEL" in os.environ else os.getenv("OTHER_MODEL", "small")
    return LaunchDescription([Node(package="a", executable=model, on_exit=Shutdown(), parameters=[{"home": os.environ["HOME"]}])])
""")
    assert [one.split()[2] for one in result["unsure"]] == ["ROBOT_MODEL", "OTHER_MODEL", "HOME"]
    assert [one["program"] for one in result["nodes"]] == ["small"] and result["not_followed"] == []


def test_a_package_is_laid_out_as_its_build_installs_it(asked, tmp_path):
    """Many robots on ros2_control have their launch files in bringup/launch, and find them as <package>/launch."""
    for name, text in {
        "package.xml": "<package><name>own</name></package>",
        "CMakeLists.txt": "install(DIRECTORY description/urdf DESTINATION share/own)\n"
                          "install(DIRECTORY bringup/launch bringup/config DESTINATION share/${PROJECT_NAME})\n",
        "description/urdf/own.urdf.xacro": "<robot name='own'><link name='base'/></robot>",
        "bringup/config/own.yaml": "own:\n  ros__parameters:\n    speed: 1.0\n",
    }.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, "utf-8")
    (tmp_path / "bringup/launch").mkdir()
    result = run(tmp_path, "bringup/launch/own.launch.py", """from launch import LaunchDescription
from launch.substitutions import Command, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    own = FindPackageShare("own")
    body = Command(["xacro ", PathJoinSubstitution([own, "urdf", "own.urdf.xacro"])])
    return LaunchDescription([Node(package="own", executable="own", parameters=[
        PathJoinSubstitution([own, "config", "own.yaml"]), {"robot_description": body}])])
""")
    [node] = result["nodes"]
    assert node["settings"][0] == {"file": "code1/bringup/config/own.yaml"}  # the robot's file, not the link


def test_a_robot_model_that_must_be_named_is_a_choice_for_a_person(asked, tmp_path):
    (tmp_path / "up.launch.py").write_text("""from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    return LaunchDescription([DeclareLaunchArgument("model", choices=["small", "big"]),
                              Node(package="own", executable=["arm_", LaunchConfiguration("model")])])
""", "utf-8")
    result = json.loads(BOX.run({"do": "compare", "file": "code1/up.launch.py", "arguments": {}}, {"code1": tmp_path})["result.json"])
    assert [one["arguments"] for one in result["sets"]] == [{"model": "small"}, {"model": "big"}]
    assert len({one["hash"] for one in result["sets"]}) == 2
