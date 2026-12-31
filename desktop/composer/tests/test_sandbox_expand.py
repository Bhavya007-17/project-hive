"""From a person's files to the facts of the picked setup, through the real sandbox and a small robot made by hand.

It needs gVisor; HIVE_TEST_GVISOR_PLATFORM as in test_sandbox_walls.py.
"""

import os
import shutil
from pathlib import Path

import pytest
from hive_composer.read import pipeline
from hive_composer.sandbox import box, setups
from hive_composer.sandbox.box import Box, JobFailed

pytestmark = pytest.mark.sandbox
ROBOT = Path(__file__).parent / "sandbox/robot"
BOX = Box(platform=os.environ.get("HIVE_TEST_GVISOR_PLATFORM", box.PLATFORM))
CODE = {"repo": "https://example.com/small_robot", "commit": "a" * 40}
BRINGUP = "small_robot/launch/bringup.launch.py"


def read(folder: Path, picked: str = "", **more):
    message = {"schema": "hive.intake/v1", "robot_id": "rover-01", "by": "Maya", "not_provided": ["param_file", "deploy_config", "user_doc"],
               "inputs": [{"kind": "code", "path": "small_robot"} | CODE,
                          {"kind": "urdf", "path": "small_robot/urdf/small.urdf.xacro"} | CODE | more]}
    shutil.rmtree(folder / "work", ignore_errors=True)
    return pipeline.read(message, folder / "work", Path(os.environ["BETTERLEAKS"]), "rover-01", None,
                         lambda repo, commit, target: shutil.copytree(ROBOT, target / "small_robot"),
                         jobs=lambda taken, cleaned: setups.jobs(message, taken, cleaned, picked, folder / "setups.json", BOX))


def joints(done) -> list[dict]:
    return [one for one in done.facts["facts"] if one["kind"] == "joint"]


@pytest.fixture(scope="module")
def asked(tmp_path_factory):
    """The folder of a first reading, and the setups that it found."""
    if not os.environ.get("BETTERLEAKS"):
        pytest.skip("BETTERLEAKS IS NOT SET, NOTHING WAS EXPANDED")
    folder = tmp_path_factory.mktemp("run")
    try:
        BOX.run({"do": "xacro", "file": "robot/urdf/small.urdf.xacro", "arguments": {}}, {"robot": ROBOT})
    except JobFailed as wrong:
        if wrong.why == "no_box":
            pytest.skip(f"NO SANDBOX, NOTHING WAS EXPANDED: {wrong}")
        raise
    with pytest.raises(setups.Several) as several:
        read(folder)
    return folder, {one["title"]: one["setup_id"] for one in several.value.listed}


def test_every_different_setup_is_listed_once(asked):
    assert list(asked[1]) == [
        f"small_robot/start.sh: {BRINGUP} arm:=true port:=/dev/ttyACM0", BRINGUP,
        "small_robot/launch/needs.launch.py (could not be expanded)", f"{BRINGUP} arm:=true"]  # `log` changes nothing


def test_the_picked_setup_gives_the_facts(asked):
    folder, listed = asked
    done = read(folder, next(iter(listed.values())))
    [expanded] = [one for one in done.facts["inputs"] if "recipe" in one]
    assert expanded["recipe"]["arguments"] == {"arm": "true", "port": "/dev/ttyACM0"} and expanded["recipe"]["version"]
    assert {(one["package"], one["program"]) for one in done.facts["launch_nodes"]} == {
        ("robot_state_publisher", "robot_state_publisher"), ("small_robot", "base"), ("small_robot", "arm")}
    [joint] = joints(done)
    assert joint["value"] == "arm_joint" and joint["sources"][0]["input"] == expanded["id"]
    assert read(folder, next(iter(listed.values()))).facts == done.facts


def test_a_setup_that_cannot_be_expanded_is_a_gap(asked):
    folder, listed = asked
    done = read(folder, listed["small_robot/launch/needs.launch.py (could not be expanded)"])
    assert any("The package gone is neither in the code nor in the sandbox" in one["text"] for one in done.facts["gaps"])


def test_the_arguments_of_the_real_robot_stand_against_the_launch_file(asked):
    folder, listed = asked
    done = read(folder, listed[BRINGUP], xacro_args=["arm:=true"])
    assert joints(done) == [] and any("another body" in one["text"] for one in done.facts["gaps"])
