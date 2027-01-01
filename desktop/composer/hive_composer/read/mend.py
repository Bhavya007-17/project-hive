"""Lets a file be opened again in which the filter of hive_models hid a secret.

The filter hides a secret and often the rest of its line, with brackets and quotes. Then Python and XML cannot open the
file, and the sandbox loses every node of it. Here the brackets and commas come back, and never a word that was hidden:
only the signs in SIGNS and the one argument name in KEPT are taken from the original. What still cannot be opened stays
as the filter left it, and the reading says so.
"""

import ast
import io
import re
import tokenize
from html import escape
from pathlib import Path

from hive_models.clean_copy import HIDDEN
from lxml import etree

XML = (".xml", ".launch", ".xacro", ".urdf", ".srdf", ".sdf")
OPEN, CLOSE = "([{", ")]}"
SIGNS = (*CLOSE, ",", ":")
KEPT = "default_value"  # DeclareLaunchArgument takes its value only with this name
LAYOUT = (tokenize.NL, tokenize.NEWLINE, tokenize.COMMENT, tokenize.INDENT, tokenize.DEDENT, tokenize.ENDMARKER)


def mend(stage: Path, target: Path) -> None:
    """`stage` holds the originals, `target` the clean copy. Every line keeps its number."""
    for path in sorted(target.rglob("*")):
        opens = _python_opens if path.suffix == ".py" else _xml_opens if path.suffix in XML else None
        if not opens or not path.is_file() or HIDDEN.encode() not in (now := path.read_bytes()):
            continue
        before = (stage / path.relative_to(target)).read_bytes()
        if opens(now) or not opens(before):
            continue
        new = _python(before, now) if path.suffix == ".py" else now.replace(HIDDEN.encode(), escape(HIDDEN).encode())
        if opens(new):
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


def _python(before: bytes, now: bytes) -> bytes:
    """The clean text, with a text in quotes for each hidden place and the signs that belong to the code around it."""
    original, lines = before.decode("latin-1"), now.decode("latin-1").split("\n")
    try:
        tokens = [one for one in tokenize.generate_tokens(io.StringIO(original).readline) if one.type not in LAYOUT]
    except (tokenize.TokenError, SyntaxError):
        return now
    for places in _places(original.split("\n"), lines):
        (row, start, _), (last, _, end) = places[0], places[-1]
        if any(one.start < (row + 1, start) < one.end for one in tokens):  # in the quotes of a text, and these are still there
            continue
        inside = [one for one in tokens if (row + 1, start) <= one.start and one.end <= (last + 1, end)]
        value, signs = _kept(inside)
        for at, _, _ in places:
            lines[at] = lines[at].replace(HIDDEN, (value if at == row else "") + (signs if at == last else ""), 1)
    return "\n".join(lines).encode("latin-1")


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


def _kept(inside: list) -> tuple[str, str]:
    """The text that stands for the hidden value, if one stood there, and the signs behind it."""
    words = [one.string for one in inside]
    value = "" if not words or words[0] in SIGNS else f'"{HIDDEN}"'
    if words[:2] == [KEPT, "="]:
        value = f"{KEPT}={value}"
    signs, depth = "", 0
    for at, word in enumerate(words):
        depth += word in OPEN
        if depth == 0 and (word in CLOSE or word in SIGNS and at == len(words) - 1):
            signs += word
        elif word in CLOSE:
            depth -= 1
    return value, signs
