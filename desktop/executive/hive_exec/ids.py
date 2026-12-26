"""Ids of missions, attempts and the small things that need a name."""

import re
import secrets
import time
from collections import defaultdict
from pathlib import Path
from typing import Protocol


class Ids(Protocol):
    def mission(self) -> str:
        """For example "m13"."""

    def epoch(self) -> str:
        """The id of this run of the Executive, for example "ex-88f0"."""

    def short(self, prefix: str) -> str:
        """For example "can-11", "q-3", "ans-4", "view-2": a rising number for each prefix."""

    def grants_before(self) -> int:
        """The number after which this run of the Executive counts its rights, above those of every run before."""


class _Counter:
    def __init__(self, start: int = 0) -> None:
        self._counts: dict[str, int] = defaultdict(lambda: start)

    def short(self, prefix: str) -> str:
        self._counts[prefix] += 1
        return f"{prefix}-{self._counts[prefix]}"


class RealIds(_Counter):
    """An agent drops a message whose id it has seen, so a later run of the Executive must not count from 1 again.

    It starts at the time of its start in seconds: no run makes more than one id a second for long.
    """

    def __init__(self, missions_dir: Path) -> None:
        self._started = int(time.time())
        ran_before = any(p.is_dir() for p in missions_dir.glob("m*"))  # without a mission nobody has got an id yet
        super().__init__(self._started if ran_before else 0)
        self.missions_dir = missions_dir

    def mission(self) -> str:
        """One above the highest folder named m<number>. The folder itself is made by open_mission."""
        numbers = [int(m.group(1)) for p in self.missions_dir.glob("m*") if p.is_dir() and (m := re.fullmatch(r"m(\d+)", p.name))]
        return f"m{max(numbers, default=0) + 1}"

    def epoch(self) -> str:
        return f"ex-{secrets.token_hex(2)}"

    def grants_before(self) -> int:
        return self._started  # also without a mission: the Composer gets rights during its motion tests


class FakeIds(_Counter):
    def __init__(self, mission: str = "m12", epoch: str = "ex-88f0") -> None:
        super().__init__()
        self._mission = mission
        self._epoch = epoch

    def mission(self) -> str:
        return self._mission

    def epoch(self) -> str:
        return self._epoch

    def grants_before(self) -> int:
        return 0


_ATTEMPT = re.compile(r"([^.]+)\.r(\d+)\.([^.]+)\.a(\d+)")


def attempt_id(mission_id: str, plan_version: int, task_id: str, number: int) -> str:
    """For example m12.r1.t4.a1."""
    return f"{mission_id}.r{plan_version}.{task_id}.a{number}"


def parse_attempt_id(attempt_id: str) -> tuple[str, int, str, int]:
    """The reverse of attempt_id: mission, plan version, task, number."""
    found = _ATTEMPT.fullmatch(attempt_id)
    if not found:
        raise ValueError(f"{attempt_id!r} is not an attempt id like m12.r1.t4.a1.")
    mission_id, version, task_id, number = found.groups()
    return mission_id, int(version), task_id, int(number)


def robot_ns(robot_id: str) -> str:
    """The ROS name part of a robot: rover-01 becomes rover_01."""
    return robot_id.replace("-", "_")
