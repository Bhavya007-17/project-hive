"""From what a person handed in to the facts file: intake, clean copy, parsers."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

from hive_models.read_robot import fetch

from . import check_quotes, facts, parse, parse_setup
from .intake import Intake, take
from .redact import Cleaned, clean


@dataclass(frozen=True)
class Read:
    intake: Intake
    cleaned: Cleaned
    facts: dict  # the shape `facts` of hive_composer.shapes


def read(message: dict, place: Path, program: Path, robot: str, uploads: Path | None = None, fetcher=fetch,
         jobs: Callable[[Intake, Cleaned], list] | None = None) -> Read:
    """`program` is Betterleaks. The same code gives the same facts.

    `jobs` is asked for the sandbox runs of the chosen setup once the clean copy is there, and its errors go through."""
    taken = take(message, place, uploads, fetcher)
    cleaned = clean(taken, place, program)
    said = cleaned.hide(message)
    named = tuple(replace(one, path=entry["path"]) for one, entry in zip(taken.taken, said["inputs"], strict=True))
    taken = replace(taken, taken=named, gaps=cleaned.gaps)
    firmware = said.get("firmware", {})
    firmware = firmware["version"] if firmware.get("autopilot") == "px4" else ""
    found = parse.read(taken, cleaned, firmware)
    found, taken, expanded = parse_setup.add(found, taken, jobs(taken, cleaned) if jobs else [], place, program)
    cleaned = replace(cleaned, folders=cleaned.folders | expanded)
    sizes = {(one.id, name): (cleaned.folders[one.id] / name).stat().st_size
             for one in taken.taken for name in one.files if (cleaned.folders[one.id] / name).is_file()}
    built = facts.build(found, taken, robot, sizes)
    return Read(taken, cleaned, check_quotes.verify(built, cleaned.folders))
