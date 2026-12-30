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


# ---- boxes so far apart that no picture shows more than two of them

FAR = {"box_12": (6.2, 3.1), "box_13": (6.1, -2.2), "box_14": (5.0, 0.6), "box_15": (2.3, 3.2), "box_16": (-1.1, -2.1)}  # box_17 stays


def _spread(page):
    """The recorded page on that floor: the other boxes stand far off, and a match sees two boxes and offers no other place."""
    if isinstance(page, list):
        for part in page:
            _spread(part)
    elif isinstance(page, dict):
        if page.get("name") in FAR and "pose" in page:
            page["pose"]["x_m"], page["pose"]["y_m"] = FAR[page["name"]]
        if page.get("schema") == "hive.match/v1" and page["method"] == "two_checks":
            page |= {"boxes_in_picture": 2, "smallest_gap_m": 2.87}
            page["pattern"] |= {"object": "box_17", "shared_boxes": 2, "passed": False}
        if "match" in page and "looks" in page:
            page["looks"] = []
        for part in page.values():
            _spread(part)


async def test_red_is_tied_to_a_box_although_no_picture_shows_three_of_them(tmp_path, monkeypatch):
    """Two boxes are too few to compare their pattern, so every match stays open. The rover points at the box, the drone confirms."""
    lines, given = script.cases()["two-boxes-fit"], ScriptWorld._propose
    for line in lines:
        _spread(line.body)

    def propose(world, request):
        boxes = [target["name"] for target in request["targets"] if target["name"].startswith("box_")]
        shown = {"box_17" if name == "box_18" else name for name in boxes}  # box_18: the red thing before the match, at the same spot
        return {"answer": {"code": "no_pose"}, "places": []} if len(shown) > 2 else given(world, request)

    monkeypatch.setattr(ScriptWorld, "_propose", propose)
    result = await Player(lines, tmp_path).play()
    reports = [row["message"] for row in result.rows if row["event"] == "arena_checked"]
    assert [(page["tested_in"], page["verdict"]) for page in reports] == [("map", "proved"), ("picture", "proved"), ("picture", "proved")]
    sent = [row["task_id"] for row in result.rows if row["event"] == "dispatch_intent"]
    assert sent == ["t1", "t3", "t4", "t5", "t6", "t7", "t8"]
    bound = [row["task_id"] for row in result.rows if row["event"] == "proof"
             for check in row["message"]["checks"] if (check["check"]["pred"], check["verdict"]) == ("bound", "proved")]
    assert bound == ["t7"], result.text()
