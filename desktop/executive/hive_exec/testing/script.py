"""The shared mission script as lines: contracts/mission/mission.jsonl and the 13 cases of cases.json."""

import copy
import json
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from hive_common import pages

FOLDER = pages.FOLDER / "mission"
WORLD = "/hive/world/"  # the services and topics of shared perception
ASKED = ("PUT /v1/", "POST /v1/", "DELETE /v1/", "GET /v1/attempts", "GET /api/composer/")  # what the Executive itself asks


@dataclass(frozen=True)
class Line:
    n: int
    t: float
    from_: str
    to: str
    carrier: str
    schema: str | None
    body: Any
    note: str


def _line(raw: dict, n: int) -> Line:
    return Line(n, float(raw["t"]), raw["from"], raw["to"], raw["carrier"], raw.get("schema"), raw.get("body"), raw.get("note", ""))


@lru_cache
def _mission() -> tuple[Line, ...]:
    text = (FOLDER / "mission.jsonl").read_text("utf-8")
    return tuple(_line(raw, raw["n"]) for raw in map(json.loads, filter(str.strip, text.splitlines())))


@lru_cache
def _cases() -> tuple[dict, ...]:
    return tuple(json.loads((FOLDER / "cases.json").read_text("utf-8")))


def _fresh(lines: Any) -> list[Line]:
    """Copies of the bodies, so that a player may change what it reads."""
    return [Line(ln.n, ln.t, ln.from_, ln.to, ln.carrier, ln.schema, copy.deepcopy(ln.body), ln.note) for ln in lines]


def mission() -> list[Line]:
    """The good mission: 334 lines, numbered as in the file."""
    return _fresh(_mission())


def case_ids() -> list[str]:
    return [case["id"] for case in _cases()]


def after(case_id: str) -> int:
    """The number of the last line of the good mission that a case plays."""
    return next(case["after"] for case in _cases() if case["id"] == case_id)


def cases() -> dict[str, list[Line]]:
    """Each case: the good mission up to its line `after`, then the lines of the case, numbered on from there."""
    good = _mission()
    found = {}
    for case in _cases():
        head = [ln for ln in good if ln.n <= case["after"]]
        tail = [_line(raw, case["after"] + i) for i, raw in enumerate(case["lines"], 1)]
        found[case["id"]] = _fresh([*head, *tail])
    return found


def kind(line: Line) -> str:
    """input: goes into the Executive. expected: the Executive must send it. answer: an answer to a request of the
    Executive. world: a service or a topic of shared perception, whoever uses it. other: the Executive never sees it."""
    if line.carrier.startswith(WORLD):
        return "world"
    if line.from_.startswith("executive."):
        return "expected"
    if line.to.startswith("executive."):
        return "answer" if line.carrier.startswith(ASKED) else "input"
    return "other"


def is_call(line: Line) -> bool:
    """A service call with its answer in one line."""
    return isinstance(line.body, dict) and {"request", "answer"} <= set(line.body)


def service(line: Line) -> str:
    """The last part of a name of shared perception: "query", "observe", "robot_poses"."""
    return line.carrier.removeprefix(WORLD)


def allow_tested(package: dict) -> dict:
    """A copy of a package with every skill in the state "tested". The example packages are not tested yet,
    and the Executive gives a task only to a tested skill."""
    made = copy.deepcopy(package)
    made["skills"] = [skill | {"state": "tested"} for skill in made["skills"]]
    return made
