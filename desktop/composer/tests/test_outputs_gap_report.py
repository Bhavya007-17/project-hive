"""Every blocked skill points to a gap, and one name is one gap."""

import json
from pathlib import Path

import pytest

from hive_composer.outputs import gap_report

EXAMPLE = Path(__file__).parents[3] / "contracts/onboarding/examples/gap_report--rover.json"
GAPS = json.loads(EXAMPLE.read_text(encoding="utf-8"))["gaps"]
DRIVE = {"skill": "drive_step", "state": "blocked", "motion_class": "base"}


def test_the_gaps_of_all_blocks_go_in_once_and_the_worst_first():
    report = gap_report.build("rover-01", 1, [DRIVE], GAPS, GAPS)
    assert [gap["id"] for gap in report["gaps"]] == ["base_timeout", "rover_stop"]


def test_a_blocked_skill_without_a_reason_is_refused():
    with pytest.raises(gap_report.NoGap, match="drive_step"):
        gap_report.build("rover-01", 1, [DRIVE], [GAPS[0]])


def test_a_gap_that_names_the_skill_is_a_reason():
    named = GAPS[0] | {"blocks": "skills", "skills": ["drive_step"]}
    assert gap_report.build("rover-01", 1, [DRIVE], [named])["gaps"]


def test_two_gaps_under_one_name_are_refused():
    with pytest.raises(gap_report.NoGap, match="rover_stop"):
        gap_report.build("rover-01", 1, [], [GAPS[0]], [GAPS[0] | {"text": "Something else."}])


def test_a_stop_of_all_motion_is_no_reason_to_block_a_hold():
    hold = {"skill": "hold", "state": "blocked", "motion_class": "safety"}
    assert not gap_report.stops(GAPS[1], hold) and gap_report.stops(GAPS[1], DRIVE)


def test_a_gap_that_blocks_nothing_is_no_reason_even_when_it_is_about_the_skill():
    note = GAPS[0] | {"about": "drive_step", "blocks": "nothing"}
    note.pop("skills", None)
    with pytest.raises(gap_report.NoGap, match="drive_step"):
        gap_report.build("rover-01", 1, [DRIVE], [note])


def unread(number: int, text: str, file: str = "a.py", **more) -> dict:
    return {"id": f"no_type{number}", "kind": "unreadable_source", "about": file, "text": text, "blocks": "nothing", "closed_by": "person",
            "source": {"kind": "code_line", "input": "code1", "file": file, "lines": [number, number], "quote": "x"}} | more


def shown(*gaps: dict) -> list[dict]:
    return gap_report.build("rover-01", 1, [], list(gaps))["gaps"]


def test_many_gaps_of_one_sort_in_one_file_are_one_with_their_number():
    """One arm gave 366 gaps for the services whose names one variable starts, and a person had to read them all."""
    ask = "The code does not settle it (variable). Which name does the service have that the code writes as `{}`, when nobody sets it?"
    many = [unread(number, ask.format(f"name+'/move_{number}'")) for number in range(1, 8)]
    (one,) = shown(*many)
    assert one["text"].startswith("7 of this sort in a.py. The first: ") and "name+'/move_1'" in one["text"]
    assert one["source"] == many[0]["source"] and one["blocks"] == "nothing" and one["id"] != many[0]["id"]
    assert shown(*many[:3]) == many[:3]


@pytest.mark.parametrize("text", ["The limits lower, upper of the joint ${{prefix}}joint_{} are no plain numbers.",
                                  "ros2_control commands the joint ${{prefix}}J{}, which no body file has.",
                                  "The message type of the topic /mavros/setpoint_{}/global is not in the code."])
def test_names_without_quotes_are_of_one_sort_too(text):
    assert len(shown(*[unread(number, text.format(number)) for number in range(1, 6)])) == 1


def test_what_differs_in_more_than_a_name_stays_apart():
    names = [unread(number, f"The message type of the topic /a{number} is not in the code.") for number in range(1, 4)]
    assert len(shown(*names, unread(9, "The message type of the service /a9 is not in the code."))) == 4
    assert len(shown(*names, unread(9, "The message type of the topic /a9 is not in the code.", blocks="all_motion"))) == 4
    assert len(shown(*names, unread(9, "The message type of the topic /a9 is not in the code.", kind="missing_role"))) == 4


def test_one_sort_in_several_files_is_one_gap_that_counts_the_files():
    """Ten launch files of one arm, of which a person picked one, gave the same sentence ten times."""
    many = [unread(number, f"launch/arm{number % 3}.launch.py could not be expanded.", f"launch/arm{number % 3}.launch.py") for number in range(1, 8)]
    (one,) = shown(*many)
    assert one["text"].startswith("7 of this sort in 3 files. The first: launch/arm1.launch.py could") and one["about"] == "code1"
    other = [gap | {"source": gap["source"] | {"input": "code2"}} for gap in many[:3]]
    assert len(shown(*many[:3], *[gap | {"id": f"other_{gap['id']}"} for gap in other])) == 6


def test_a_long_first_sentence_still_fits():
    (one,) = shown(*[unread(number, f"`{number}{'x' * 250}` is not read.", "b/" * 60 + "a.py") for number in range(1, 6)])
    assert len(one["text"]) <= 300 and one["text"].startswith("5 of this sort in ")


def test_what_a_live_test_closes_stays_apart_because_the_test_plan_goes_by_its_name():
    live = [unread(number, f"The message type of the topic /a{number} is not in the code.", closed_by="live_test") for number in range(1, 8)]
    assert shown(*live) == live
