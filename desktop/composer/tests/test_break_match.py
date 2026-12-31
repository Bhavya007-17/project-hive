"""Robots on which a match looks right and is not. Written by the reviewer, not by the owner of the matcher."""

import copy

import pytest
from hive_composer.describe import manifest

from . import test_match as made_up


def program(facts, name, package=None, **limits):
    """One more program that takes the same speed command, with settings of its own in its code."""
    package = package or name
    line = {"kind": "code_line", "input": "code1", "file": f"{package}/src/{name}.cpp", "lines": [5, 5], "quote": name}
    topic, node = made_up.entry(facts, "cmd_vel.topic"), made_up.entry(facts, "tiny_base.tiny_base_node")
    facts["packages"].append(facts["packages"][0] | {"name": package, "programs": [
        {"name": name, "files": [line["file"]], "source": line}]})
    facts["launch_nodes"].append(copy.deepcopy(node) | {"id": f"{name}.node", "package": package, "program": name, "name": name,
                                                        "settings": []})
    facts["facts"].append(topic | {"id": f"{name}.topic", "package": package, "sources": [line]})
    for setting, value in limits.items():
        facts["facts"].append(made_up.entry(facts, "max_speed.parameter") | {
            "id": f"{name}_{setting}.parameter", "name": setting, "value": value, "node": name, "package": package,
            "sources": [line]})


def drop(facts, name):
    """The driver has no such setting. Another program keeps its own."""
    facts["facts"] = [one for one in facts["facts"] if (one.get("name"), one.get("package")) != (name, "tiny_base")]


def base(change, *bricks):
    found, facts = made_up.own_driver(change, *bricks)
    library = made_up.library(made_up.example("brick"), *bricks)
    return made_up.role(found, made_up.TWIST), manifest.describe(facts, found, library, "rover-01", "wheeled_base")


def test_the_time_out_of_another_listener_is_not_the_time_out_of_the_driver():
    """The lights go off after half a second without a command. The motors keep turning."""
    def change(facts):
        program(facts, "lights", max_speed=1.0, command_timeout_ms=500)
        drop(facts, "command_timeout")
    match, description = base(change)
    assert "command_timeout" not in match["reads"]
    assert not [one for one in description["facts"] if one["kind"] == "command_timeout" and one["status"] != "conflict"]


def test_the_limit_of_another_listener_is_not_the_limit_of_the_driver():
    def change(facts):
        program(facts, "lights", max_speed=5.0)
        drop(facts, "max_speed")
    match, _ = base(change)
    assert "speed_limit" not in match["reads"]


def test_the_lower_limit_behind_a_filter_is_not_lost():
    """The filter lets 2 m/s through, the driver behind it 0.25 m/s."""
    def change(facts):
        program(facts, "filter", max_speed=2.0)
        raw, out = made_up.entry(facts, "filter.topic"), made_up.entry(facts, "filter.topic")
        facts["launch_nodes"][-1]["renames"] = []
        facts["facts"].append(out | {"id": "out.topic", "value": "/tiny/cmd_vel", "direction": "publishes"})
        raw["value"] = "/raw_cmd_vel"
    second = made_up.example("brick") | {"id": "base.twist_filter"}
    second["recognizer"] = {"interface": second["recognizer"]["interface"], "never": [], "context": [
        {"in": "facts", "kind": "topic", "package": "$package", "direction": "publishes",
         "message_type": "geometry_msgs/msg/Twist"}]}
    match, description = base(change, second)
    assert match["level"] == "L3" and match["brick"] == "base.twist_filter"
    limits = [one["value"] for one in description["facts"] if one["kind"] == "speed_limit"]
    assert all(value == 0.25 for value in limits), limits


@pytest.mark.parametrize("name", ["dummy_base", "base_stub", "virtual_base", "base_emulator", "turtlesim_node"])
def test_a_stand_in_under_another_word_binds_nothing(name):
    def change(facts):
        made_up.entry(facts, "tiny_base.tiny_base_node")["program"] = name
        facts["packages"][0]["programs"][0]["name"] = name
    match, _ = base(change)
    assert match["level"] == "L1"


def test_a_parameter_file_of_the_same_name_in_another_package_says_nothing():
    """Two packages have a config/tiny_base.yaml. The launch file loads the one of its own package."""
    def change(facts):
        code = made_up.entry(facts, "max_speed_2.parameter")
        line = code["sources"][0] | {"file": "other_base/config/tiny_base.yaml"}
        facts["packages"].append(facts["packages"][0] | {"name": "other_base", "programs": []})
        facts["facts"].append(code | {"id": "max_speed_3.parameter", "value": 0.1, "sources": [line]})
    match, _ = base(change)
    assert "max_speed_3.parameter" not in match["reads"]["speed_limit"]
