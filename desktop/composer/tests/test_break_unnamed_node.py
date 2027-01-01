"""A launch file often gives a node no name; then only its code says which section of a parameter file it reads. When two
sections set the same parameter to two values, one of them is the robot's and the other one belongs to another node. The last
one in the file must not stand as the value. Every name is made up."""

import os

import pytest

from hive_composer.describe import startup

from .test_break_full_names import FILES, LAUNCH
from .test_break_parse import facts_of

pytestmark = pytest.mark.skipif(not os.environ.get("BETTERLEAKS"), reason="BETTERLEAKS is not set: the programs were NOT read")


def value(sections: list[tuple[str, float]], tmp_path) -> list | None:
    text = "".join(f"{key}:\n  ros__parameters:\n    speed: {number}\n" for key, number in sections)
    facts = facts_of(FILES | {"own/launch/own.launch.py": LAUNCH.format(""), "own/config/own.yaml": text}, tmp_path)
    entries = [one for one in facts["facts"] if one["kind"] == "parameter" and one["name"] == "speed"]
    found = startup.values_of(facts, entries)
    return found and [one.value for one in found]


@pytest.mark.parametrize("sections", [
    [("own", 0.3), ("other", 9.0)], [("other", 9.0), ("own", 0.3)], [("other", 9.0), ("another", 0.3)],
    [("/**", 0.3), ("other", 9.0)]], ids=str)
def test_two_sections_with_two_values_settle_nothing_wrong(tmp_path, sections):
    right = dict(sections).get("own", 0.3 if sections[0][0] == "/**" else None)
    assert value(sections, tmp_path) in (None, [right])


@pytest.mark.parametrize("sections", [[("own", 0.3)], [("/**", 0.3)], [("own", 0.3), ("other", 0.3)]], ids=str)
def test_a_value_that_is_sure_stays(tmp_path, sections):
    assert value(sections, tmp_path) == [0.3]
