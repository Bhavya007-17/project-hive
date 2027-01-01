"""Finds a hidden value in the other forms that files write it in: & is &amp; in XML and %26 in an address, and a quote has a
backslash in code. YAML, compose and systemd files write some signs twice.

Each text is read into its plain form, where every sign stands as itself, and the plain values are looked for there. The
pattern for the forms is fixed. So neither a value nor a file of a stranger can make the search slow.
"""

import re
from array import array
from bisect import bisect_left, bisect_right
from collections.abc import Iterable
from html.entities import html5

DEPTH = 3  # chosen; a form in a form in a form, such as XML in an address in XML
SHORTEST = 8  # as in redact.py
ODD = "\x7f"  # stands for letters outside of ASCII, which each encoding writes with other bytes
FORMS = re.compile(
    r"&(?:amp;)*(?:#0*(?P<number>\d{1,7})|#x0*(?P<hex>[0-9a-f]{1,6})|(?P<name>[a-z][a-z0-9]{1,30}));"
    r"|%(?:25)*(?P<byte>[0-9a-f]{2})"
    r"|\\+(?:x(?P<code>[0-9a-f]{2})|u(?P<long>[0-9a-f]{4})|(?P<octal>[0-3][0-7]{2}))?"
    r"|(?P<twice>['\"%${}])(?P=twice)+"  # as '' in YAML and $$ in a compose file; any number of them is one here
    r"|[^\0-\x7f]+", re.IGNORECASE)


def plain(text: str) -> str:
    return _read(text)[0]


def plain_values(values: Iterable[str]) -> tuple[str, ...]:
    """The plain form of each value that is long enough and no plain word, so that no honest text is taken for it."""
    return tuple(sorted({word for word in map(plain, values)
                         if len(word) >= SHORTEST and re.search(r"\d", word) and re.search(r"[A-Za-z]", word)}))


def places(text: str, values: tuple[str, ...]) -> list[tuple[int, int]]:
    """Start and end of each place of the text that holds one of these plain values in any form, in order."""
    shown, steps = _read(text)
    found = []
    for value in values:
        start = shown.find(value)
        while start >= 0:
            found.append((start, start + len(value)))
            start = shown.find(value, start + len(value))
    joined = []
    for start, end in sorted(found):
        for at, stood in reversed(steps):
            start, end = _back(at, stood, start, end)
        if joined and start < joined[-1][1]:
            joined[-1] = joined[-1][0], max(end, joined[-1][1])
        else:
            joined.append((start, end))
    return joined


def _read(text: str) -> tuple[str, list[tuple[array, array]]]:
    """The plain form, and for each step to it where its pieces stood before."""
    steps = []
    for _ in range(DEPTH):
        shown, at, stood = _step(text)
        if shown == text:
            break
        steps.append((at, stood))
        text = shown
    return text, steps


def _step(text: str) -> tuple[str, array, array]:
    """Writes each form as its sign. A piece that starts at at[n] of the result stood at stood[n] of the text."""
    pieces, at, stood = [], array("q"), array("q")
    length = last = 0

    def add(piece: str, start: int) -> None:
        nonlocal length
        pieces.append(piece)
        at.append(length)
        stood.append(start)
        length += len(piece)

    for found in FORMS.finditer(text):
        sign, end = _sign(found)
        if last < found.start():
            add(text[last:found.start()], last)
        if not (sign == ODD and pieces and pieces[-1] == ODD):  # one letter can be several bytes
            add(sign, found.start())
        last = end
    add(text[last:], last)
    add("", len(text))
    return "".join(pieces), at, stood


def _sign(found: re.Match) -> tuple[str, int]:
    """The sign that a form stands for, and where the text goes on. A backslash stands for nothing."""
    kind = found.lastgroup
    if kind is None:
        return ("" if found[0].startswith("\\") else ODD), found.end()
    if kind == "twice":
        return found[kind], found.end()
    if kind == "name":
        sign = html5.get(f"{found[kind]};") or html5.get(f"{found[kind].lower()};")
        if sign is None:  # a word of the code, as in "&speed;"
            return "&", found.start(kind)
    else:
        code = int(found[kind], {"number": 10, "octal": 8}.get(kind, 16))
        sign = chr(code) if code < 128 else ODD
    return (sign if sign.isascii() else ODD), found.end()


def _back(at: array, stood: array, start: int, end: int) -> tuple[int, int]:
    first, behind = bisect_right(at, start) - 1, bisect_left(at, end)
    before = stood[behind] if at[behind] == end else stood[behind - 1] + end - at[behind - 1]
    return stood[first] + start - at[first], before
