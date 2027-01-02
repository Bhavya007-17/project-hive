"""A complete made-up arm from its code to its skills, built the way many small arms are: ros2_control with a joint
trajectory controller. An arm goes other ways through the Composer than a base: joints with limits, an action, no speed topic.

The results of the sandbox are written by hand, as image/job.py writes them. In the third way launch wrote the parameter
file anew, so the file has another name and stands in another input."""

import json
from pathlib import Path

import pytest
from hive_composer import compose
from hive_composer.read.parse_setup import Job
from hive_composer.service import work

import hive_models.clean_copy
from score import run

PLACE = {"repo": "https://example.org/made-up/heron", "commit": "7" * 40}
LAUNCH = "heron_arm/launch/heron.launch.py"
PARAMETERS = "heron_arm/config/controllers.yaml"
BODY = "heron_arm/urdf/heron.urdf"
JOINTS = {"shoulder": (-1.5, 1.4, 2.0), "elbow": (-2.0, 0.5, 1.0), "wrist": (-1.0, 1.0, 3.0)}  # lowest, highest, speed
JOINT = """  <joint name="{0}" type="revolute">
    <parent link="{1}"/>
    <child link="{0}_link"/>
    <axis xyz="0 1 0"/>
    <limit lower="{2}" upper="{3}" effort="4.0" velocity="{4}"/>
  </joint>
"""
PARENTS = {"shoulder": "base_link", "elbow": "shoulder_link", "wrist": "elbow_link"}
FILES = {
    "heron_arm/package.xml": """<package format="3">
  <name>heron_arm</name>
  <version>1.0.0</version>
  <exec_depend>joint_trajectory_controller</exec_depend>
  <exec_depend>joint_state_broadcaster</exec_depend>
</package>
""",
    PARAMETERS: """controller_manager:
  ros__parameters:
    arm_cont:
      type: joint_trajectory_controller/JointTrajectoryController
    states:
      type: joint_state_broadcaster/JointStateBroadcaster

arm_cont:
  ros__parameters:
    joints: ["shoulder", "elbow", "wrist"]
    command_interfaces: ["position"]
    state_interfaces: ["position", "velocity"]
""",
    LAUNCH: """import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    config = os.path.join(get_package_share_directory("heron_arm"), "config", "controllers.yaml")
    return LaunchDescription([
        Node(package="controller_manager", executable="ros2_control_node", parameters=[config]),
        Node(package="controller_manager", executable="spawner", arguments=["states"]),
        Node(package="controller_manager", executable="spawner", arguments=["arm_cont"]),
    ])
""",
    BODY: '<robot name="heron">\n  <link name="base_link"/>\n'
          + "".join(f'  <link name="{name}_link"/>\n' for name in JOINTS)
          + "".join(JOINT.format(name, PARENTS[name], *JOINTS[name]) for name in JOINTS) + "</robot>\n",
}


def node(program, **more):
    return {"what": "node", "package": "controller_manager", "program": program, "name": None, "namespace": "/", "arguments": [],
            "settings": [], "renames": []} | more


def walked(parameters, **files):
    result = {"file": f"code1/{LAUNCH}", "arguments": {}, "version": "3.4.5", "declared": [], "nodes": [
        node("ros2_control_node", settings=[{"file": parameters}]), node("spawner", arguments=["states"]),
        node("spawner", arguments=["arm_cont"])], "processes": [], "not_followed": []}
    written = {"result.json": json.dumps(result, indent=1) + "\n"} | files
    return lambda *_: [Job(("code1",), "launch", "3.4.5", LAUNCH, {}, {name: text.encode() for name, text in written.items()})]


WAYS = {
    "plain code": lambda *given: [],
    "after the sandbox": walked(f"code1/{PARAMETERS}"),
    "parameters written anew by launch": walked("params_1.yaml", **{"params_1.yaml": FILES[PARAMETERS]}),
}


@pytest.fixture(params=WAYS)
def built(request, tmp_path, monkeypatch):
    monkeypatch.setattr(hive_models.clean_copy, "scan", lambda program, folder: [])

    def fetch(repo, commit, folder):
        for name, text in FILES.items():
            (Path(folder) / name).parent.mkdir(parents=True, exist_ok=True)
            (Path(folder) / name).write_text(text, encoding="utf-8", newline="\n")

    intake = {"schema": "hive.intake/v1", "robot_id": "arm-01", "by": "Tester", "security": "none", "other_command_sources": [],
              "command_entry": "/arm_cont/follow_joint_trajectory", "not_provided": ["deploy_config"],
              "inputs": [{"kind": "code", "path": "."} | PLACE, {"kind": "urdf", "path": BODY} | PLACE,
                         {"kind": "param_file", "path": PARAMETERS} | PLACE]}
    network = {"arm-01": {"host_name": "arm-01.hive.lan", "ip": "10.42.0.12", "ros_domain_id": 12, "ros_distro": "jazzy",
                          "skill_test_time_s": 120}}

    def run(configure=None):
        settings = compose.Settings(Path("betterleaks"), network, drafts=True, fetcher=fetch, setups=WAYS[request.param],
                                    configure=configure)
        return compose.compose(work.Order("c1", "arm-01", 1, intake), tmp_path / "work", settings)[0].package

    return run


@pytest.fixture
def package(built):
    return built()


def test_it_is_an_arm_with_its_action_and_its_limits(package):
    values = {one["id"]: one["value"] for one in package["facts"]}
    assert package["body"] == "fixed_arm"
    assert "/arm_cont/follow_joint_trajectory" in values.values()
    ranges = {(one.get("min"), one.get("max")) for one in package["limits"] if one["quantity"] == "joint_position"}
    assert ranges == {(low, high) for low, high, _ in JOINTS.values()}
    speeds = {one["id"]: one["max"] for one in package["limits"] if one["quantity"] == "joint_speed"}
    assert speeds == {"arm.joint_speed": 1.0, "creep.joint_speed": pytest.approx(0.1)}  # of the slowest joint, and a tenth


def test_the_action_is_a_command_input(package):
    assert "/arm_cont/follow_joint_trajectory" in [
        one["target"].removeprefix("/arm_01") for one in package["join"]["command_inputs"]]


def test_hives_own_stop_lets_an_arm_without_one_wait_for_its_tests(package):
    """A cancelled goal ends the motion, and the joints of the same arm show it."""
    assert not [gap["id"] for gap in package["gaps"] if gap["blocks"] != "nothing" and "move_arm" in gap.get("skills", ["move_arm"])]
    assert package["join"]["may_command"] is True and "cancel the goal of" in package["join"]["stop"]["trigger"]
    (shows,) = [one for one in package["streams"] if one["id"] == package["join"]["stop"]["state_stream"]]
    assert shows["kind"] == "joint_states"
    assert {one["skill"] for one in package["skills"] if one["state"] == "granted_pending_test"} == {"move_arm", "arm_step"}
    assert not [gap["text"] for gap in package["gaps"] if "is written" in gap["text"]]  # no test of it had to be left out


def test_with_a_stop_and_the_right_to_command_it_gets_the_two_arm_skills_and_no_other(built):
    """The scorer's way of asking what the code alone supports. It has no camera and no gripper."""
    built(run.asking(answered := []))
    assert run.granted(answered[0]) == "move_arm, arm_step"
