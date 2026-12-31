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
        quote = "\n".join(self.lines[first - 1:last])[:QUOTE_CHARS]
        return {"kind": kind, "input": self.input, "file": self.name, "lines": [first, last], "quote": quote} | more
