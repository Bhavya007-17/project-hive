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
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription, RegisterEventHandler, SetEnvironmentVariable, TimerAction
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import Command, EnvironmentVariable, LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import ComposableNodeContainer, Node, SetParameter, SetParametersFromFile
from launch_ros.descriptions import ComposableNode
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


def test_a_setting_for_all_nodes_reaches_those_behind_it_and_their_own_setting_wins(asked, tmp_path):  # noqa: F811
    """launch_ros writes such a setting only on the command line of each node."""
    facts = read(tmp_path, """Node(package="small_robot", executable="before"),
        SetParameter("max_speed", 0.3),
        SetParametersFromFile(PathJoinSubstitution([FindPackageShare("small_robot"), "config", "all.yaml"])), SetParameter("use_sim_time", True),
        Node(package="small_robot", executable="base"),
        Node(package="small_robot", executable="slow", parameters=[{"max_speed": 0.1}]),
        ComposableNodeContainer(package="rclcpp_components", executable="component_container", name="box", namespace="",
            composable_node_descriptions=[ComposableNode(package="small_robot", plugin="Part", name="part")])""",
                 **{"config/all.yaml": "/**:\n  ros__parameters:\n    rate: 5.0\n"})
    settings = {one["program"]: [one.get("value", one.get("file", "").rpartition("/")[2]) for one in one["settings"]]
                for one in facts["launch_nodes"]}
    for_all = [0.3, "all.yaml", True]
    assert settings == {"before": [], "base": for_all, "slow": [*for_all, 0.1], "component_container": for_all, "Part": [0.3, 5.0, True]}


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


IN_FILE = 'PathJoinSubstitution([FindPackageShare("small_robot"), "config", "FILE.yaml"])'
LATER = DESCRIBED.replace("NAMED", "").replace('"rate": 5.0}', '"rate": 5.0}, ' + IN_FILE)
RENAMED = DESCRIBED.replace("NAMED", 'name="robot_state_publisher", arguments=["--ros-args", "-r", "__node:=left"], ')


@pytest.mark.parametrize(("body", "asks"), [
    (LATER.replace("FILE", "rate"), False),
    (LATER.replace("FILE", "model"), True),
    (RENAMED, True),
    (RENAMED.replace("/robot_state_publisher robot", "/left robot"), False),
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
    facts = read(tmp_path, "", **{"launch/up.launch.py": f"{TOP}{body}\n    ])\n",
                                  "config/rate.yaml": "/**:\n  ros__parameters:\n    rate: 5.0\n",
                                  "config/model.yaml": "/**:\n  ros__parameters:\n    robot_description: <robot name='b'/>\n"})
    assert bool(said(facts, "asks the running robot")) == asks
    if not asks:
        first, second = ([one["file"] for one in node["settings"] if one.get("file", "").startswith("robot_")] for node in facts["launch_nodes"])
        assert programs(facts) == {"robot_state_publisher", "ros2_control_node"} and first == second == ["robot_1.urdf"]


GONE = """the launch file launch/sim.launch.py of the package gone_sim, which is neither in the code nor in the sandbox"""
BASE = """Node(package="small_robot", executable="base", parameters=[{"max_speed": LaunchConfiguration("speed", default="0.3")}])"""


@pytest.mark.parametrize(("place", "speed"), [
    ("""PythonLaunchDescriptionSource(os.path.join(get_package_share_directory("gone_sim"), "launch", "sim.launch.py"))""", 0.3),
    ("""PythonLaunchDescriptionSource([FindPackageShare("gone_sim"), "/launch/sim.launch.py"])""", 0.3),
    ("""os.path.join(FindPackageShare(package="gone_sim").find("gone_sim"), "launch/sim.launch.py"), launch_arguments={"speed": "0.7"}.items()""", 0.7),
])
def test_the_rest_is_read_when_a_launch_file_includes_one_that_nobody_has(asked, tmp_path, place, speed):  # noqa: F811
    """Of 91 random robots 18 start a simulator or a sensor of a package that is not in their repository."""
    facts = read(tmp_path, f"IncludeLaunchDescription({place}),\n{BASE}")
    assert [(one["program"], [each["value"] for each in one["settings"]]) for one in facts["launch_nodes"]] == [("base", [speed])]
    assert [GONE in text for text in said(facts, "was not read")] == [True]
    assert not said(facts, "could not be expanded") and not said(facts, "/tmp/")


def test_the_second_reading_does_not_start_with_the_variables_that_the_first_one_set(asked, tmp_path):  # noqa: F811
    side = """Node(package="small_robot", executable="{}", parameters=[{{"side": EnvironmentVariable("SIDE", default_value="right")}}])"""
    facts = read(tmp_path, f"""{side.format("before")}, SetEnvironmentVariable("SIDE", "left"),
        IncludeLaunchDescription(PythonLaunchDescriptionSource([FindPackageShare("gone_sim"), "/launch/sim.launch.py"])), {side.format("behind")}""")
    assert {one["program"]: one["settings"][0]["value"] for one in facts["launch_nodes"]} == {"before": "right", "behind": "left"}


def test_a_link_that_a_launch_file_leaves_behind_does_not_end_the_comparison(asked, tmp_path):  # noqa: F811
    (tmp_path / "up.launch.py").write_text(
        TOP.replace("import os\n", "import os\nos.symlink('/opt', '/tmp/latest')\n", 1)
        + '        Node(package="small_robot", executable="base")\n    ])\n', "utf-8", newline="\n")
    order = {"do": "compare", "file": "code1/up.launch.py", "arguments": {}, "environment": {}}
    assert "rmtree" not in BOX.run(order, {"code1": tmp_path})["result.json"].decode()


def test_an_include_in_xml_and_one_behind_another_include_are_passed_as_well(asked, tmp_path):  # noqa: F811
    robot = f"""IncludeLaunchDescription(os.path.join(get_package_share_directory("small_robot"), "launch", "sim.launch.xml")), {BASE}"""
    more = {"launch/sim.launch.xml": """<launch>
  <include file="$(find-pkg-share gone_sim)/launch/sim.launch.py"><arg name="world" value="empty"/></include>
  <include file="$(find-pkg-share gone_lidar)/lidar.launch.py" if="false"/>
  <node pkg="gone_sim" exec="create" args="-world $(var world)"/>
</launch>"""}
    with pytest.raises(setups.Several) as several:  # the included file alone starts less
        read(tmp_path / "list", robot, **more)
    both = next(one["setup_id"] for one in several.value.listed if "up.launch.py" in one["title"])
    facts = read(tmp_path / "picked", robot, both, **more)
    assert {one["program"]: one.get("arguments", []) for one in facts["launch_nodes"]} == {"create": ["-world", "empty"], "base": []}
    assert [GONE in text for text in said(facts, "was not read")] == [True]


@pytest.mark.parametrize("use", [
    """Node(package="robot_state_publisher", executable="robot_state_publisher", parameters=[{"robot_description":
        Command(["xacro ", FindPackageShare("gone_sim"), "/urdf/robot.urdf.xacro"])}])""",
    """Node(package="small_robot", executable=open(get_package_share_directory("gone_sim") + "/name.txt").read())""",
])
def test_a_launch_file_that_cannot_do_without_a_file_of_a_missing_package_is_not_read(asked, tmp_path, use):  # noqa: F811
    facts = read(tmp_path, f"{use},\n{BASE}")
    assert [text.partition(": ")[2] for text in said(facts, "could not be expanded")] == [
        "The package gone_sim is neither in the code nor in the sandbox."]


def test_what_is_taken_from_a_missing_package_is_said(asked, tmp_path):  # noqa: F811
    """Settings that nobody can read, and a look at a file that the robot may have."""
    facts = read(tmp_path, """Node(package="small_robot", executable="base", parameters=[get_package_share_directory("gone_sim") + "/base.yaml"]),
        *([Node(package="small_robot", executable="lidar")] if os.path.exists(get_package_share_directory("gone_sim") + "/lidar.yaml") else [])""")
    assert programs(facts) == {"base"}
    assert said(facts, "base.yaml") and said(facts, "lidar.yaml")


def test_a_launch_file_that_has_its_own_way_without_a_package_goes_that_way(asked, tmp_path):  # noqa: F811
    top = TOP.replace("def generate", """try:
    get_package_share_directory("gone_sim")
    PROGRAM = "simulated"
except Exception:
    PROGRAM = "real"


def generate""")
    facts = read(tmp_path, "", **{"launch/up.launch.py": top + """Node(package="small_robot", executable=PROGRAM)])\n"""})
    assert programs(facts) == {"real"}
