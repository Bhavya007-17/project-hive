"""The text of one file of the clean copy, and the places that facts are quoted from."""

import re
from dataclasses import dataclass
from functools import cached_property

QUOTE_CHARS = 400  # hive.source/v1


@dataclass(frozen=True)
class File:
    input: str  # id of the input in the package
    name: str  # path from the top of that input's folder
    data: bytes

    @cached_property
    def lines(self) -> list[str]:
        lines = re.split(r"\r\n|\r|\n", self.data.decode("utf-8", errors="replace"))
        return lines if lines[-1] or len(lines) == 1 else lines[:-1]

    def source(self, first: int, last: int = 0, kind: str = "code_line", **more) -> dict:
        """A hive.source/v1 for these lines. A longer quote than the format takes is cut to the lines that fit."""
        last = max(first, min(last or first, len(self.lines)))
        while last > first and len("\n".join(self.lines[first - 1:last])) > QUOTE_CHARS:
            last -= 1
        quote = _cut("\n".join(self.lines[first - 1:last]))
        return {"kind": kind, "input": self.input, "file": self.name, "lines": [first, last], "quote": quote} | more


def _cut(text: str) -> str:
    """At most QUOTE_CHARS, and never through a word or a number: a quote with half a word is refused."""
    if len(text) <= QUOTE_CHARS:
        return text
    return re.sub(r"[\w.]+$", "", text[:QUOTE_CHARS]) if re.match(r"[\w.]", text[QUOTE_CHARS]) else text[:QUOTE_CHARS]
