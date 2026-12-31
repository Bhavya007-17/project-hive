"""How sure a match is: only the proof counts, and nothing that is written in the match can raise it."""

import json
from pathlib import Path

import pytest
from hive_composer import level, shapes

FACTS = json.loads((Path(__file__).parent / "shapes/facts.json").read_text("utf-8"))
SOURCE = next(one for one in FACTS["facts"] if one["id"] == "cmd_vel.topic")["sources"][0]
BRICK = "base.twist_from_own_driver"
RELEASE = {"package": "tiny_base", "version": "1.2.0", "ros_distro": "jazzy"}


def tried(how, fits=True, brick=BRICK):
    return {"how": how, "brick": brick, "fits": fits, "why": f"{how} says so."}


def reader(model, brick=BRICK, stand=True):
    return {"model": model, "brick": brick, "sources": [SOURCE], "quotes_stand": stand}


def match(*attempts, **more):
    return {"role": "base.velocity_command", "part": "base", "brick": BRICK, "interface": ["cmd_vel.topic"],
            "evidence": [SOURCE], "tried": list(attempts), "reads": {"speed_limit": ["max_speed.parameter"]}} | more


def asked(broke=False):
    return {"model": "one", "broke_it": broke, "why": "It may be a monitor."}


BOTH = {"readers": [reader("one"), reader("two")], "counter_example": asked()}


def passes_the_shape(done):
    message = {"robot": FACTS["robot"], "facts_hash": shapes.content_hash(FACTS), "library_hash": "sha256:" + "3" * 64,
               "drafts": True, "matches": [done], "unmatched": []}
    return shapes.check_against(message, FACTS)


@pytest.mark.parametrize("given, expected", [
    (match(tried("exact"), release=RELEASE), "L4"),
    (match(tried("exact", False), tried("structure")), "L3"),
    (match(tried("exact"), tried("structure", False)), "L1"),  # exact without the release that was compared
    (match(tried("structure", False), tried("meaning"), **BOTH), "L2"),
    (match(tried("structure", False)), "L1"),
    (match(tried("structure", True, "another.brick")), "L1"),
    (match(brick=None, interface=[], evidence=[], reads={}), "L0"),
])
def test_the_strongest_proof_that_holds_gives_the_level(given, expected):
    done = level.decide(given)
    assert done["level"] == expected and done["why"]
    assert passes_the_shape(done)
    assert ("gap" in done) is (expected in ("L2", "L1", "L0"))
    assert bool(done["reads"]) is (expected in ("L4", "L3", "L2"))


@pytest.mark.parametrize("more, why", [
    ({"readers": [reader("one")], "counter_example": asked()}, "Only one model"),
    ({"readers": [reader("one"), reader("one")], "counter_example": asked()}, "Only one model"),
    ({"readers": [reader("one"), reader("two", stand=False)], "counter_example": asked()}, "quotes a line"),
    ({"readers": [reader("one"), reader("two", "another.brick")], "counter_example": asked()}, "different bricks"),
    ({"readers": [reader("one"), reader("two")]}, "strongest reason"),
    ({"readers": [reader("one"), reader("two")], "counter_example": asked(True)}, "It may be a monitor."),
])
def test_two_models_prove_nothing_when_one_condition_is_missing(more, why):
    done = level.decide(match(tried("meaning"), **more))
    assert done["level"] == "L1" and why in done["why"] and done["gap"]


def test_a_level_that_somebody_wrote_is_not_looked_at():
    done = level.decide(match(tried("structure", False), level="L4", why="The model is very sure.", release=RELEASE))
    assert done["level"] == "L1" and "very sure" not in done["why"] and "release" not in done


def test_an_l2_match_binds_only_after_a_person_confirmed_it():
    done = level.decide(match(tried("meaning"), **BOTH))
    assert not shapes.binds(done) and done["gap"] == "match.base.velocity_command"
    sure = level.confirm(done, "Made-up Person", 1798070400)
    assert sure["level"] == "L2" and shapes.binds(sure) and "gap" not in sure and passes_the_shape(sure)


def test_a_person_cannot_confirm_what_no_two_models_agree_on():
    with pytest.raises(ValueError, match="confirms L2 only"):
        level.confirm(level.decide(match(tried("structure", False))), "Made-up Person", 1798070400)
