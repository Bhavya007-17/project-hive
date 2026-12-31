"""Robots that look like a known pattern and are none. Written by the reviewer, not by the owner of the bricks."""

import os
from pathlib import Path

import pytest
from hive_composer import library
from hive_composer.library import recognize
from hive_composer.read import pipeline

PROGRAM = os.environ.get("BETTERLEAKS")
pytestmark = pytest.mark.skipif(not PROGRAM, reason="BETTERLEAKS is not set: the look-alikes were NOT tried")
BRICKS = list(library.load(drafts=True).bricks.values())
IMPORTS = """import rclpy
from geometry_msgs.msg import Twist
from nav_msgs.msg import Odometry
from rclpy.node import Node
from sensor_msgs.msg import LaserScan
"""


def package(name):
    return (f'<?xml version="1.0"?>\n<package format="3">\n<name>{name}</name>\n<version>1.0.0</version>\n'
            '<description>x</description>\n<maintainer email="nobody@example.org">x</maintainer>\n<license>MIT</license>\n'
            "<depend>rclpy</depend>\n</package>\n")


def program(name, takes=(), sends=(), settings=()):
    """The source of a node with these topics and parameters."""
    lines = [IMPORTS, f"class Own(Node):\n    def __init__(self):\n        super().__init__('{name}')"]
    lines += [f"        self.create_subscription({kind}, '{topic}', print, 10)" for kind, topic in takes]
    lines += [f"        self.create_publisher({kind}, '{topic}', 10)" for kind, topic in sends]
    lines += [f"        self.declare_parameter('{key}', {value!r})" for key, value in settings]
    return "\n".join([*lines, "\n\ndef main():\n    rclpy.init()\n    rclpy.spin(Own())\n"])


def robot(name, **programs):
    """One Python package with these programs."""
    entries = ", ".join(f"'{one} = {name}.{one}:main'" for one in programs)
    return {f"{name}/package.xml": package(name), f"{name}/{name}/__init__.py": "",
            f"{name}/setup.py": f"from setuptools import setup\nsetup(name='{name}', packages=['{name}'], "
                                f"entry_points={{'console_scripts': [{entries}]}})\n",
            } | {f"{name}/{name}/{one}.py": text for one, text in programs.items()}


def controllers(**settings):
    lines = "".join(f"    {key.replace('__', '.')}: {str(value).lower()}\n" for key, value in settings.items())
    return {"own/package.xml": package("own"), "own/config/controllers.yaml":
            "controller_manager:\n  ros__parameters:\n    base:\n      type: diff_drive_controller/DiffDriveController\n"
            "base:\n  ros__parameters:\n    left_wheel_names: [left_wheel]\n    right_wheel_names: [right_wheel]\n" + lines}


def facts_of(files, place):
    def fetch(repo, commit, folder):
        for name, text in files.items():
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_text(text, "utf-8")
    message = {"schema": "hive.intake/v1", "robot_id": "rover-01", "not_provided": ["deploy_config"], "by": "Tester",
               "security": "none", "other_command_sources": [],
               "inputs": [{"kind": "code", "path": ".", "repo": "https://example.org/x", "commit": "7" * 40}]}
    return pipeline.read(message, place / "run", Path(PROGRAM), "Look-alike", None, fetch).facts


def roles(files, place):
    found = {brick["id"]: brick["role"] for brick in BRICKS}
    return {found[hit.brick] for hit in recognize.run(BRICKS, facts_of(files, place))}


def test_a_real_own_driver_is_found(tmp_path):  # without this the tests below would pass with an empty library
    driver = program("driver", [("Twist", "/cmd_vel")], [("Odometry", "/odom")], [("wheel_radius", 0.05), ("port_name", "can0")])
    assert {"base.velocity_command", "base.odometry"} <= roles(robot("own", driver=driver), tmp_path)


@pytest.mark.parametrize("settings", [
    [("timeout", 2.0), ("max_speed", 9.0)], [("base_frame", "base_link")], [("odom_topic", "/odom")], [("max_vel", 1.0)],
    [("port", 8080), ("max_speed", 1.0)], [("websocket_port", 9090)],
])
def test_a_program_that_only_listens_to_commands_is_no_base(settings, tmp_path):
    watcher = program("watcher", [("Twist", "/cmd_vel")], [], settings)
    assert roles(robot("own", watcher=watcher), tmp_path) == set()


def test_a_mixer_of_commands_is_no_base(tmp_path):
    mixer = program("mixer", [("Twist", "/teleop/cmd_vel"), ("Twist", "/nav/cmd_vel")], [("Twist", "/cmd_vel")],
                    [("wheel_radius", 0.05), ("timeout", 0.5)])
    assert "base.velocity_command" not in roles(robot("own", mixer=mixer), tmp_path)


@pytest.mark.parametrize("off", [{"linear__x__has_velocity_limits": False}, {"angular__z__has_velocity_limits": False}])
def test_a_limit_that_is_switched_off_is_no_limit(off, tmp_path):
    settings = {"cmd_vel_timeout": 0.5, "linear__x__max_velocity": 0.5, "angular__z__max_velocity": 1.0} | off
    facts = facts_of(controllers(**settings), tmp_path)
    kind = "speed_limit" if "linear__x__has_velocity_limits" in off else "turn_rate_limit"
    assert not [hit for hit in recognize.run(BRICKS, facts) if kind in hit.reads]
