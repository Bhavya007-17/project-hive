import copy
import json

import pytest
from hive_common import pages

from hive_exec import cards, prompt
from hive_exec.margins import Margins
from hive_exec.testing import build
from hive_exec.types import PlanFrame, ValidateFacts

ROBOTS = ("rover-01", "mule-01", "drone-01")
ZONES = frozenset(("search_area", "home_base", "home_base.slot_mule", "home_base.slot_rover", "landing_pad"))

# Shared by the tests of the plan modules: the script of the mission and a fleet that can do it.


def script() -> list[dict]:
    lines = (pages.FOLDER / "mission" / "mission.jsonl").read_text("utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def cases() -> dict[str, dict]:
    return {case["id"]: case for case in json.loads((pages.FOLDER / "mission" / "cases.json").read_text("utf-8"))}


def _plans(node) -> list[dict]:
    if isinstance(node, dict):
        if node.get("schema") == "hive.plan/v1":
            return [node]
        return [plan for value in node.values() for plan in _plans(value)]
    return [plan for value in node for plan in _plans(value)] if isinstance(node, list) else []


def plan_1() -> dict:
    return copy.deepcopy(_plans(script())[0])


def case_plan(case_id: str) -> dict:
    """The plan that the case makes. The state answers before it still show plan version 1."""
    return copy.deepcopy(next(plan for plan in _plans(cases()[case_id]["lines"]) if plan["plan_version"] > 1))


def package_of(robot_id: str, **states: str) -> dict:
    """A package whose skills have passed their tests; `states` sets other states by skill."""
    package = build.package(robot_id)
    for skill in package["skills"]:
        skill["state"] = states.get(skill["skill"], "tested")
    return package


def fleet(*robot_ids: str) -> list:
    """Cards of tested robots, with the package hashes of the script."""
    hashes = {p["robot_id"]: p["package_hash"] for p in plan_1()["versions"]["packages"]}
    found = []
    for robot_id in robot_ids or ROBOTS:
        package = package_of(robot_id)
        package["package_hash"] = hashes.get(robot_id, package["package_hash"])
        text = json.dumps(package).replace(f"{robot_id.split('-')[0]}-01", robot_id)
        found.append(cards.card(build.record(robot_id), json.loads(text), build.heartbeat(robot_id)))
    return found


def facts(**over) -> ValidateFacts:
    return ValidateFacts(**({"zones": ZONES, "objects": frozenset(("box_17",)), "done": {}, "goal_pins": None,
                             "margins": Margins(build.margins()), "target_known": False, "drone_flying": False,
                             "box_place": "floor"} | over))


def first(findings: list[str]) -> list[str]:
    """What each finding says is wrong: its first sentence. The way out stands after it."""
    return [said.split(". ")[0].removesuffix(".") + "." for said in findings]


def flight(sort: str, task_id: str, *after: str, **over) -> dict:
    """A task "take_off" or "fly" of its own, as the form of the prompt writes it."""
    return prompt.FORMS[sort].task | {"task_id": task_id, "robot_id": "drone-01"} | ({"after": list(after)} if after else {}) | over


def frame_of(plan: dict) -> PlanFrame:
    versions = plan["versions"]
    return PlanFrame(plan["mission_id"], plan["plan_version"], plan["made_at"], plan["words"], versions["margins_version"],
                     versions["zones_hash"], versions["planner"], versions["agent_models"])


# Cards


def test_only_tested_skills_are_on_the_card():
    package = package_of("rover-01", pick="blocked", place="granted_pending_test")
    card = cards.card(build.record("rover-01"), package, None)
    assert {"map_area", "navigate_to", "give_view"} <= card.skills
    assert not {"pick", "place"} & card.skills


def test_a_paused_skill_and_one_that_the_agent_took_off_are_missing():
    paused = [{"skill": "pick", "by": "Test", "at": 1798111000, "why": "The gripper slips."}]
    off = [{"skill": "drive_step", "why": "No free floor."}]
    card = cards.card(build.record("rover-01", paused=paused), package_of("rover-01"), build.heartbeat("rover-01", skills_off=off))
    assert "pick" not in card.skills and "drive_step" not in card.skills
    assert "place" in card.skills


def test_a_robot_with_no_commands_gets_no_card():
    with pytest.raises(ValueError, match="rover-01 takes no commands"):
        cards.card(build.record("rover-01", no_commands=True), package_of("rover-01"), None)


def test_only_the_drone_sees_color_and_flies():
    rover, mule, drone = fleet()
    assert [cards.has_color(c) for c in (rover, mule, drone)] == [False, False, True]
    assert [cards.is_drone(c) for c in (rover, mule, drone)] == [False, False, True]


def test_a_part_has_the_name_of_its_robot():
    rover, mule, _ = fleet()
    assert cards.part(mule, "deck") == "mule-01/deck"
    assert cards.part(rover, "deck") is None
    assert cards.part(rover, "gripper") == "rover-01/gripper"


def test_the_card_carries_the_version_and_the_hash_of_the_package():
    package = package_of("mule-01")
    card = cards.card(build.record("mule-01"), package, None)
    assert (card.version, card.package_hash, card.body) == (package["version"], package["package_hash"], "wheeled_base")
    assert card.streams["scan"]["id"] == "scan"


def test_the_reason_tells_a_paused_skill_from_an_untested_and_a_missing_one():
    record = build.record("rover-01", paused=[{"skill": "pick", "by": "Test", "at": 1798111000, "why": "It slips."}])
    card = cards.card(record, package_of("rover-01", place="granted_pending_test"), None)
    assert cards.skill_missing(card, "pick") == "Its skill pick is paused."
    assert cards.skill_missing(card, "place") == "Its skill place is not tested yet."
    assert cards.skill_missing(card, "dock_to") == "It has no skill dock_to."
    assert cards.skill_missing(card, "navigate_to") is None


def test_the_reason_is_the_state_of_the_skill_in_the_package():
    package = package_of("rover-01", pick="paused", place="taken_away", move_arm="blocked")
    card = cards.card(build.record("rover-01"), package, None)
    assert cards.skill_missing(card, "pick") == "Its skill pick is paused: the robot changed after the approval."
    assert cards.skill_missing(card, "place") == "Its skill place failed its live test."
    assert cards.skill_missing(card, "move_arm") == "Its skill move_arm is blocked by a gap."
