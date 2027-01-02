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


def walked(*more):
    result = {"file": f"code1/{LAUNCH}", "arguments": {}, "version": "3.4.5", "declared": [], "nodes": [
        node("ros2_control_node", settings=[{"file": f"code1/{PARAMETERS}"}]), node("spawner", arguments=["diff_cont"]), *more],
        "processes": [], "not_followed": []}
    return [Job(("code1",), "launch", "3.4.5", LAUNCH, {}, {"result.json": (json.dumps(result, indent=1) + "\n").encode()})]


@pytest.fixture(params=["plain code", "after the sandbox"])
def package(request, tmp_path, monkeypatch):
    return composed(tmp_path, monkeypatch, FILES, walked() if request.param == "after the sandbox" else [])


def composed(tmp_path, monkeypatch, files, jobs):
    monkeypatch.setattr(hive_models.clean_copy, "scan", lambda program, folder: [])

    def fetch(repo, commit, folder):
        for name, text in files.items():
            (Path(folder) / name).parent.mkdir(parents=True, exist_ok=True)
            (Path(folder) / name).write_text(text, encoding="utf-8", newline="\n")

    intake = {"schema": "hive.intake/v1", "robot_id": "rover-01", "by": "Tester", "security": "none", "other_command_sources": [],
              "command_entry": "/diff_cont/cmd_vel", "not_provided": ["deploy_config"],
              "inputs": [{"kind": "code", "path": "."} | PLACE, {"kind": "urdf", "path": "swallow_base/urdf/swallow.urdf"} | PLACE,
                         {"kind": "param_file", "path": PARAMETERS} | PLACE]}
    network = {"rover-01": {"host_name": "rover-01.hive.lan", "ip": "10.42.0.11", "ros_domain_id": 11, "ros_distro": "jazzy",
                            "skill_test_time_s": 120}}
    settings = compose.Settings(Path("betterleaks"), network, drafts=True, fetcher=fetch,
                                setups=lambda *given: jobs)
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


BOARD = """import rclpy
from rclpy.node import Node
from std_msgs.msg import Bool
from std_srvs.srv import Trigger


class Board(Node):
    def __init__(self):
        super().__init__("board")
        self.stopped = False
        self.shows = self.create_publisher(Bool, "hardware/e_stop", 1)
        self.create_service(Trigger, "hardware/e_stop_trigger", self.on_stop)
        self.create_service(Trigger, "hardware/e_stop_reset", self.on_reset)

    def on_stop(self, request, response):
        self.stopped = True
        self.shows.publish(Bool(data=True))
        response.success = True
        return response

    def on_reset(self, request, response):
        self.stopped = False
        self.shows.publish(Bool(data=False))
        response.success = True
        return response


def main():
    rclpy.init()
    rclpy.spin(Board())
"""
WITH_BOARD = FILES | {
    "swallow_base/package.xml": FILES["swallow_base/package.xml"].replace(
        "</package>", "  <exec_depend>rclpy</exec_depend>\n  <exec_depend>std_msgs</exec_depend>\n"
                      "  <exec_depend>std_srvs</exec_depend>\n"
                      "  <export><build_type>ament_python</build_type></export>\n</package>"),
    "swallow_base/setup.py": "from setuptools import setup\n\nsetup(name='swallow_base', packages=['swallow_base'],\n"
                             "      entry_points={'console_scripts': ['board = swallow_base.board:main']})\n",
    "swallow_base/swallow_base/board.py": BOARD,
    LAUNCH: FILES[LAUNCH].replace("    ])", '        Node(package="swallow_base", executable="board"),\n    ])'),
}


@pytest.mark.parametrize("sandbox", [False, True])
def test_the_stop_that_the_code_offers_is_the_stop_of_the_robot(sandbox, tmp_path, monkeypatch):
    jobs = walked(node("board", package="swallow_base")) if sandbox else []
    package = composed(tmp_path, monkeypatch, WITH_BOARD, jobs)
    stop = package["join"]["stop"]
    assert (stop["trigger"], stop["reset"]) == ("/rover_01/hardware/e_stop_trigger", "/rover_01/hardware/e_stop_reset")
    (shows,) = [one for one in package["streams"] if one["id"] == stop["state_stream"]]
    assert (shows["kind"], shows["topic"]) == ("robot_state", "/rover_01/hardware/e_stop")
    assert package["join"]["may_command"] is True and not {"join.no_stop", "join.hives_own_stop"} & {one["id"] for one in package["gaps"]}
    assert [one["id"] for one in package["join"]["command_inputs"]] == ["base.velocity_command"]
