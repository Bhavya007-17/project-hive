"""ROS takes a new name for a topic from the arguments of a node too, and gives it to a controller through its spawner. That is
how the examples of ros2_control do it (`--controller-ros-args`). A name that is missed here is a command into nothing."""

import json
from pathlib import Path

import pytest
from hive_composer import compose
from hive_composer.describe import startup
from hive_composer.read import pipeline
from hive_composer.read.parse_setup import Job
from hive_composer.service import work

import hive_models.clean_copy

from .test_break_whole import FILES, LAUNCH, PARAMETERS, PLACE, node

OLD, NEW = "/diff_cont/cmd_vel", "/drive/cmd_vel"
RULE = f"{OLD}:={NEW}"
STARTS = {  # what the manager and the spawner get besides their settings and the name of the controller
    "nothing": ({}, []),
    "remappings": ({"remappings": [(OLD, NEW)]}, []),
    "arguments": ({"arguments": ["--ros-args", "-r", RULE]}, []),
    "arguments, long word": ({"arguments": ["--ros-args", "--remap", RULE]}, []),
    "ros_arguments": ({"ros_arguments": ["-r", RULE]}, []),
    "spawner": ({}, ["--controller-ros-args", f"-r {RULE}"]),
    "spawner, relative": ({}, ["--controller-ros-args", f"--ros-args -r ~/cmd_vel:={NEW}"]),
    "spawner, twice": ({}, ["--controller-ros-args", f"-r ~/odom:=/odom -r {RULE}"]),
    "arguments before remappings": ({"remappings": [(OLD, "/late/cmd_vel")], "arguments": ["--ros-args", "-r", RULE]}, []),
    "for this controller": ({"arguments": ["--ros-args", "-r", f"diff_cont:~/cmd_vel:={NEW}"]}, []),
}
FOR_OTHERS = {  # "node:from:=to" holds only for the node of that name
    "manager": ({"arguments": ["--ros-args", "-r", f"lidar:{OLD}:={NEW}"]}, []),
    "spawner": ({}, ["--controller-ros-args", f"-r lidar:~/cmd_vel:={NEW}"]),
    "namespace": ({"arguments": ["--ros-args", "-r", "lidar:__ns:=/r1"]}, []),
    "a topic of another name": ({"arguments": ["--ros-args", "-r", f"cmd_vel:={NEW}"]}, []),  # it says /cmd_vel
}


def plain(manager: dict, spawner: list) -> str:
    more = "".join(f", {key}={value!r}" for key, value in manager.items())
    return FILES[LAUNCH].replace("parameters=[config]", f"parameters=[config]{more}").replace('["diff_cont"]', repr(["diff_cont", *spawner]))


def walked(manager: dict, spawner: list):
    """As image/job.py writes it: `arguments` and `ros_arguments` in one list, the renames with their full names."""
    renames = [{"from": old, "to": new} for old, new in manager.get("remappings", [])]
    ros = manager.get("ros_arguments", [])
    words = [*manager.get("arguments", []), *(["--ros-args", *ros, "--"] if ros else [])]
    result = {"file": f"code1/{LAUNCH}", "arguments": {}, "version": "3.4.5", "declared": [], "processes": [], "not_followed": [], "nodes": [
        node("ros2_control_node", settings=[{"file": f"code1/{PARAMETERS}"}], renames=renames, arguments=words),
        node("spawner", arguments=["diff_cont", *spawner])]}
    return [Job(("code1",), "launch", "3.4.5", LAUNCH, {}, {"result.json": (json.dumps(result, indent=1) + "\n").encode()})]


def names(tmp_path, monkeypatch, files: dict, walk=()) -> tuple[set[str], list]:
    """The names of the command topic in the package, and the gaps about it."""
    monkeypatch.setattr(hive_models.clean_copy, "scan", lambda program, folder: [])

    def fetch(repo, commit, folder):
        for name, text in files.items():
            (Path(folder) / name).parent.mkdir(parents=True, exist_ok=True)
            (Path(folder) / name).write_text(text, encoding="utf-8", newline="\n")

    intake = {"schema": "hive.intake/v1", "robot_id": "rover-01", "by": "Tester", "security": "none", "other_command_sources": [],
              "not_provided": ["deploy_config"],
              "inputs": [{"kind": "code", "path": "."} | PLACE, {"kind": "urdf", "path": "swallow_base/urdf/swallow.urdf"} | PLACE,
                         {"kind": "param_file", "path": PARAMETERS} | PLACE]}
    network = {"rover-01": {"host_name": "rover-01.hive.lan", "ip": "10.42.0.11", "ros_domain_id": 11, "ros_distro": "jazzy"}}
    settings = compose.Settings(Path("betterleaks"), network, drafts=True, fetcher=fetch, setups=lambda *_: list(walk))
    package = compose.compose(work.Order("c1", "rover-01", 1, intake), tmp_path / "work", settings)[0].package
    known = {one["value"] for one in package["facts"] if one["id"] == "base.velocity_command.topic"}
    known |= {one["target"].replace("/rover_01", "") for one in package["join"]["command_inputs"]}
    return known, [gap for gap in package["gaps"] if "velocity_command" in gap["about"] + gap["id"]]


@pytest.mark.parametrize("way", ["plain code", "after the sandbox"])
@pytest.mark.parametrize("start", STARTS)
def test_the_topic_has_the_name_that_the_start_gives_it(start, way, tmp_path, monkeypatch):
    start_with = STARTS[start]
    known, gaps = names(tmp_path, monkeypatch, FILES | {LAUNCH: plain(*start_with)}, walked(*start_with) if way != "plain code" else ())
    if start == "nothing":
        assert known == {OLD}
    else:
        assert known == {NEW} or (not known and gaps)


@pytest.mark.parametrize("way", ["plain code", "after the sandbox"])
@pytest.mark.parametrize("start", FOR_OTHERS)
def test_a_name_for_another_node_changes_nothing_here(start, way, tmp_path, monkeypatch):
    start_with = FOR_OTHERS[start]
    known, gaps = names(tmp_path, monkeypatch, FILES | {LAUNCH: plain(*start_with)}, walked(*start_with) if way != "plain code" else ())
    assert known == {OLD} or (not known and gaps)


@pytest.mark.parametrize("attribute", ["args=\"--ros-args -r {}\"", "ros_args=\"-r {}\"", "args=\"--ros-args -r /diff_cont/cmd_vel:=$(var to)\""])
@pytest.mark.parametrize("language", ["xml", "yaml"])
def test_the_same_in_the_other_two_languages(attribute, language, tmp_path, monkeypatch):
    word = attribute.format(RULE)
    if language == "xml":
        text = ('<launch>\n<arg name="to" default="/drive/cmd_vel"/>\n'
                f'<node pkg="controller_manager" exec="ros2_control_node" {word}>\n'
                '<param from="$(find-pkg-share swallow_base)/config/controllers.yaml"/>\n</node>\n'
                '<node pkg="controller_manager" exec="spawner" args="diff_cont"/>\n</launch>\n')
    else:
        text = ('launch:\n- arg: {name: to, default: /drive/cmd_vel}\n'
                f'- node: {{pkg: controller_manager, exec: ros2_control_node, {word.replace("=", ": ", 1)},\n'
                '         param: [{from: $(find-pkg-share swallow_base)/config/controllers.yaml}]}\n'
                '- node: {pkg: controller_manager, exec: spawner, args: diff_cont}\n')
    files = {name: one for name, one in FILES.items() if name != LAUNCH} | {LAUNCH.replace(".py", f".{language}"): text}
    known, gaps = names(tmp_path, monkeypatch, files)
    assert OLD not in known and (known == {NEW} or gaps), known


def test_arguments_that_nobody_can_read(tmp_path, monkeypatch):
    text = plain({}, []).replace("parameters=[config]", "parameters=[config], arguments=words_of(robot)")
    known, gaps = names(tmp_path, monkeypatch, FILES | {LAUNCH: text})
    assert not known and gaps, "a new name may stand in them"


DRIVER = """#include <rclcpp/rclcpp.hpp>
#include <geometry_msgs/msg/twist.hpp>
class Drive : public rclcpp::Node {
 public:
  Drive() : Node("drive") {
    in_ = create_subscription<geometry_msgs::msg::Twist>("%s", 10, [this](const geometry_msgs::msg::Twist& one) { go(one); });
  }
};
int main() { rclcpp::spin(std::make_shared<Drive>()); }
"""
CMAKE = "find_package(rclcpp REQUIRED)\nadd_executable(drive src/drive.cpp)\ninstall(TARGETS drive DESTINATION lib/own)\n"
PACKAGE = """<package format="3"><name>own</name><version>1.0.0</version><description>x</description>
<maintainer email="nobody@example.org">x</maintainer><license>MIT</license></package>
"""
START = """from launch import LaunchDescription
from launch_ros.actions import Node
def generate_launch_description():
    return LaunchDescription([Node(package="own", executable="drive", name="drive", namespace="r1", %s)])
"""


@pytest.mark.parametrize("in_the_code, rule, right", [
    ("/cmd_vel", "cmd_vel:=x", "/cmd_vel"),  # the rule says /r1/cmd_vel
    ("cmd_vel", "/cmd_vel:=x", "/r1/cmd_vel"),
    ("cmd_vel", "cmd_vel:=x", "/r1/x"),
    ("cmd_vel", "/r1/cmd_vel:=/x", "/x"),
    ("/cmd_vel", "/cmd_vel:=x", "/r1/x"),
    ("~/cmd_vel", "cmd_vel:=x", "/r1/drive/cmd_vel"),
    ("cmd_vel", "~/cmd_vel:=x", "/r1/cmd_vel"),
])
@pytest.mark.parametrize("way", ["arguments", "remappings"])
def test_both_sides_of_a_rule_are_full_names(in_the_code, rule, right, way, tmp_path, monkeypatch):
    """rcl puts the name in the rule and the name in the code into the namespace of the node, and then compares them."""
    monkeypatch.setattr(hive_models.clean_copy, "scan", lambda program, folder: [])
    more = f'arguments=["--ros-args", "-r", "{rule}"]' if way == "arguments" else f"remappings=[{tuple(rule.split(':='))}]"
    files = {"package.xml": PACKAGE, "CMakeLists.txt": CMAKE, "src/drive.cpp": DRIVER % in_the_code, "launch/up.launch.py": START % more}

    def fetch(repo, commit, folder):
        for name, text in files.items():
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_text(text, encoding="utf-8")

    message = {"schema": "hive.intake/v1", "robot_id": "rover-01", "not_provided": ["deploy_config"], "by": "Tester",
               "inputs": [{"kind": "code", "repo": "https://example.org/made-up/r", "commit": "1" * 40, "path": "."}]}
    facts = pipeline.read(message, tmp_path, "betterleaks", "Made Up", fetcher=fetch).facts
    topic, = (one for one in facts["facts"] if one["kind"] == "topic" and one["value"] == in_the_code)
    assert startup.sure_name(facts, topic) == right
