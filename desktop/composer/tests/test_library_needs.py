"""Each role, value and part that a module asks for is given by a brick, for every body of the module. Without one the
skill is out of reach on every robot, and the gap reads as if this robot lacked something."""

import json
import re

import pytest

from hive_composer import library, shapes

LIBRARY = library.load(drafts=True)
NOT_FROM_A_BRICK = {
    "arm.position_limit": "the robot model says it for each joint",
    "arm.velocity_limit": "the robot model says it for each joint",
    "base.footprint": "a person measures it",
    "gripper.gripper_opening": "no code says it: a robot model has an angle or the way of one finger",
    "{deck}": "no reader makes a deck, and a person must confirm which surface is one",
    "{old_spot}": "where the object stood before is known to the Executive only",
}


def needs(module):
    """Roles, the values that its settings work with, and the parts in curly brackets that are no argument of the call."""
    values = {term for one in module["settings"] for term in shapes.terms_of(one["value"])}
    words = set(re.findall(r"\{([a-z_]+)\}", json.dumps(module["card"])))
    parts = words - set(module["card"]["params"]["properties"]) - {"robot"}
    return {one["role"] for one in module["roles"]} | values | {f"{{{part}}}" for part in parts}


def given(body):
    found = set()
    for brick in LIBRARY.bricks.values():
        if body in brick["bodies"]:
            part = LIBRARY.roles[brick["role"]]["part"]
            found |= {brick["role"], f"{{{part}}}"}
            found |= {".".join(filter(None, (part, read.get("name"), read["fact"]))) for read in brick["reads"]}
    return found


@pytest.mark.parametrize("module", LIBRARY.modules.values(), ids=LIBRARY.modules)
def test_a_brick_gives_everything_that_a_module_needs(module):
    for body in module["bodies"]:
        assert needs(module) - given(body) - set(NOT_FROM_A_BRICK) == set(), body


@pytest.mark.parametrize("name", NOT_FROM_A_BRICK)
def test_an_exception_goes_when_a_brick_gives_it_or_no_module_needs_it(name):
    wanted = [body for module in LIBRARY.modules.values() if name in needs(module) for body in module["bodies"]]
    assert wanted and not any(name in given(body) for body in wanted)


@pytest.mark.parametrize("brick", [one for one in LIBRARY.bricks.values() if one["role"] == "base.velocity_command"],
                         ids=lambda one: one["id"])
def test_every_brick_that_drives_a_base_reads_its_time_out(brick):
    """A time-out that the code holds and no brick reads is reported as missing, and that blocks all motion."""
    assert "command_timeout" in {read["fact"] for read in brick["reads"]}
