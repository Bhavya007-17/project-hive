"""Lets a file be opened again in which the filter of hive_models hid a secret.

The filter hides a secret and often the rest of its line, with brackets and quotes. Then Python and XML cannot open the
file, and the sandbox loses every node of it. Here the signs of the code come back, and never a word that was hidden: each
text and number stands there as "<hidden>", and a name as hidden_1, unless the clean file shows that same name at another
place or Python or ROS gave it. What still cannot be opened stays as the filter left it, and the reading says so.
"""

import ast
import builtins
import io
import keyword
import re
import tokenize
from dataclasses import dataclass
from html import escape
from pathlib import Path

from hive_models.clean_copy import HIDDEN
from lxml import etree

XML = (".xml", ".launch", ".xacro", ".urdf", ".srdf", ".sdf")
OPEN, CLOSE = "([{", ")]}"
TEXT = f'"{HIDDEN}"'
# The names of ROS for what a launch file gives to a node or an argument. Without one, a value would be lost unseen.
KEPT = {"package", "executable", "name", "namespace", "parameters", "remappings", "arguments", "ros_arguments", "condition",
        "output", "default_value", "description", "choices"}
KNOWN = {*KEPT, *keyword.kwlist, *dir(builtins)}
KINDS = {tokenize.NAME: "name", tokenize.NUMBER: "number", tokenize.STRING: "text", tokenize.OP: "sign",
         tokenize.NEWLINE: "end", tokenize.COMMENT: "comment"}


@dataclass(frozen=True)
class Word:
    kind: str  # name, number, text, sign, comment, or the end of a line of code
    text: str
    start: tuple[int, int]
    end: tuple[int, int]

    @property
    def quote(self) -> str:
        """What ends this text."""
        return self.text[-3:] if re.fullmatch(r"(?s)\w*(\"\"\"|\'\'\').*\1", self.text) else self.text[-1]


def mend(stage: Path, target: Path) -> None:
    """`stage` holds the originals, `target` the clean copy. Every line keeps its number."""
    for path in sorted(target.rglob("*")):
        opens = _python_opens if path.suffix == ".py" else _xml_opens if path.suffix in XML else None
        if not opens or not path.is_file() or HIDDEN.encode() not in (now := path.read_bytes()):
            continue
        before = (stage / path.relative_to(target)).read_bytes()
        if opens(now) or not opens(before):
            continue
        ways = [_python(before, now), _python(before, now, False)] if path.suffix == ".py" else [
            now.replace(HIDDEN.encode(), escape(HIDDEN).encode())]
        if new := next(filter(opens, ways), None):
            path.write_bytes(new)


def _python_opens(data: bytes) -> bool:
    try:
        ast.parse(data)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return False
    return True


def _xml_opens(data: bytes) -> bool:
    try:
        etree.fromstring(data, etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False))
    except etree.XMLSyntaxError:
        return False
    return True


def _python(before: bytes, now: bytes, whole: bool = True) -> bytes:
    """The clean text with the signs of the code. With `whole`, a value becomes one text, whatever it is made of."""
    original, lines = before.decode("latin-1"), now.decode("latin-1").split("\n")
    try:
        words = _words(original)
    except (tokenize.TokenError, SyntaxError):
        return now
    shown, fills = KNOWN | set(re.findall(r"\w+", now.decode("latin-1").replace(HIDDEN, " "))), {}
    names: dict = {}  # hidden name: what stands for it

    def named(word: str) -> str:
        return word if word in shown else names.setdefault(word, f"hidden_{len(names) + 1}")

    for place in _places(original.split("\n"), lines):
        row, start, _ = place[0]
        in_front = original.split("\n")[row][:start].rstrip()
        begins = whole and in_front.endswith((*OPEN, ",", "=", ":", "return"))
        for at, text in zip((one[0] for one in place), _filled(words, place, begins, named), strict=True):
            fills.setdefault(at, []).append(text)
    for at, texts in fills.items():
        first, *rest = lines[at].split(HIDDEN)
        lines[at] = (first + "".join(text + part for text, part in zip(texts, rest, strict=True))).rstrip(" ")
    return "\n".join(lines).encode("latin-1")


def _words(original: str) -> list[Word]:
    """The words of the code. A text with values in it (f"...") is one word."""
    found, around = [], []
    for one in tokenize.generate_tokens(io.StringIO(original).readline):
        if one.type == tokenize.FSTRING_START:
            around.append(one)
        elif one.type == tokenize.FSTRING_END:
            first = around.pop()
            if not around:
                found.append(Word("text", first.string + one.string, first.start, one.end))
        elif not around and one.type in KINDS:
            found.append(Word(KINDS[one.type], one.string, one.start, one.end))
    return found


def _filled(words: list[Word], place: list[tuple[int, int, int]], begins: bool, named) -> list[str]:
    """What stands for a hidden place, one text for each of its lines."""
    first, last = place[0][0] + 1, place[-1][0] + 1
    start, end = (first, place[0][1]), (last, place[-1][2])
    filled = {first + number: "" for number in range(len(place))}
    inside = [one for one in words if start <= one.start and one.end <= end and one.kind != "end" or
              one.kind == "end" and start <= one.start < end]
    cut = next((one for one in words if one.start < start < one.end), None)
    if cut and cut.kind == "text":  # the place begins in a text whose first quote is still there
        for row in range(first, min(last, cut.end[0]) + 1):
            filled[row] = HIDDEN
        if cut.end <= end:
            filled[cut.end[0]] += cut.quote
    elif cut and cut.kind == "name":
        filled[first] = cut.text[start[1] - cut.start[1]:] if named(cut.text) == cut.text and cut.end <= end else "_hidden"
    elif cut:
        filled[first] = HIDDEN  # the rest of a number would be another number
    held = _value(inside) if begins and not cut else ()
    before = {row: one[1] for row, one in zip(filled, place)} | ({cut.end[0]: cut.end[1]} if cut else {})
    for one in inside:
        text = (one.text if one.kind == "sign" else TEXT if one.kind in ("text", "number") else
                named(one.text) if one.kind == "name" else "")
        if one in held:
            text = TEXT if one is held[0] else ""
        row = one.start[0]
        filled[row] += " " * (one.start[1] - before[row]) * bool(text) + text
        before[one.end[0]] = one.end[1]
    if open_ := next((one for one in words if start <= one.start < end < one.end), None):  # its end is still there
        gap = " " * (open_.start[1] - before[open_.start[0]])
        filled[open_.start[0]] += gap + {"text": open_.quote + HIDDEN, "name": "hidden_", "comment": "# "}.get(open_.kind, HIDDEN)
    elif not cut or cut.end <= end:
        filled[last] += " " * (end[1] - before[last])
    return list(filled.values())


def _value(inside: list[Word]) -> list[Word]:
    """The words of the value that a place begins with: up to the next comma or the bracket that closes around it."""
    at, depth = 2 if [one.text for one in inside[1:2]] == ["="] and inside[0].kind == "name" else 0, 0
    found = []
    for one in inside[at:]:
        if depth == 0 and (one.kind == "end" or one.text in (*CLOSE, ",", "=", ":", ";")):
            break
        depth += (one.text in OPEN) - (one.text in CLOSE) if one.kind == "sign" else 0
        found.append(one)
    return found


def _places(original: list[str], lines: list[str]) -> list[list[tuple[int, int, int]]]:
    """(line, start, end) in the original of what was hidden. A place that goes on in the next line is one list."""
    found = []
    for row, (before, after) in enumerate(zip(original, lines)):
        match = re.fullmatch("(.*?)".join(map(re.escape, after.split(HIDDEN))), before, re.DOTALL) if HIDDEN in after else None
        for start, end in match.regs[1:] if match else ():
            goes_on = found and found[-1][-1][0] == row - 1 and found[-1][-1][2] == len(original[row - 1]) and not before[:start].strip()
            if goes_on:
                found[-1].append((row, start, end))
            else:
                found.append([(row, start, end)])
    return found
