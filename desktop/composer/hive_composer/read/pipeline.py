"""From what a person handed in to the facts file: intake, clean copy, parsers."""

from dataclasses import dataclass
from pathlib import Path

from hive_models.read_robot import fetch

from . import check_quotes, facts, parse
from .intake import Intake, take
from .redact import Cleaned, clean


@dataclass(frozen=True)
class Read:
    intake: Intake
    cleaned: Cleaned
    facts: dict  # the shape `facts` of hive_composer.shapes


def read(message: dict, place: Path, program: Path, robot: str, uploads: Path | None = None, fetcher=fetch) -> Read:
    """`program` is Betterleaks. The same code gives the same facts file."""
    taken = take(message, place, uploads, fetcher)
    cleaned = clean(taken, place, program)
    sizes = {(one.id, name): (cleaned.folders[one.id] / name).stat().st_size
             for one in taken.taken for name in one.files if (cleaned.folders[one.id] / name).is_file()}
    firmware = message.get("firmware", {}).get("version", "")
    built = facts.build(parse.read(taken, cleaned, firmware), taken, robot, sizes)
    return Read(taken, cleaned, check_quotes.verify(built, cleaned.folders))
