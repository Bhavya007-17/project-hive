"""The 13 cases of the shared script, each played after its line of the good mission."""

import pytest

from hive_exec.testing import script
from hive_exec.testing.player import Player
from hive_exec.testing.shadow import ScriptWorld

CASES = ("stop-all", "wifi-gap", "agent-restart", "executive-restart", "grip-fails", "two-boxes-fit", "pilot-takes-over",
         "model-silent", "box-not-on-deck", "robot-changed", "nothing-red", "person-in-the-way", "battery-low")


def test_the_cases_of_the_script_are_the_thirteen_of_this_file():
    assert tuple(script.case_ids()) == CASES


@pytest.mark.parametrize("case_id", CASES)
async def test_case(case_id, tmp_path):
    result = await Player(script.cases()[case_id], tmp_path).play()
    assert result.ok(), result.text()


# ---- no picture shows more than one box

def _alone(page):
    """The recorded page when each picture shows one box: an open match has two boxes beside the red patch, and nobody offers a place."""
    if isinstance(page, list):
        for part in page:
            _alone(part)
    elif isinstance(page, dict):
        if page.get("schema") == "hive.match/v1" and page["method"] == "red_spot":
            for field in ("pattern", "smallest_gap_m", "sigma_gap_m"):
                page.pop(field, None)
            page["boxes_in_picture"] = 1
            if page["result"] == "ambiguous":
                page["nearest"] |= {"second_distance_m": 0.2, "passed": False}
        if "match" in page and "looks" in page:
            page["looks"] = []
        for part in page.values():
            _alone(part)


async def test_a_picture_of_the_target_alone_is_enough_for_every_look(tmp_path, monkeypatch):
    lines, given, asked = script.cases()["two-boxes-fit"], ScriptWorld._propose, []
    for line in lines:
        _alone(line.body)

    def propose(world, request):
        if request["robot_id"] == "drone-01" and "rover-01" not in (names := [target["name"] for target in request["targets"]]):
            asked.append(names)
        return given(world, request)

    monkeypatch.setattr(ScriptWorld, "_propose", propose)
    result = await Player(lines, tmp_path).play()
    assert asked and all(len(names) == 1 for names in asked), asked
    reports = [row["message"] for row in result.rows if row["event"] == "arena_checked"]
    assert [(page["tested_in"], page["verdict"]) for page in reports] == [("map", "proved"), ("picture", "proved"), ("picture", "proved")]
    sent = [row["task_id"] for row in result.rows if row["event"] == "dispatch_intent"]
    assert sent == ["t1", "t3", "t4", "t5", "t6", "t7", "t8"]
    bound = [row["task_id"] for row in result.rows if row["event"] == "proof"
             for check in row["message"]["checks"] if (check["check"]["pred"], check["verdict"]) == ("bound", "proved")]
    assert bound == ["t7"], result.text()
