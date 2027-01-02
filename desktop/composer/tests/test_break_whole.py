"""A complete made-up base from its code to its skills. The result of the sandbox is written by hand, as image/job.py writes it.

It is an everyday robot: diff_drive_controller of ros2_control, a parameter file and one launch file. Whatever keeps its
skills away has to be something that its code really does not say."""

import json
from pathlib import Path

import pytest
from hive_composer import compose
from hive_composer.read.parse_setup import Job
from hive_composer.service import work

import hive_models.clean_copy

PLACE = {"repo": "https://example.org/made-up/swallow", "commit": "7" * 40}
LAUNCH = "swallow_base/launch/swallow.launch.py"
PARAMETERS = "swallow_base/config/controllers.yaml"
JOINT = """  <joint name="{0}_wheel_joint" type="continuous">
    <parent link="base_link"/>
    <child link="{0}_wheel"/>
    <axis xyz="0 1 0"/>
  </joint>
"""
FILES = {
    "swallow_base/package.xml": """<package format="3">
  <name>swallow_base</name>
  <version>1.0.0</version>
  <exec_depend>diff_drive_controller</exec_depend>
</package>
""",
    PARAMETERS: """controller_manager:
  ros__parameters:
    diff_cont:
      type: diff_drive_controller/DiffDriveController

diff_cont:
  ros__parameters:
    left_wheel_names: ["left_wheel_joint"]
    right_wheel_names: ["right_wheel_joint"]
    cmd_vel_timeout: 0.5
    linear.x.max_velocity: 0.4
    angular.z.max_velocity: 1.0
""",
    LAUNCH: """import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    config = os.path.join(get_package_share_directory("swallow_base"), "config", "controllers.yaml")
    return LaunchDescription([
        Node(package="controller_manager", executable="ros2_control_node", parameters=[config]),
        Node(package="controller_manager", executable="spawner", arguments=["diff_cont"]),
    ])
""",
    "swallow_base/urdf/swallow.urdf": '<robot name="swallow">\n  <link name="base_link"/>\n  <link name="left_wheel"/>\n'
                                      '  <link name="right_wheel"/>\n' + JOINT.format("left") + JOINT.format("right") + "</robot>\n",
}


def node(program, **more):
    return {"what": "node", "package": "controller_manager", "program": program, "name": None, "namespace": "/", "arguments": [],
            "settings": [], "renames": []} | more


def walked(*_):
    result = {"file": f"code1/{LAUNCH}", "arguments": {}, "version": "3.4.5", "declared": [], "nodes": [
        node("ros2_control_node", settings=[{"file": f"code1/{PARAMETERS}"}]), node("spawner", arguments=["diff_cont"])],
        "processes": [], "not_followed": []}
    return [Job(("code1",), "launch", "3.4.5", LAUNCH, {}, {"result.json": (json.dumps(result, indent=1) + "\n").encode()})]


@pytest.fixture(params=["plain code", "after the sandbox"])
def package(request, tmp_path, monkeypatch):
    monkeypatch.setattr(hive_models.clean_copy, "scan", lambda program, folder: [])

    def fetch(repo, commit, folder):
        for name, text in FILES.items():
            (Path(folder) / name).parent.mkdir(parents=True, exist_ok=True)
            (Path(folder) / name).write_text(text, encoding="utf-8", newline="\n")

    intake = {"schema": "hive.intake/v1", "robot_id": "rover-01", "by": "Tester", "security": "none", "other_command_sources": [],
              "command_entry": "/diff_cont/cmd_vel", "not_provided": ["deploy_config"],
              "inputs": [{"kind": "code", "path": "."} | PLACE, {"kind": "urdf", "path": "swallow_base/urdf/swallow.urdf"} | PLACE,
                         {"kind": "param_file", "path": PARAMETERS} | PLACE]}
    network = {"rover-01": {"host_name": "rover-01.hive.lan", "ip": "10.42.0.11", "ros_domain_id": 11, "ros_distro": "jazzy",
                            "skill_test_time_s": 120}}
    settings = compose.Settings(Path("betterleaks"), network, drafts=True, fetcher=fetch,
                                setups=walked if request.param == "after the sandbox" else lambda *given: [])
    return compose.compose(work.Order("c1", "rover-01", 1, intake), tmp_path / "work", settings)[0].package


def test_what_the_parameter_file_says_is_known(package):
    values = {one["id"]: one["value"] for one in package["facts"]}
    assert values.get("base.velocity_command.topic") == "/diff_cont/cmd_vel"
    assert (values.get("base.speed_limit"), values.get("base.command_timeout")) == (0.4, 0.5)


def test_the_input_of_a_released_controller_is_a_command_input(package):
    inputs = [(one["target"], one["message_type"]) for one in package["join"]["command_inputs"]]
    assert inputs == [("/diff_cont/cmd_vel", "geometry_msgs/msg/TwistStamped")] or inputs == [
        ("/rover_01/diff_cont/cmd_vel", "geometry_msgs/msg/TwistStamped")]


def test_only_what_the_code_does_not_say_keeps_the_small_steps_away(package):
    """This base has no stop of its own, and Hive's own stop counts only with odometry to see it in. It has no LiDAR either,
    so it never drives blindly. Everything else that drive_step and hold need stands in the code."""
    stopping = {gap["id"] for gap in package["gaps"] if gap["blocks"] == "all_motion" or "drive_step" in gap.get("skills", [])}
    assert stopping <= {"join.no_stop", "configure.may_command", "match.sensor.laser_scan", "missing.stream.lidar_2d"}
