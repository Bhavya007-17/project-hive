"""The limits of the robot's own driver: which settings say them, and of which program."""

import json
from pathlib import Path

import pytest
from hive_composer import library
from hive_composer.describe import manifest
from hive_composer.match import find

FACTS = (Path(__file__).parent / "shapes" / "facts.json").read_text("utf-8")
LIBRARY = library.load(drafts=True)
DRIVER = "tiny_base/src/tiny_base_node.cpp"


def said(*settings, change=lambda facts: None):
    """What the description says of the base: value and unit of each fact. `settings` are (name, value, file) in the code."""
    facts = json.loads(FACTS)
    speed = next(one for one in facts["facts"] if one["id"] == "max_speed.parameter")
    for at, (name, value, file) in enumerate([("wheel_radius", 0.05, DRIVER), *settings]):
        facts["facts"].append(speed | {"id": f"own{at}.parameter", "name": name, "value": value, "sources": [
            speed["sources"][0] | {"file": file}]})
    program = facts["packages"][0]["programs"][0]
    facts["packages"][0]["programs"].append(program | {"name": "other", "files": ["tiny_base/src/other.cpp"]})
    change(facts)
    found = find.match(facts, LIBRARY, "wheeled_base", {}, "jazzy")
    described = manifest.describe(facts, found, LIBRARY, "rover-01", "wheeled_base")
    return {one["id"]: (one["value"], one.get("unit")) for one in described["facts"]}


@pytest.mark.parametrize("name", ["max_angular_speed", "max_angular_velocity", "max_angular_vel", "max_ang_vel", "max_turn_rate",
                                  "max_angular_speed_radps", "max_yaw_rate", "angular_speed_limit", "angular_vel_max"])
def test_the_turn_rate_of_an_own_driver_is_read(name):
    assert said((name, 1.2, DRIVER))["base.turn_rate_limit"] == (1.2, "rad/s")


@pytest.mark.parametrize("name", ["max_angular_speed_deg", "max_angular_velocity_dps", "max_turn_rate_deg_s", "max_angular_acceleration",
                                  "max_wheel_angular_velocity", "max_rotation_speed", "arm.max_angular_speed", "max_turn_angle",
                                  "max_angular_speed_button", "min_angular_speed"])
def test_another_quantity_is_no_turn_rate(name):
    assert "base.turn_rate_limit" not in said((name, 1.2, DRIVER))


def test_the_limit_of_another_program_says_nothing_about_the_driver():
    """A joystick node and a planner have such limits too, and stand in the same package."""
    other = "tiny_base/src/other.cpp"
    assert "base.turn_rate_limit" not in said(("max_angular_speed", 3.0, other))
    assert said(("max_angular_speed", 3.0, other), ("max_angular_speed", 1.2, DRIVER))["base.turn_rate_limit"] == (1.2, "rad/s")


def test_a_parameter_file_of_another_package_counts():
    """Robots often keep the settings of their driver in a package for the start, and the default in the code then never counts."""
    def start_package(facts):
        timeout = next(one for one in facts["facts"] if one["id"] == "command_timeout.parameter")
        file = next(one for one in facts["facts"] if one["id"] == "max_speed_2.parameter")
        file["package"] = "tiny_bringup"
        facts["facts"] += [file | {"id": "file1.parameter", "name": "command_timeout", "value": 2.0},
                           file | {"id": "file2.parameter", "name": "max_angular_speed", "value": 0.7}]
        assert timeout["value"] == 0.5
    facts = said(("max_angular_speed", 1.2, DRIVER), change=start_package)
    assert facts["base.speed_limit"][0] == 0.25 and facts["base.turn_rate_limit"][0] == 0.7
    assert facts["base.command_timeout"][0] == 2.0, "the robot stops after two seconds, and not after half a one"


def test_what_a_file_says_to_every_node_counts_too():
    """The section /** sets the value of the driver as well, so the default in the code is not what it runs with."""
    def every_node(facts):
        next(one for one in facts["facts"] if one["id"] == "max_speed_2.parameter").update(node="/**", package="tiny_bringup")
    assert said(change=every_node)["base.speed_limit"][0] == 0.25


def test_a_program_of_the_same_name_in_another_package_says_nothing():
    """Two packages may both call their program `driver_node`. The default in the code of one is no limit of the other."""
    def twin(facts):
        own = next(one for one in facts["packages"] if one["name"] == "tiny_base")
        program = next(one for one in own["programs"] if DRIVER in one["files"])
        facts["packages"].append(own | {"name": "other_base", "programs": [program | {"files": ["other_base/src/node.cpp"]}]})
        speed = next(one for one in facts["facts"] if one["id"] == "max_speed.parameter")
        facts["facts"] += [speed | {"id": f"twin{at}.parameter", "name": name, "value": value, "package": "other_base",
                                    "sources": [speed["sources"][0] | {"file": "other_base/src/node.cpp"}]}
                           for at, (name, value) in enumerate([("max_speed", 0.1), ("max_angular_speed", 0.2), ("command_timeout", 0.3)])]
    assert said(change=twin) == said()


def test_a_parameter_file_that_nobody_gives_to_the_driver_says_nothing():
    def beside(facts):
        file = next(one for one in facts["facts"] if one["id"] == "max_speed_2.parameter")
        facts["facts"] += [file | {"id": f"beside{at}.parameter", "name": name, "value": value, "package": "tiny_bringup",
                                   "sources": [file["sources"][0] | {"file": "tiny_bringup/config/unused.yaml"}]}
                           for at, (name, value) in enumerate([("max_speed", 0.1), ("max_angular_speed", 0.2), ("command_timeout", 0.3)])]
    assert said(change=beside) == said()


def test_a_robot_on_tracks_may_not_move_until_a_person_settles_its_body():
    """Its driver has a port and a library for vehicles on the ground, takes the speed and gives an odometry whose name is open,
    and no file shows a wheel."""
    facts = json.loads(FACTS)
    depends = next(one for one in facts["packages"] if one["name"] == "tiny_base")["depends"]
    depends.append(depends[0] | {"name": "ugv_sdk"})
    speed = next(one for one in facts["facts"] if one["id"] == "max_speed.parameter")
    facts["facts"].append(speed | {"id": "port.parameter", "name": "port_name", "value": "can0"})
    assert "wheel" not in FACTS and [one["id"] for one in facts["unclear"] if "message_type" in one] == ["odom.topic"]
    found = find.match(facts, LIBRARY, "wheeled_base", {}, "jazzy")
    of = {one["role"]: one for one in found["matches"]}
    assert of["base.velocity_command"]["level"] == "L3" and of["base.odometry"]["level"] == "L0"
    described = manifest.describe(facts, found, LIBRARY, "rover-01", "wheeled_base")
    assert "all_motion" in [one["blocks"] for one in described["gaps"] if one["id"] == "body.not_seen"]
