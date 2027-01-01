"""composer.gap-report: every gap that was found, once, and a check that each blocked skill points to one."""

from __future__ import annotations

import re
import textwrap

from hive_common import pages

MOVES = ("base", "arm", "flight_transit")  # the motion classes that need the right to move; holding does not
ALIKE = 3  # so many gaps of one sort stand on their own; more are one gap that gives their number
NAMES = re.compile(r"`[^`]*`|\"[^\"]*\"|(?<!\w)'[^']*'|\S*[^\sA-Za-z.,:;()-]\S*|\S+[/.]\S+")  # what the code wrote, not the sentence around it
WORST = {"all_motion": 0, "skills": 1, "nothing": 2}


class NoGap(ValueError):
    """A blocked skill that no gap explains, or two gaps under one name. The text says which."""


def stops(gap: dict, card: dict) -> bool:
    """Whether this gap is a reason that the skill is blocked."""
    if gap["blocks"] == "skills":
        return card["skill"] in gap.get("skills", [])
    return gap["blocks"] == "all_motion" and card.get("motion_class") in MOVES


def build(robot_id: str, version: int, cards: list[dict], *found: list[dict]) -> dict:
    """hive.gap_report/v1 out of the gap lists of all blocks, the ones that stop most first."""
    gaps: dict[str, dict] = {}
    for gap in (gap for one in found for gap in one):
        pages.check(gap, "hive.gap/v1")
        if gaps.setdefault(gap["id"], gap) != gap:
            raise NoGap(f"Two different gaps are called {gap['id']}.")
    for card in cards:
        if card["state"] == "blocked" and not any(stops(gap, card) for gap in gaps.values()):
            raise NoGap(f"The skill {card['skill']} is blocked and no gap says why.")
    ordered = sorted(_joined(list(gaps.values())), key=lambda gap: (WORST[gap["blocks"]], gap["id"]))
    report = {"schema": "hive.gap_report/v1", "robot_id": robot_id, "version": version, "gaps": ordered}
    return pages.check(report, "hive.gap_report/v1")


def _joined(gaps: list[dict]) -> list[dict]:
    """Open questions to a person that stop nothing and differ only in a name are one for each input. Each of them still
    stands in facts.json. What a live test closes stays apart: the test plan goes by its name."""
    sorts: dict[tuple, list[dict]] = {}
    for gap in gaps:
        alike = (gap["kind"], gap["blocks"], gap["closed_by"]) == ("unreadable_source", "nothing", "person") and "source" in gap and "hint" not in gap
        sentence = re.sub(r"#(\W*#)+", "#", NAMES.sub("#", gap["text"]))
        sorts.setdefault((gap["source"]["input"], sentence) if alike else (gap["id"],), []).append(gap)
    return [one for alike in sorts.values() for one in (alike if len(alike) <= ALIKE else [_one_for(alike)])]


def _one_for(alike: list[dict]) -> dict:
    first, files = alike[0], {gap["source"]["file"] for gap in alike}
    file = first["source"]["file"]
    place = f"{len(files)} files" if len(files) > 1 else file if len(file) <= 100 else f"...{file[-97:]}"
    text = f"{len(alike)} of this sort in {place}. The first: {first['text']}"
    return first | {"id": f"{first['id']}.alike", "about": file if len(files) == 1 else first["source"]["input"], "text": textwrap.shorten(text, 300, placeholder=" ...")}
