"""Reads the right answers of the test robots. The reviewer, an AI agent, wrote them from the code, never by a parser of
the Composer. No person has checked them."""

from dataclasses import dataclass, field
from fnmatch import fnmatch
from pathlib import Path

import yaml

FOLDER = Path(__file__).parent / "answers"
CLONES = Path.home() / "composer-work/repos"
KINDS = {"package", "publisher", "subscriber", "service_server", "service_client", "action_server", "action_client",
         "parameter", "param_value", "launch_node", "launch_value", "remap", "joint", "controller"}


@dataclass(frozen=True)
class Row:
    kind: str
    name: str
    value: object  # a message type, a package version, the default of a parameter, a joint type
    file: str
    first: int
    last: int
    limits: dict = field(default_factory=dict, hash=False)


@dataclass(frozen=True)
class Answers:
    robot: str
    body: str
    repo: str
    commit: str
    complete: tuple[dict, ...]
    facts: tuple[Row, ...]
    unclear: tuple[Row, ...]
    never: tuple[tuple[str, str, str], ...]
    should_grant: tuple[str, ...]  # skills that this code alone supports
    may_grant: tuple[str, ...]  # right with and without
    not_granted: dict = field(hash=False)  # why every other grant is wrong; "*" stands for all that are not named

    def why_not(self, skill: str) -> str:
        return self.not_granted.get(skill, self.not_granted["*"])

    def covers(self, kind: str, file: str) -> bool:
        """True when the answers hold every fact of this kind in this file."""
        return any(kind in part["kinds"] and fnmatch(file, part["files"]) for part in self.complete)


def _row(entry: list) -> Row:
    kind, name, value, file, lines, *limits = entry
    first, _, last = str(lines).partition("-")
    return Row(kind, name, value, file, int(first), int(last or first), limits[0] if limits else {})


def read(path: Path) -> Answers:
    text = yaml.safe_load(path.read_text("utf-8"))
    return Answers(text["robot"], text["body"], text["repo"], text["commit"], tuple(text["complete"]),
                   tuple(map(_row, text["facts"])), tuple(map(_row, text["unclear"])),
                   tuple((kind, name, why) for kind, name, why in text["never"]),
                   tuple(text["grants"]["should"]), tuple(text["grants"]["may"]), text["grants"]["not"])


def all_answers() -> list[Answers]:
    return [read(path) for path in sorted(FOLDER.glob("*.yaml"))]
