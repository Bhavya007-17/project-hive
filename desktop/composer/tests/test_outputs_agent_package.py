"""The example packages of contracts/, put together again from their own parts."""

import json
from pathlib import Path

import pytest
from hive_composer.outputs import agent_package

EXAMPLES = Path(__file__).parents[3] / "contracts/package/examples"


def parts(robot):
    package = json.loads((EXAMPLES / f"package--{robot}.json").read_text("utf-8"))
    return {key: value for key, value in package.items()
            if key not in ("schema", "package_hash", "calibrated", "motion_card", "worked_examples", "body_prompt")}


@pytest.mark.parametrize("robot", ["rover-01", "mule-01", "drone-01"])
def test_the_parts_of_an_example_make_a_package_with_its_hash(robot):
    given = parts(robot)
    package = agent_package.build(**given)
    assert {key: package[key] for key in given} == given
    assert package["package_hash"] == agent_package.build(**given)["package_hash"]
    assert package["package_hash"] != agent_package.build(**given | {"version": given["version"] + 1})["package_hash"]


def test_a_skill_on_a_stream_that_is_not_there_is_refused():
    given = parts("rover-01")
    with pytest.raises(agent_package.BadPackage, match="stream"):
        agent_package.build(**given | {"streams": []})


def test_a_motion_skill_of_a_robot_that_hive_may_only_read_is_refused():
    given = parts("rover-01")
    with pytest.raises(agent_package.BadPackage, match="may only read"):
        agent_package.build(**given | {"join": given["join"] | {"may_command": False}})


def test_a_prompt_with_a_number_of_no_fact_is_refused_and_a_true_one_is_taken():
    given = parts("rover-01")
    with pytest.raises(agent_package.BadPackage, match="7 m/s"):
        agent_package.build(**given, prompt="You drive at most 7 m/s.")
    assert agent_package.build(**given, prompt="You drive at most 0.3 m/s.")["body_prompt"]
