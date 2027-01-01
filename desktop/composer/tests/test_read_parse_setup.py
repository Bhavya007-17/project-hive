"""Made-up files, written as the sandbox's job.py writes them, added to the facts of a tiny robot."""

import json
from pathlib import Path

import pytest

import hive_models.clean_copy
from hive_composer.describe import startup
from hive_composer.read import pipeline
from hive_composer.read.parse_setup import Job

from .test_read_launch_commands import WORDS

PLAIN = {
    "p/package.xml": "<package><name>p</name><version>1</version></package>",
    "p/urdf/r.urdf.xacro": '<robot name="r" xmlns:xacro="http://www.ros.org/wiki/xacro"><link name="${prefix}base"/></robot>',
    "p/launch/a.launch.py": 'ns = LaunchConfiguration("ns")\nNode(package="p", executable="drive", namespace=ns)\n',
}
URDF = """<robot name="r">
 <link name="left_base"/><link name="wheel"/>
 <joint name="left_wheel" type="continuous"><parent link="left_base"/><child link="wheel"/>
  <limit velocity="2.0" effort="1.0"/></joint>
</robot>
"""
RESULT = {"file": "p/launch/a.launch.py", "arguments": {"ns": "left"}, "declared": [], "processes": [], "not_followed": [],
          "nodes": [{"what": "node", "package": "p", "program": "drive", "name": None, "namespace": "/left",
                     "arguments": ["--fast"], "settings": [{"name": "max_speed", "value": 0.5}],
                     "renames": [{"from": "cmd_vel", "to": "cmd_vel_safe"}]}]}


@pytest.fixture(autouse=True)
def no_scanner(monkeypatch):
    monkeypatch.setattr(hive_models.clean_copy, "scan", lambda program, folder: [])


def run(tmp_path, jobs):
    def fetch(repo, commit, folder):
        for name, content in PLAIN.items():
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_text(content, encoding="utf-8")

    message = {"schema": "hive.intake/v1", "robot_id": "rover-01", "not_provided": ["deploy_config"], "by": "Tester",
               "inputs": [{"kind": "code", "repo": "https://example.org/made-up/r", "commit": "1" * 40, "path": "."}]}
    return pipeline.read(message, tmp_path, Path("betterleaks"), "Tiny", fetcher=fetch,
                         jobs=lambda taken, cleaned: jobs).facts


def job(program, files, why=""):
    return Job(("code1",), program, "1", "p/launch/a.launch.py", {"ns": "left"}, files, why)


def both():
    result = json.dumps(RESULT, indent=1) + "\n"
    return [job("xacro", {"robot_1.urdf": URDF.encode()}), job("launch", {"result.json": result.encode()})]


MODEL = """<robot name="r">
 <link name="base"/><link name="wheel"/>
 <joint name="left_wheel" type="continuous"><parent link="base"/><child link="wheel"/></joint>
 <ros2_control name="r" type="system">
  <hardware><plugin>gz_ros2_control/GazeboSimSystem</plugin></hardware>
  <joint name="left_wheel"><command_interface name="velocity"/></joint>
 </ros2_control>
 <gazebo><plugin filename="gz_ros2_control-system" name="gz_ros2_control::GazeboSimROS2ControlPlugin">
  <ros><namespace>/left</namespace><remapping>~/odom:=odom</remapping></ros>
  <parameters>/code/repo1/p/config/controllers.yaml</parameters></plugin></gazebo>
</robot>
"""


def launched(*programs):
    """A launch file that starts these programs and hands the model to one of them."""
    nodes = [RESULT["nodes"][0] | {"package": package, "program": program, "settings": []} for package, program in programs]
    return [job("launch", {"result.json": (json.dumps(RESULT | {"nodes": nodes}, indent=1) + "\n").encode(),
                           "robot_1.urdf": MODEL.encode()})]


def values(facts, kind):
    return [one["value"] for one in facts["facts"] if one["kind"] == kind]


def test_the_expanded_files_take_the_place_of_the_plain_ones(tmp_path):
    found = run(tmp_path, both())
    assert values(found, "link") == ["left_base", "wheel"] and values(found, "joint") == ["left_wheel"]
    assert values(found, "velocity_limit") == [2.0]
    node, = found["launch_nodes"]
    assert (node["namespace"], node["arguments"], node["renames"][0]["to"]) == ("/left", ["--fast"], "cmd_vel_safe")
    assert node["settings"][0]["value"] == 0.5 and node["source"]["input"] == "expanded2"
    assert not found["unclear"]
    assert [one["recipe"]["program"] for one in found["inputs"][1:]] == ["xacro", "launch"]


def test_a_failed_job_is_a_gap_and_the_plain_findings_stay(tmp_path):
    found = run(tmp_path, [job("launch", {}, "The sandbox did not start.")])
    assert [one["namespace"] for one in found["launch_nodes"]] == ["{ns}"]
    assert any("did not start" in one["text"] for one in found["gaps"])


@pytest.mark.parametrize("result", ["no json", '{"nodes": 1}', json.dumps(RESULT)])  # the last one: not job.py's layout
def test_a_result_that_cannot_be_read_is_a_gap(tmp_path, result):
    found = run(tmp_path, [job("launch", {"result.json": result.encode()})])
    assert any("cannot be read" in one["text"] for one in found["gaps"])
    assert [one["namespace"] for one in found["launch_nodes"]] == ["{ns}"]


# The chosen setup. In the sandbox the code stands in the folder repo1, and the facts call it code1.


OTHER = 'Node(package="p", executable="other", name="{}")\n'
FAILED = "The sandbox did not start."


def started(facts):
    return sorted(one.get("name", "") for one in facts["launch_nodes"] if one["what"] == "node")


def failed(file, program="launch"):
    return Job(("code1",), program, "", file, {}, {}, FAILED)


def with_files(monkeypatch, **files):
    monkeypatch.setattr(f"{__name__}.PLAIN", PLAIN | {f"p/launch/{name}.launch.py": text for name, text in files.items()})


@pytest.mark.parametrize("path", ["repo1/p/config/a.yaml", "/code/repo1/p/config/a.yaml"])
def test_a_file_that_the_sandbox_names_is_the_one_that_the_facts_name(tmp_path, monkeypatch, path):
    monkeypatch.setitem(PLAIN, "p/config/a.yaml", "drive:\n  ros__parameters:\n    max_speed: 0.5\n")
    node = RESULT["nodes"][0] | {"settings": [{"file": path}], "arguments": ["-p", path]}
    result = json.dumps(RESULT | {"nodes": [node]}, indent=1) + "\n"
    found = run(tmp_path, [job("launch", {"result.json": result.encode()})])
    node, = found["launch_nodes"]
    assert node["settings"][0]["file"] == "code1/p/config/a.yaml" and node["arguments"][1] == "code1/p/config/a.yaml"
    setting = next(one for one in found["facts"] if one["kind"] == "parameter" and one["value"] == 0.5)
    assert startup.loading(found, setting["sources"][0])


def test_a_pick_holds_when_it_cannot_be_expanded(tmp_path, monkeypatch):
    with_files(monkeypatch, real=OTHER.format("real"), sim=OTHER.format("sim"))
    found = run(tmp_path, [failed("repo1/p/launch/real.launch.py")])
    assert started(found) == ["real"] and startup.setups(found) == ["p/launch/real.launch.py"]
    assert any("p/launch/real.launch.py could not be expanded" in one["text"] for one in found["gaps"])


def test_a_word_about_the_setups_does_not_say_that_a_file_failed(tmp_path):
    found = run(tmp_path, [Job(("code1",), "", "", "start.sh", {}, {}, "57 combinations of its arguments were not compared.")])
    assert "start.sh: 57 combinations of its arguments were not compared." in [one["text"] for one in found["gaps"]]


def test_what_the_picked_file_includes_is_picked_too(tmp_path, monkeypatch):
    include = 'IncludeLaunchDescription(os.path.join(get_package_share_directory("p"), "launch", "{}.launch.py"))\n'
    with_files(monkeypatch, real=include.format("middle"), middle=include.format("base"), base=OTHER.format("base"),
               sim=OTHER.format("sim"))
    assert started(run(tmp_path, [failed("repo1/p/launch/real.launch.py")])) == ["base"]


def test_an_include_that_may_mean_two_files_takes_none_and_says_so(tmp_path, monkeypatch):
    with_files(monkeypatch, real='IncludeLaunchDescription("base.launch.py")\n', **{"one/base": OTHER.format("one"),
                                                                                    "two/base": OTHER.format("two")})
    found = run(tmp_path, [failed("repo1/p/launch/real.launch.py")])
    assert not started(found)
    assert any("base.launch.py" in one["text"] and "2 launch files" in one["text"] for one in found["gaps"])


def test_one_walked_and_one_failed_file_of_a_pick_both_count(tmp_path, monkeypatch):
    with_files(monkeypatch, real=OTHER.format("real"), sim=OTHER.format("sim"))
    found = run(tmp_path, [both()[1], failed("repo1/p/launch/real.launch.py")])
    assert [(one["source"]["input"], one.get("name")) for one in found["launch_nodes"]] == [("code1", "real"), ("expanded1", None)]


def test_a_sentence_about_the_setups_picks_nothing(tmp_path, monkeypatch):
    with_files(monkeypatch, real=OTHER.format("real"), sim=OTHER.format("sim"))
    found = run(tmp_path, [failed("p/launch/real.launch.py", program="")])
    assert started(found) == ["", "real", "sim"]


def test_what_the_sandbox_had_to_guess_is_a_gap(tmp_path):
    said = "The variable ARM of the robot's computer is not known. The files were read as if it is not set."
    result = json.dumps(RESULT | {"unsure": [said]}, indent=1) + "\n"
    found = run(tmp_path, [job("launch", {"result.json": result.encode()})])
    assert said in [one["text"] for one in found["gaps"]]


def test_the_simulator_that_a_launch_file_puts_the_model_in_loads_the_controllers(tmp_path, monkeypatch):
    monkeypatch.setitem(PLAIN, "p/config/controllers.yaml", "controller_manager:\n  ros__parameters:\n    update_rate: 50\n")
    found = run(tmp_path, launched(("ros_gz_sim", "create")))
    _, manager = found["launch_nodes"]
    assert (manager["package"], manager["name"], manager["namespace"]) == ("gz_ros2_control", "controller_manager", "/left")
    assert [one["file"] for one in manager["settings"]] == ["code1/p/config/controllers.yaml"]
    assert [(one["from"], one["to"]) for one in manager["renames"]] == [("~/odom", "odom")]
    assert "GazeboSimROS2ControlPlugin" in manager["source"]["quote"] and manager["source"]["input"] == "expanded1"


def test_the_part_for_the_simulator_starts_nothing_on_the_real_robot(tmp_path):
    """Many models hold it always. The real robot has the same model and no simulator that reads it."""
    found = run(tmp_path, launched(("controller_manager", "ros2_control_node")))
    assert [one["package"] for one in found["launch_nodes"]] == ["controller_manager"]


def test_what_moves_a_joint_is_named(tmp_path):
    found = run(tmp_path, launched(("ros_gz_sim", "create")))
    actuator, = [one for one in found["facts"] if one["kind"] == "actuator"]
    assert actuator["hardware"] == ["gz_ros2_control/GazeboSimSystem"]


def test_a_result_with_a_hidden_place_is_still_read(tmp_path):
    """The filter took "pass filter of the arm"," with the closing quote, and every node of the launch file was lost."""
    nodes = [RESULT["nodes"][0] | {"settings": [{"name": "says", "value": "The low pass filter of the arm"},
                                                {"name": "max_speed", "value": 0.5}]}]
    result = (json.dumps(RESULT | {"nodes": nodes, "unsure": ["The files look at /etc/pass word."]}, indent=1) + "\n").encode()
    facts = run(tmp_path, [job("launch", {"result.json": result})])
    assert [node["program"] for node in facts["launch_nodes"]] == ["drive"]
    assert 0.5 in [each.get("value") for each in facts["launch_nodes"][0]["settings"]]
    assert not [one for one in facts["gaps"] if "cannot be read" in one["text"]]


@pytest.mark.parametrize("program", ["xacro", "launch"])
def test_a_result_that_nobody_can_read_is_said_once(tmp_path, program):
    facts = run(tmp_path, [job(program, {"result.json": b'{"unsure": [\n', "robot_1.urdf": URDF.encode()})])
    assert len([one for one in facts["gaps"] if "a.launch.py cannot be read" in one["text"]]) == 1


def test_a_walked_command_that_loads_a_controller_counts_as_its_spawner(tmp_path):
    result = RESULT | {"processes": [{"command": WORDS.split()}]}
    facts = run(tmp_path, [job("launch", {"result.json": (json.dumps(result, indent=1) + "\n").encode()})])
    assert startup.spawned(facts, "diff_cont") is True
    assert not any("starts something that was not read" in gap["text"] for gap in facts["gaps"])
