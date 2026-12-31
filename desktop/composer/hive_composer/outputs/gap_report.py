"""composer.gap-report: every gap that was found, once, and a check that each blocked skill points to one."""

from __future__ import annotations

from hive_common import pages

MOVES = ("base", "arm", "flight_transit")  # the motion classes that need the right to move; holding does not
WORST = {"all_motion": 0, "skills": 1, "nothing": 2}


class NoGap(ValueError):
    """A blocked skill that no gap explains, or two gaps under one name. The text says which."""


def stops(gap: dict, card: dict) -> bool:
    """Whether this gap is a reason that the skill is blocked."""
    if gap["blocks"] == "skills":
        return card["skill"] in gap.get("skills", [])
    if gap["blocks"] == "all_motion":
        return card.get("motion_class") in MOVES
    return gap["about"] == card["skill"]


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
    ordered = sorted(gaps.values(), key=lambda gap: (WORST[gap["blocks"]], gap["id"]))
    report = {"schema": "hive.gap_report/v1", "robot_id": robot_id, "version": version, "gaps": ordered}
    return pages.check(report, "hive.gap_report/v1")
