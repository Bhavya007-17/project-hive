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
