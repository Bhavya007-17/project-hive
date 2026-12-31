"""The made-up parameter file stays honest: it says so, and its names exist in PX4 1.18.0."""

import re
from pathlib import Path

from hive_composer.library import raw

FILE = Path(__file__).parent / "drone" / "made_up_px4_1.18.0.params"


def test_it_is_called_made_up_in_name_and_first_line():
    assert FILE.name.startswith("made_up")
    assert FILE.read_text(encoding="utf-8").startswith("# MADE UP FILE")


def test_every_name_is_a_px4_parameter():
    known = [e["id"].removeprefix("px4_param/") for e in raw.load() if e["kind"] == "px4_parameter"]
    patterns = [re.compile(re.escape(name).replace(re.escape("${i}"), r"\d+")) for name in known]
    rows = [line.split("\t") for line in FILE.read_text(encoding="utf-8").splitlines() if not line.startswith("#")]
    assert len(rows) > 20
    for vehicle, component, name, value, kind in rows:
        assert (vehicle, component) == ("1", "1") and kind in ("6", "9")
        assert any(pattern.fullmatch(name) for pattern in patterns), name
        float(value)
