"""No password that a person types by mistake is stored: the filter that cleans the robot's code looks at their words first."""

import logging
import tempfile
from collections.abc import Iterator
from pathlib import Path

from hive_models.clean_copy import NotClean, make

from .refused import BadMessage

log = logging.getLogger(__name__)


def refuse_secrets(message: dict, program: Path) -> None:
    """BadMessage with the place of the first text that looks like a secret, never with the text. `program` is Betterleaks."""
    texts = list(_texts(message))
    with tempfile.TemporaryDirectory(prefix="hive-typed-") as place:
        words = Path(place, "words")
        words.mkdir()
        for number, (_, text) in enumerate(texts):
            (words / f"{number}.txt").write_text(text, encoding="utf-8")
        try:
            copy = make(words, Path(place, "clean"), program)
        except NotClean as error:
            log.error("Nothing was stored: %s", error)
            raise BadMessage(["$: the filter for passwords did not work, so nothing was stored. The log says why"]) from error
    if found := sorted(int(Path(one["file"]).stem) for one in (*copy.hidden, *copy.left_out)):
        raise BadMessage([f"{texts[found[0]][0]}: this looks like a password or a key. Write it without one"])


def _texts(value: object, at: str = "$") -> Iterator[tuple[str, str]]:
    if isinstance(value, dict):
        for name, one in value.items():
            yield from _texts(one, f"{at}.{name}")
    elif isinstance(value, list):
        for number, one in enumerate(value):
            yield from _texts(one, f"{at}[{number}]")
    elif isinstance(value, str):
        yield at, value
