"""Attacks on the shapes. Each case is a file that would lead to a wrong grant, a value without a source or a leak."""

import copy
import json
from pathlib import Path

import pytest
from hive_composer import shapes

HERE = Path(__file__).parent / "shapes"


def example(shape):
    return json.loads((HERE / f"{shape}.json").read_text("utf-8"))


def refused(shape, message):
    with pytest.raises(shapes.BadShape):
        shapes.check(shape, message)


def fact(facts, ident):
    return next(one for one in facts["facts"] if one["id"] == ident)


# Facts

@pytest.mark.parametrize("value", [float("nan"), float("inf"), "fast", True, [0.3]])
def test_a_limit_is_a_number(value):
    """min(nan, 0.3) is nan and every comparison with nan is false: no limit at all."""
    facts = example("facts")
    fact(facts, "mast_joint.velocity_limit")["value"] = value
    refused("facts", facts)


@pytest.mark.parametrize("value", [[1.5, -1.5], [1.5], 1.5])
def test_a_position_limit_goes_from_low_to_high(value):
    facts = example("facts")
    fact(facts, "mast_joint.position_limit")["value"] = value
    refused("facts", facts)


def test_a_type_is_written_in_one_way():
    facts = example("facts")
    fact(facts, "cmd_vel.topic")["message_type"] = "geometry_msgs::msg::Twist"
    refused("facts", facts)


def test_a_fact_that_hangs_on_something_unclear_is_not_confirmed_for_the_package():
    """package_fact drops hangs_on, so a subscriber behind an if would leave the Composer as a confirmed fact."""
    facts = example("facts")
    topic = fact(facts, "cmd_vel.topic")
    topic["hangs_on"] = ["publish_body.parameter"]
    try:
        shapes.check("facts", facts)
    except shapes.BadShape:
        return
    assert shapes.package_fact(topic, "base.topic")["status"] != "confirmed"


def test_hangs_on_names_something_unclear():
    facts = example("facts")
    facts["launch_nodes"][0]["hangs_on"] = ["cmd_vel.topic"]  # a sure fact decides nothing
    refused("facts", facts)


def test_the_order_of_a_list_does_not_change_the_hash():
    facts = example("facts")
    turned = facts | {"facts": facts["facts"][::-1]}
    assert shapes.write(facts) == shapes.write(turned)
    assert shapes.content_hash(facts) == shapes.content_hash(turned)


# Bricks: a look-alike must not fit

@pytest.mark.parametrize("context", [
    {"in": "facts", "kind": "topic", "message_type": "geometry_msgs/msg/Twist", "package": "$package"},
    {"in": "facts", "kind": "topic", "message_type": "geometry_msgs/msg/Twist", "value": {"like": ".*"}},
    {"in": "launch_nodes", "what": "node"},
    {"in": "launch_nodes", "package": "$package", "program": "$program"},
    {"in": "packages", "name": "$package"},
])
def test_a_context_that_fits_every_robot_is_no_context(context):
    brick = example("brick")
    brick["recognizer"]["interface"].pop("value")
    brick["recognizer"]["context"] = [context]
    refused("brick", brick)


@pytest.mark.parametrize("pattern", ["(", "*x", "(a+)+$"])
def test_a_pattern_that_fails_or_never_ends_is_refused(pattern):
    brick = example("brick")
    brick["recognizer"]["interface"]["value"] = {"like": pattern}
    refused("brick", brick)


def test_a_limit_is_read_from_the_part_that_the_brick_found():
    """Without a word that is bound to the interface it takes max_speed of any other program."""
    brick = example("brick")
    brick["reads"][0]["from"] = {"in": "facts", "kind": "parameter", "name": "max_speed"}
    refused("brick", brick)


@pytest.mark.parametrize("change", [{"times": 0.5}, {"unit": None, "times": 0.5}])
def test_a_factor_says_why(change):
    brick = example("brick")
    brick["reads"][0] |= change
    refused("brick", brick)


@pytest.mark.parametrize("clause", [
    {"in": "facts", "kind": "speed_limit", "package": "$package", "value": "0.5"},
    {"in": "launch_nodes", "package": "$package", "settings": {"name": "max_speed", "value": "0.5"}},
])
def test_no_value_of_a_robot_in_reads(clause):
    brick = example("brick")
    brick["reads"][0]["from"] = clause
    refused("brick", brick)


# Modules: nothing is granted that no fact of the robot bounds

def test_a_skill_that_moves_needs_a_role():
    refused("module", example("module") | {"roles": []})


def test_a_skill_that_moves_needs_a_limit():
    refused("module", example("module") | {"limits": []})


@pytest.mark.parametrize("value", [
    {"margin": 0.5, "unit": "m/s", "stated_in": "x"},
    {"lowest_of": [{"margin": 0.5, "unit": "m/s", "stated_in": "x"}, {"margin": 0.6, "unit": "m/s", "stated_in": "y"}]},
])
def test_a_limit_without_a_fact_of_the_robot_is_no_limit(value):
    """A robot whose code has no speed limit would get the number of the library, and no gap."""
    module = example("module")
    module["settings"][0]["value"] = value
    refused("module", module)


@pytest.mark.parametrize("number", [0, -0.1, float("nan"), float("inf")])
def test_a_margin_is_a_positive_number(number):
    module = example("module")
    module["settings"][0]["value"]["lowest_of"][1]["margin"] = number
    refused("module", module)


def test_the_stricter_of_two_distances_is_the_larger_one():
    module = example("module")
    module["settings"].append({"name": "gap", "unit": "m", "value": {"lowest_of": [
        "base.footprint", {"margin": 0.05, "unit": "m", "stated_in": "x"}]}})
    module["limits"].append({"quantity": "clearance", "setting": "gap"})
    refused("module", module)


def test_a_limit_has_the_unit_of_its_quantity():
    module = example("module")
    module["limits"] = [{"quantity": "turn_rate", "setting": "speed"}]
    refused("module", module)


def test_every_number_the_agent_may_choose_is_bounded_by_a_setting():
    module = example("module")
    module["card"]["params"]["properties"]["turn_radps"] = {
        "type": "number", "description": "Turn rate.", "minimum": -100, "maximum": 100}
    refused("module", module)


def test_a_speed_that_may_be_negative_is_bounded_on_both_sides():
    module = example("module")
    module["settings"][0]["fills"] = module["settings"][0]["fills"][:1]
    module["card"]["params"]["properties"]["speed_mps"]["minimum"] = -100
    refused("module", module)


@pytest.mark.parametrize("needs", [[], ["frame"]])
def test_a_color_camera_is_shown_by_its_encoding(needs):
    module = example("module")
    module["streams"] = [{"kind": "color_camera", "needs": needs, "proof": True}]
    refused("module", module)


# Matches

def test_quotes_that_stand_are_there():
    found = example("matches")
    reader = {"brick": "base.twist_from_own_driver", "sources": [], "quotes_stand": True}
    found["matches"][0] |= {
        "level": "L2", "readers": [reader | {"model": "a"}, reader | {"model": "b"}],
        "counter_example": {"model": "a", "broke_it": False, "why": "Nothing else takes it."}, "gap": "base.unsure",
        "tried": [{"how": "meaning", "brick": "base.twist_from_own_driver", "fits": True, "why": "Both say so."}]}
    refused("matches", found)


def test_what_does_not_bind_reads_nothing():
    found = example("matches")
    found["matches"][1]["reads"] = {"speed_limit": ["max_speed_2.parameter"]}
    refused("matches", found)


def test_an_arm_has_a_limit_for_each_joint():
    found = example("matches")
    found["matches"][0]["reads"] = {"velocity_limit": ["one.velocity_limit", "two.velocity_limit"]}
    shapes.check("matches", found)


@pytest.mark.parametrize("change", [
    {"interface": ["made_up.topic"]}, {"reads": {"speed_limit": ["made_up.parameter"]}},
])
def test_a_match_names_facts_that_are_there(change):
    """The file alone cannot say it, so there has to be a check of the matches against the facts they were made from."""
    found, facts = example("matches"), example("facts")
    found["matches"][0] |= change
    with pytest.raises(shapes.BadShape):
        shapes.check_against(found, copy.deepcopy(facts))


def fits_the_brick(level, **more):
    found = example("matches")
    how = shapes.HOW[level]
    found["matches"][0] |= {"level": level, "tried": [
        {"how": how, "brick": "base.twist_from_own_driver", "fits": True, "why": "It fits."}]} | more
    return found


def test_an_exact_match_names_the_release():
    """L4 means: this package in this version is in rosdistro, and the robot uses it as released."""
    refused("matches", fits_the_brick("L4"))


def test_a_brick_that_fits_and_does_not_fit_is_not_settled():
    found = example("matches")
    found["matches"][0]["tried"].append(
        {"how": "structure", "brick": "base.twist_from_own_driver", "fits": False, "why": "Something else publishes it."})
    refused("matches", found)


# Sources and names

@pytest.mark.parametrize("change", [
    {"lines": [12, 11]}, {"file": "../../notes.txt"}, {"file": "/etc/passwd"}, {"quote": "  \n "},
])
def test_a_source_can_be_looked_up(change):
    facts = example("facts")
    fact(facts, "cmd_vel.topic")["sources"][0] |= change
    refused("facts", facts)


@pytest.mark.parametrize("change", [{"value": 5}, {"value": "/cmd vel"}, {"value": ""}])
def test_a_topic_is_a_name(change):
    facts = example("facts")
    fact(facts, "cmd_vel.topic").update(change)
    refused("facts", facts)


def test_a_joint_limit_is_about_a_joint():
    facts = example("facts")
    fact(facts, "mast_joint.velocity_limit")["of"] = "cmd_vel.topic"
    refused("facts", facts)


def test_a_frame_of_a_driver_says_which_topic_it_is_on():
    """The arm with the renamed camera frame: without `of` nobody can say which picture has the wrong frame."""
    facts = example("facts")
    source = fact(facts, "cmd_vel.topic")["sources"][0]
    facts["facts"].append({"id": "camera.frame", "kind": "frame", "value": "camera", "status": "confirmed", "sources": [source]})
    refused("facts", facts)


def test_two_inputs_with_the_same_package_have_one_order():
    facts = example("facts")
    second = copy.deepcopy(facts["packages"][0])
    second["source"]["input"] = "urdf1"
    facts["packages"].append(second)
    assert shapes.write(facts) == shapes.write(facts | {"packages": facts["packages"][::-1]})


def test_an_address_and_a_commit_do_not_make_code_public():
    """A private repository has both. Only the list that a person keeps in the settings says what is public."""
    facts = example("facts")
    facts["inputs"][0]["repository"] = "https://example.org/some-company/private_robot"
    with pytest.raises((shapes.BadShape, TypeError)):
        shapes.spots(facts, "code1")
