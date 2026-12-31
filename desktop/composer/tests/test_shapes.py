import copy
import json
from pathlib import Path

import pytest
from hive_models import code_readers

from hive_composer import shapes

HERE = Path(__file__).parent / "shapes"
SHAPES = ("facts", "role", "brick", "module", "matches")


def example(shape):
    return json.loads((HERE / f"{shape}.json").read_text("utf-8"))


def entry(facts, ident):
    return next(one for where in ("facts", "unclear", "launch_nodes") for one in facts[where] if one["id"] == ident)


@pytest.mark.parametrize("shape", SHAPES)
def test_the_example_fits(shape):
    assert shapes.check(shape, example(shape))


@pytest.mark.parametrize("shape", SHAPES)
def test_an_extra_field_is_refused(shape):
    with pytest.raises(shapes.BadShape, match="extra"):
        shapes.check(shape, example(shape) | {"extra": 1})


BAD_FACTS = {
    "no source, no fact": lambda f: entry(f, "cmd_vel.topic").update(sources=[]),
    "'direction' is a required property|needs direction": lambda f: entry(f, "cmd_vel.topic").pop("direction"),
    "is no direction": lambda f: entry(f, "cmd_vel.topic").update(direction="serves"),
    "not its kind": lambda f: entry(f, "cmd_vel.topic").update(kind="service"),
    "stands there twice": lambda f: entry(f, "odom.topic").update(id="cmd_vel.topic"),
    "unit of a position_limit is rad, not 'deg'": lambda f: entry(f, "mast_joint.position_limit").update(unit="deg"),
    "unit of a parameter is left out": lambda f: entry(f, "command_timeout.parameter").update(unit="s"),
    "in neither list": lambda f: entry(f, "mast_joint.position_limit").update(of="arm_joint.joint"),
    "which is no input": lambda f: entry(f, "cmd_vel.topic")["sources"][0].update(input="code7"),
    "never writes a source of the kind measured": lambda f: entry(f, "cmd_vel.topic").update(
        sources=[{"kind": "measured", "run_id": "c7", "captured_at": 1798110300, "measured_by": "rover-01"}]),
    "needs the hint": lambda f: entry(f, "cmd_vel.topic").update(status="unconfirmed"),
    "does not say why": lambda f: entry(f, "tiny_base.tiny_base_node").pop("program"),
    "None is not of type|is not of type": lambda f: entry(f, "max_speed.parameter").update(value=None),
    "gaps missing.deploy_config": lambda f: f["gaps"][0].update(kind="oops"),
}


@pytest.mark.parametrize("error", BAD_FACTS)
def test_bad_facts_are_refused(error):
    facts = example("facts")
    BAD_FACTS[error](facts)
    with pytest.raises(shapes.BadShape, match=error):
        shapes.check("facts", facts)


def test_the_joint_of_a_slide_has_its_limits_in_meters():
    facts = example("facts")
    entry(facts, "mast_joint.joint")["joint_type"] = "prismatic"
    with pytest.raises(shapes.BadShape, match="unit of a .* is (m|N|m/s), not"):
        shapes.check("facts", facts)
    for kind, unit in shapes.SLIDING.items():
        entry(facts, f"mast_joint.{kind}")["unit"] = unit
    shapes.check("facts", facts)


PUBLIC = [example("facts")["inputs"][0]["repository"]]


def test_the_unclear_list_passes_read_spots_and_its_quotes_stand(tmp_path):
    facts, path = example("facts"), tmp_path / "spots.json"
    path.write_text(json.dumps(shapes.spots(facts, "code1", PUBLIC)), "utf-8")
    spots = code_readers.read_spots(path)
    assert [one.id for one in spots.spots] == ["odom.topic", "odom_topic.parameter", "publish_body.parameter"]
    assert {"id": "cmd_vel.topic", "value": "/cmd_vel"} in spots.known
    code_readers.numbered(HERE / "tiny_robot", spots.spots[0].files)
    for one in facts["facts"] + facts["unclear"]:
        for source in one.get("sources") or [one.get("source")]:
            assert source["kind"] == "urdf_element" or not code_readers.quote_problem(source, HERE / "tiny_robot")


def test_a_setting_that_a_parameter_file_sets_is_not_asked():
    facts = example("facts")
    yaml = entry(facts, "max_speed_2.parameter")
    facts["facts"].append(yaml | {"id": "odom_topic_2.parameter", "name": "odom_topic", "value": "/odom"})
    assert "odom_topic.parameter" not in [one["id"] for one in shapes.spots(facts, "code1", PUBLIC)["spots"]]


def test_an_included_launch_file_needs_its_name_only():
    facts = example("facts")
    node = {"id": "nav.include", "what": "include", "settings": [], "renames": [],
            "source": entry(facts, "tiny_base.tiny_base_node")["source"]}
    facts["launch_nodes"].append(node | {"file": "launch/nav.launch.py"})
    shapes.check("facts", facts)
    facts["launch_nodes"][-1] = node
    with pytest.raises(shapes.BadShape, match="file is missing"):
        shapes.check("facts", facts)


def test_nothing_unclear_asks_nothing_and_private_code_asks_never():
    facts = example("facts")
    assert shapes.spots(facts | {"unclear": []}, "code1", PUBLIC) is None
    facts["inputs"][0]["repository"] = "https://example.org/somebody/private"
    with pytest.raises(shapes.BadShape, match="not on the list of public code"):
        shapes.spots(facts, "code1", PUBLIC)


def test_the_same_facts_give_the_same_text():
    facts = example("facts")
    mixed = {key: value[::-1] if isinstance(value, list) else value for key, value in reversed(facts.items())}
    assert shapes.write(mixed) == shapes.write(facts) == (HERE / "facts.json").read_text("utf-8")


def test_ids_are_lower_case_and_never_twice():
    assert shapes.fact_id("/cmd_vel", "topic") == "cmd_vel.topic"
    assert shapes.fact_id("/cmd_vel", "topic", {"cmd_vel.topic", "cmd_vel_2.topic"}) == "cmd_vel_3.topic"
    assert shapes.fact_id("${prefix}Shoulder", "joint") == "prefix_shoulder.joint"
    assert shapes.fact_id("/2d_scan", "topic") == "x_2d_scan.topic"
    assert shapes.fact_id("/", "topic") == "x.topic"


BAD_BRICKS = {
    "message type alone": lambda b: b["recognizer"].update(
        context=[{"in": "facts", "kind": "topic", "message_type": "nav_msgs/msg/Odometry", "direction": "publishes"}]),
    "never the value": lambda b: b["reads"][0]["from"].update(value="0.25"),
    "needs times": lambda b: b["reads"][1].pop("times"),
    "endpoint of the release": lambda b: b["recognizer"].update(interface={"in": "launch_nodes", "package": "lidar_driver"}),
    "only a released package": lambda b: b.update(endpoint={"kind": "topic", "name": "/scan", "source": b["seen_in"][0]}),
    "nothing binds [$]name": lambda b: b.update(release={"package": "x", "versions": ">=1"}, endpoint={
        "kind": "topic", "name": "/$name/scan", "source": b["seen_in"][0]}),
    "batteries": lambda b: b.update(what="Reads the battery."),
    "seen_in.*should be non-empty|too short": lambda b: b.update(seen_in=[]),
    "approved": lambda b: b.update(approved=True),
}


@pytest.mark.parametrize("error", BAD_BRICKS)
def test_bad_bricks_are_refused(error):
    brick = example("brick")
    BAD_BRICKS[error](brick)
    with pytest.raises(shapes.BadShape, match=error):
        shapes.check("brick", brick)


BAD_MODULES = {
    "speed is in m/s, but its value is in s": lambda m: m["settings"][0].update(value="base.command_timeout"),
    "one term mixes m/s and s": lambda m: m["settings"][0].update(value={"lowest_of": ["base.speed_limit", "base.command_timeout"]}),
    "no fact with a unit": lambda m: m["settings"][0].update(value="base.topic"),
    "no parameter of the card": lambda m: m["settings"][0]["fills"][0].update(param="turn"),
    "names no setting": lambda m: m["limits"][0].update(setting="turn"),
    "configure fills state": lambda m: m["card"].update(state="granted_pending_test"),
    "module drive_step card|drive_step card": lambda m: m["card"].pop("after"),
    "do not fit together": lambda m: m.update(hazard="none"),
    "tier 2 or 3": lambda m: m["safe_test"].update(tier=1),
}


@pytest.mark.parametrize("error", BAD_MODULES)
def test_bad_modules_are_refused(error):
    module = example("module")
    BAD_MODULES[error](module)
    with pytest.raises(shapes.BadShape, match=error):
        shapes.check("module", module)


@pytest.mark.parametrize("change, error", [
    ({"on_silence": "not_a_command"}, "only what the robot gives"),
    ({"rate_hz": [50, 10]}, "from low to high"),
    ({"part": "wheel"}, "is not one of"),
])
def test_bad_roles_are_refused(change, error):
    with pytest.raises(shapes.BadShape, match=error):
        shapes.check("role", example("role") | change)


def meaning(**changes):
    found = example("matches")
    match = found["matches"][0]
    reader = {"brick": match["brick"], "sources": match["evidence"][:1], "quotes_stand": True}
    match.update(level="L2", gap="base.velocity_command", readers=[reader | {"model": "a"}, reader | {"model": "b"}],
                 counter_example={"model": "a", "broke_it": False, "why": "Nothing else takes this topic."})
    match["tried"].append({"how": "meaning", "brick": match["brick"], "fits": True, "why": "Both models name it."})
    match.update(copy.deepcopy(changes))
    return found


def test_a_match_by_meaning_binds_only_after_a_person():
    found = shapes.check("matches", meaning())
    assert not shapes.binds(found["matches"][0])
    found["matches"][0]["confirmed"] = {"by": "Made-up Person", "at": 1798070400}
    assert shapes.binds(shapes.check("matches", found)["matches"][0])


SAME = {"brick": "base.twist_from_own_driver", "sources": example("matches")["matches"][0]["evidence"][:1],
        "quotes_stand": True}


@pytest.mark.parametrize("found, error", [
    (meaning(readers=[SAME | {"model": "a"}, SAME | {"model": "a"}]), "two different models"),
    (meaning(readers=[SAME | {"model": "a"}, SAME | {"model": "b", "quotes_stand": False}]), "two different models"),
    (meaning(readers=[SAME | {"model": "a"}, SAME | {"model": "b", "brick": None}]), "two different models"),
    (meaning(counter_example={"model": "a", "broke_it": True, "why": "Teleop takes it."}), "counter-example"),
    (meaning(level="L4"), "L4 needs a try by exact"),
    (meaning(level="L3", confirmed={"by": "x", "at": 1}), "a person confirms L2 only"),
    (meaning(level="L3", evidence=[]), "needs a brick, an interface and evidence"),
    (meaning(level="L1", gap=None), "None is not of type"),
])
def test_a_level_without_its_proof_is_refused(found, error):
    with pytest.raises(shapes.BadShape, match=error):
        shapes.check("matches", found)


def test_a_match_that_does_not_bind_names_its_gap():
    found = example("matches")
    del found["matches"][1]["gap"]
    with pytest.raises(shapes.BadShape, match="names its gap"):
        shapes.check("matches", found)


def test_a_change_after_the_approval_makes_a_draft_again():
    brick = example("brick")
    assert not shapes.is_approved(brick)
    brick["approved"] = {"by": "Made-up Person", "at": 1798070400, "hash": shapes.content_hash(brick)}
    assert shapes.is_approved(shapes.check("brick", brick))
    brick["recognizer"]["never"] = []
    assert not shapes.is_approved(brick)


def test_a_fact_for_the_package_has_none_of_our_own_fields():
    fact = shapes.package_fact(entry(example("facts"), "mast_joint.position_limit"), "arm.position_limit")
    assert set(fact) == {"id", "kind", "value", "unit", "status", "sources"} and fact["id"] == "arm.position_limit"


def test_the_example_matches_fit_the_example_facts():
    assert shapes.check_against(example("matches"), example("facts"))
    with pytest.raises(shapes.BadShape, match="made from other facts"):
        shapes.check_against(example("matches"), example("facts") | {"robot": "Another"})


def test_a_match_that_binds_takes_no_interface_that_hangs_on_something():
    facts, found = example("facts"), example("matches")
    entry(facts, "cmd_vel.topic")["hangs_on"] = ["publish_body.parameter"]
    found["facts_hash"] = shapes.content_hash(facts)
    with pytest.raises(shapes.BadShape, match="no settled fact"):
        shapes.check_against(found, facts)


def test_two_speeds_of_one_part_have_two_names():
    brick = example("brick")
    up = brick["reads"][0] | {"unit": "cm/s", "times": 0.01, "why": "This firmware counts in centimetres."}
    brick["reads"].append(up)
    with pytest.raises(shapes.BadShape, match="read in two units"):
        shapes.check("brick", brick)
    brick["reads"][-1] = up | {"name": "vertical"}
    shapes.check("brick", brick)
    assert shapes.read_key(brick["reads"][-1]) == "vertical.speed_limit"


def test_free_space_takes_the_larger_number():
    module = example("module")
    margins = [{"margin": number, "unit": "m", "stated_in": "x"} for number in (0.3, 0.4)]
    module["settings"].append({"name": "gap", "unit": "m", "value": {"highest_of": margins}})
    module["limits"].append({"quantity": "clearance", "setting": "gap"})
    shapes.check("module", module)
    module["limits"][-1] = {"quantity": "altitude", "setting": "gap", "as": "minimum"}
    shapes.check("module", module)
    module["limits"][-1] = {"quantity": "step_distance", "setting": "gap"}
    with pytest.raises(shapes.BadShape, match="the looser of two numbers"):
        shapes.check("module", module)
