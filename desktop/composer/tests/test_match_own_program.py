"""The match step: the program that a launch file starts has to be the one that has everything the brick asks for."""

import json
from pathlib import Path

from hive_composer import library
from hive_composer.match import find

FACTS = Path(__file__).parent / "shapes" / "facts.json"
COMMAND = "base.velocity_command"


def shared(facts, started):
    """Two programs are made of the file with the command. Only the driver has the file with the wheels, too."""
    package, node = facts["packages"][0], next(one for one in facts["launch_nodes"] if one["program"] == "tiny_base_node")
    command, program = "tiny_base/src/tiny_base_node.cpp", package["programs"][0]
    facts["facts"] = [one for one in facts["facts"] if one["kind"] != "topic" or one["value"].endswith("cmd_vel")]
    facts["unclear"] = [one for one in facts["unclear"] if one["id"] != "odom.topic"]  # both would publish it: a sign of its own
    known = next(one for one in facts["facts"] if one["kind"] == "parameter" and one["sources"][0]["kind"] == "code_line")
    facts["facts"].append(known | {"id": "wheels.parameter", "name": "wheel_radius", "value": 0.05, "sources": [
        known["sources"][0] | {"file": "tiny_base/src/wheels.cpp"}]})
    package["programs"] = [program | {"name": "driver", "files": [command, "tiny_base/src/wheels.cpp"]},
                           program | {"name": "logger", "files": [command]}]
    node["program"] = started
    return next(one for one in find.match(facts, library.load(drafts=True), "wheeled_base", {}, "jazzy")["matches"] if one["role"] == COMMAND)


def test_the_program_with_the_wheels_has_to_start():
    assert shared(json.loads(FACTS.read_text("utf-8")), "driver")["level"] == "L3"
    match = shared(json.loads(FACTS.read_text("utf-8")), "logger")
    assert match["level"] == "L1" and "No launch file starts tiny_base/driver" in match["why"]
