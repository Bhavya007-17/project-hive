"""The 13 cases of the shared script, each played after its line of the good mission."""

import pytest

from hive_exec.testing import script
from hive_exec.testing.player import Player

CASES = ("stop-all", "wifi-gap", "agent-restart", "executive-restart", "grip-fails", "two-boxes-fit", "pilot-takes-over",
         "model-silent", "box-not-on-deck", "robot-changed", "nothing-red", "person-in-the-way", "battery-low")


def test_the_cases_of_the_script_are_the_thirteen_of_this_file():
    assert tuple(script.case_ids()) == CASES


@pytest.mark.parametrize("case_id", CASES)
async def test_case(case_id, tmp_path):
    result = await Player(script.cases()[case_id], tmp_path).play()
    assert result.ok(), result.text()
