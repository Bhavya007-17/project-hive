"""The margins: the numbers in force, read from a signed hive.margins/v1. Nothing here has a number of its own."""

import re
from pathlib import Path

from hive_common import pages

from .errors import NotStarted

_ID = re.compile(r"M-[a-z][a-z-]*")

# Every M-id that the Executive reads: plan checks, proofs, the floor rules, time limits and budgets.
NEEDED: tuple[str, ...] = (
    "M-age-relation", "M-age-gripper", "M-age-telemetry", "M-age-box", "M-delay-stream",
    "M-bind-window", "M-dwell-lidar", "M-pts-min", "M-px-min",
    "M-gate-bind", "M-gate-bind-ratio", "M-gate-bind-extra", "M-gate-refind", "M-gate-map",
    "M-sigma-pose", "M-sigma-yaw", "M-sigma-object",
    "M-at-tol", "M-at-tol-yaw", "M-at-tol-drone", "M-at-tol-drone-z", "M-at-tol-drone-yaw",
    "M-still", "M-still-yaw", "M-still-time",
    "M-coverage", "M-pad", "M-held-gap", "M-on", "M-on-overlap",
    "M-park", "M-standoff", "M-hover-arrival", "M-deck-gap", "M-mule-place", "M-mule-place-yaw",
    "M-hover-cap", "M-slow", "M-quiet",
    "M-retry-signature", "M-retry-family", "M-search-rounds",
    "M-budget-look-repeat", "M-budget-reorder", "M-budget-look-again", "M-deadline",
    "M-agent-silent", "M-link-lost", "M-cancel-answer", "M-reconnect", "M-app-gone", "M-lease-motion",
    "M-box-gap", "M-box-gap-band", "M-box-clear", "M-walls", "M-grid", "M-grid-gap", "M-outline",
)

Value = float | tuple[float, float]


class Margins:
    def __init__(self, page: dict) -> None:
        try:
            pages.check(page, "hive.margins/v1")
        except pages.BadMessage as bad:
            raise NotStarted(f"The margins file is not a valid hive.margins/v1: {bad}") from bad
        self.version: str = page["version"]
        self._values: dict[tuple[str, str | None], Value] = {}
        for entry in page["values"]:
            key = (entry["margin"], entry.get("robot_id"))
            if key in self._values:
                raise NotStarted(f"The margins file sets {entry['margin']} twice{' for ' + key[1] if key[1] else ''}.")
            value = entry["value"]
            start = pages.entry("executive:margin", entry["margin"]).get("start")
            if isinstance(start, (int, float, list)) and isinstance(value, list) != isinstance(start, list):
                raise NotStarted(f"{entry['margin']} must be {'a span' if isinstance(start, list) else 'one number'} in the margins file.")
            self._values[key] = tuple(value) if isinstance(value, list) else value
        missing = [m for m in NEEDED if (m, None) not in self._values]
        if missing:
            raise NotStarted(f"The margins file has no value for {', '.join(missing)}.")

    def _get(self, margin: str, robot_id: str | None) -> Value:
        for key in ((margin, robot_id), (margin, None)):
            if key in self._values:
                return self._values[key]
        raise KeyError(f"The margins file has no value for {margin}.")

    def number(self, margin: str, robot_id: str | None = None) -> float:
        """The value of a margin that is one number. A robot-specific value wins."""
        value = self._get(margin, robot_id)
        if isinstance(value, tuple):
            raise ValueError(f"{margin} is a span, not one number.")
        return value

    def span(self, margin: str, robot_id: str | None = None) -> tuple[float, float]:
        """The lowest and the highest value of a margin that is a span."""
        value = self._get(margin, robot_id)
        if not isinstance(value, tuple):
            raise ValueError(f"{margin} is one number, not a span.")
        return value

    def resolve(self, arg: str, robot_id: str | None = None) -> float | tuple[float, float] | str:
        """An argument of a check: an M-id becomes its value, any other text stays as it is."""
        return self._get(arg, robot_id) if _ID.fullmatch(arg) else arg


def load(path: Path) -> Margins:
    try:
        page = pages.read(path.read_text("utf-8"))
    except OSError as error:
        raise NotStarted(f"The margins file {path} cannot be read: {error.strerror or error}.") from error
    except ValueError as error:
        raise NotStarted(f"The margins file {path} is not JSON: {error}.") from error
    return Margins(page)
