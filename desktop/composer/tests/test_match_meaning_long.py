"""A stranger's file decides how long a line is and how large a file. The text that becomes a vector has a limit, and a place that
the models did not see, or that the search saw only in part, says so."""

import pytest

from hive_composer import shapes
from hive_composer.describe import manifest
from hive_composer.match import meaning

from .test_match_meaning import campus, read, run  # noqa: F401  read is a fixture

NEEDLE = 'create_subscription<Twist>("/cmd_vel")'


def text_around(tmp_path, before: str, after: str, lines=(1, 1), quote=NEEDLE) -> str:
    (tmp_path / "a.cpp").write_text(before + NEEDLE + after, encoding="utf-8", newline="\n")
    source = {"input": "code1", "file": "a.cpp", "lines": list(lines), "quote": quote}
    text, whole = meaning._around({"sources": [source]}, {"code1": tmp_path})
    assert whole == (len(text) < meaning.SEARCHED)
    return text


@pytest.mark.parametrize(("before", "after"), [("x" * 90_000, ""), ("", "x" * 90_000), ("x" * 45_000, "x" * 45_000)],
                         ids=["at the end", "at the start", "in the middle"])
def test_a_long_line_gives_a_short_text_with_the_place_in_it(tmp_path, before, after):
    text = text_around(tmp_path, before, after)
    assert NEEDLE in text and len(text) == meaning.SEARCHED


def test_long_lines_around_the_place_do_not_push_it_out(tmp_path):
    long = "y" * 20_000 + "\n"
    text = text_around(tmp_path, long * 5, "\n" + long * 5, lines=(6, 6))
    assert NEEDLE in text and len(text) == meaning.SEARCHED


def test_the_same_words_on_an_earlier_line_are_not_taken_for_the_place(tmp_path):
    text = text_around(tmp_path, NEEDLE + "z" * 20_000 + "\nhere ", "", lines=(2, 2))
    assert "here " + NEEDLE in text


def test_an_ordinary_place_stays_whole(tmp_path):
    lines = "".join(f"line {n}\n" for n in range(1, 10))
    assert text_around(tmp_path, lines, "\n" + lines, lines=(10, 10)).splitlines() == [
        *(f"line {n}" for n in range(5, 10)), NEEDLE, *(f"line {n}" for n in range(1, 6))]


@pytest.mark.parametrize("sign", ["\f", "\v", "\x85", "\u2028"])
def test_a_sign_that_only_python_takes_for_a_line_end_moves_no_line(tmp_path, sign):
    """The facts count lines at \\n, \\r\\n and \\r only."""
    assert NEEDLE in text_around(tmp_path, "//" + sign * 9 + "\n", "", lines=(2, 2))
    place = {"value": "/cmd_vel", "sources": [{"file": "a.cpp", "lines": [2, 2]}]}
    assert meaning._shows({"file": "a.cpp", "lines": [2, 2], "quote": NEEDLE}, place, tmp_path)


def test_a_list_of_places_that_is_cut_says_so():
    names = [f"place_{n}.topic" for n in range(60)]
    gap, = manifest._not_bound({"matches": [], "unmatched": [{"fact": one, "why": shapes.NO_BRICK} for one in names]})
    listed = gap["text"].partition(" places: ")[2].split(", ")
    assert len(gap["text"]) <= 300 and "these 60 places" in gap["text"] and listed == [*names[:len(listed) - 1], "..."]


def why_of(matches: dict, done, name: str) -> str:
    ident = next(one["id"] for one in done.facts["facts"] if one["value"] == name)
    return next(one["why"] for one in matches["unmatched"] if one["fact"] == ident)


async def test_a_place_in_a_file_too_large_for_the_models_says_so(read, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(meaning, "CODE_CHARS", 30)
    calls = []
    before, done, _ = await run(read, tmp_path, campus(calls=calls))
    assert not calls and done["matches"] == before["matches"]
    assert "too large" in why_of(done, read, "/cmd_vel") and "too large" not in why_of(before, read, "/cmd_vel")


async def test_a_place_that_the_search_saw_in_part_says_so(read, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(meaning, "SEARCHED", 60)
    _, done, _ = await run(read, tmp_path, campus(nothing=True))
    assert "only a part" in why_of(done, read, "/cmd_vel")


def test_the_gap_report_says_what_nobody_looked_at():
    unmatched = [{"fact": "a.topic", "why": shapes.NO_BRICK}, {"fact": "b.topic", "why": f"{shapes.NO_BRICK} Its file is too large."}]
    gap = manifest._not_bound({"matches": [], "unmatched": unmatched})[0]
    assert gap["text"] == "For 1 of them: Its file is too large. Hive does not use these 2 places: a.topic, b.topic"
