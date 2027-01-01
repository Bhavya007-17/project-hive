"""Lets a file be opened again in which the filter of hive_models hid a secret.

The filter hides a secret and often the rest of its line, with brackets and quotes. Then Python and XML cannot open the
file, and the sandbox loses every node of it. Here the signs of the code come back, and never a word that was hidden: each
text and number stands there as "<hidden>", and a name as hidden_1, unless the clean file shows that same name at another
place or Python or ROS gave it. True, False and None are no secret and stay. A file in which a hidden value decides
something gets a name that does not exist for its hidden values: it can be read, and it stops when it is launched, because
nobody knows which way the real value goes. What still cannot be opened stays as the filter left it, and the reading says so.
"""

import ast
import builtins
import io
import json
import keyword
import re
import tokenize
from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from html import escape
from pathlib import Path

from hive_models.clean_copy import HIDDEN
from lxml import etree

XML = (".xml", ".launch", ".xacro", ".urdf", ".srdf", ".sdf")
OPEN, CLOSE = "([{", ")]}"
TEXT = f'"{HIDDEN}"'
UNKNOWN = "value_that_the_filter_hid"
PLAIN = ("True", "False", "None")
ASKS = {"IfCondition", "UnlessCondition", "LaunchConfigurationEquals", "LaunchConfigurationNotEquals", "PythonExpression",
        "IfElseSubstitution", "EqualsSubstitution", "NotEqualsSubstitution", "NotSubstitution", "AndSubstitution",
        "OrSubstitution", "AnySubstitution", "AllSubstitution", "bool", "any", "all"}  # what these get decides something
# The names of ROS for what a launch file gives to a node or an argument. Without one, a value would be lost unseen.
KEPT = {"package", "executable", "name", "namespace", "parameters", "remappings", "arguments", "ros_arguments", "condition",
        "output", "default_value", "description", "choices"}
# Steps of a launch file that hold a name and a value. As a text, one of them would stop the whole file.
STEPS = {"DeclareLaunchArgument", "SetLaunchConfiguration", "SetEnvironmentVariable", "SetParameter"}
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
        if not path.is_file() or HIDDEN.encode() not in (marked := path.read_bytes()):
            continue
        before = (stage / path.relative_to(target)).read_bytes()
        if (now := _without_empty_places(before, marked)) != marked:
            path.write_bytes(now)
        opens = {".py": _python_opens, ".json": _json_opens}.get(path.suffix) or (_xml_opens if path.suffix in XML else None)
        if not opens or not opens(before):
            continue
        ways = [now] if opens(now) else [_python(before, now), _python(before, now, False)] if path.suffix == ".py" else [
            _json(before, now) if path.suffix == ".json" else now.replace(HIDDEN.encode(), escape(HIDDEN).encode())]
        if new := next(filter(opens, ways), None):
            path.write_bytes(_stopped(new) if path.suffix == ".py" and _decides(new) else new)


def _without_empty_places(before: bytes, now: bytes) -> bytes:
    """The filter also marks a place where nothing stood, as in password = "". There the line is the one of the original."""
    return b"\n".join(was if line.replace(HIDDEN.encode(), b"", 1) == was else line
                      for was, line in zip(before.split(b"\n"), now.split(b"\n"), strict=True))


def _python_opens(data: bytes) -> bool:
    try:
        ast.parse(data)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return False
    return True


def _json_opens(data: bytes) -> bool:
    try:
        json.loads(data)
    except (ValueError, RecursionError):
        return False
    return True


def _json(before: bytes, now: bytes) -> bytes:
    """For a file with one value in a line, as the sandbox writes its results. A value with a hidden part is hidden whole,
    and so is a hidden key that stands nowhere else."""
    text = now.decode("latin-1")
    lines = text.split("\n")
    for at, was in enumerate(before.decode("latin-1").split("\n")):
        if HIDDEN in lines[at] and (parts := re.fullmatch(r'(\s*)("[^"\\]*": )?(.*?)(,?)', was)):
            space, key, value, comma = parts.groups("")
            key = key if not key or lines[at].startswith(space + key) or key in text else f"{TEXT}: "
            lines[at] = space + key + (value if value in ("true", "false", "null", "[", "{") else TEXT) + comma
    return "\n".join(lines).encode("latin-1")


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

    rows, starts = original.split("\n"), [one.start for one in words]
    for place in _places(rows, lines):
        row, start, _ = place[0]
        in_front = rows[row][:start].rstrip()
        near = words[max(0, bisect_left(starts, (row + 1, start)) - 1):bisect_right(starts, (place[-1][0] + 1, place[-1][2]))]
        begins = whole and in_front.endswith((*OPEN, ",", "=", ":", "return"))
        for at, text in zip((one[0] for one in place), _filled(near, place, begins, named), strict=True):
            fills.setdefault(at, []).append(text)
    for at, texts in fills.items():
        first, *rest = lines[at].split(HIDDEN)
        lines[at] = (first + "".join(text + part for text, part in zip(texts, rest, strict=True))).rstrip(" ")
    return "\n".join(lines).encode("latin-1")

def _decides(code: bytes) -> bool:
    """Is there a condition or a comparison in which a hidden value stands, or something that was made of one?"""
    try:
        every = list(ast.walk(ast.parse(code)))
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return False
    made = {HIDDEN}  # the names and the texts that lead to a hidden value
    while True:
        new = {name for one in every for name in _leads(one, made)} - made
        if not new:
            break
        made |= new
    tests = [part for one in every for part in
             ([one.test] if isinstance(one, ast.If | ast.IfExp | ast.While | ast.Assert) else
              one.ifs if isinstance(one, ast.comprehension) else
              [one.subject] if isinstance(one, ast.Match) else
              [one] if isinstance(one, ast.Compare | ast.BoolOp) or isinstance(one, ast.UnaryOp) and isinstance(one.op, ast.Not) else
              [*one.args, *(each.value for each in one.keywords)] if isinstance(one, ast.Call) and _name(one.func) in ASKS else [])]
    return any(_holds(one, made) for one in tests)


def _stopped(code: bytes) -> bytes:
    """The same code with a name that does not exist in place of each text with a hidden part. Every line keeps its number."""
    tree, lines = ast.parse(code), code.split(b"\n")
    said = {id(one.value) for one in ast.walk(tree) if isinstance(one, ast.Expr)}  # the text that explains a function
    parts = {id(part) for one in ast.walk(tree) if isinstance(one, ast.JoinedStr) for part in ast.walk(one) if part is not one}
    texts = [one for one in ast.walk(tree) if isinstance(one, ast.Constant | ast.JoinedStr) and id(one) not in said | parts and
             _holds(one, {HIDDEN})]
    for one in sorted(texts, key=lambda one: (one.lineno, one.col_offset), reverse=True):
        first, last = one.lineno - 1, one.end_lineno - 1
        rest = lines[last][one.end_col_offset:]
        lines[first] = lines[first][:one.col_offset] + UNKNOWN.encode() + (b"\\" if last > first else rest)
        for row in range(first + 1, last + 1):
            lines[row] = b"\\" if row < last else b" " + rest
    return b"\n".join(lines)


def _leads(one: ast.AST, made: set[str]) -> list[str]:
    """What a hidden value is called from here on: a variable, a field, an argument of a function or of the launch file."""
    if isinstance(one, ast.Assign | ast.AnnAssign | ast.AugAssign | ast.NamedExpr) and one.value and _holds(one.value, made):
        return [_name(part) for target in (one.targets if isinstance(one, ast.Assign) else [one.target]) for part in ast.walk(target)
                if isinstance(part, ast.Name | ast.Attribute)]
    if isinstance(one, ast.arguments):
        places = [*one.posonlyargs, *one.args]
        pairs = [*zip(places[len(places) - len(one.defaults):], one.defaults, strict=True), *zip(one.kwonlyargs, one.kw_defaults, strict=True)]
        return [place.arg for place, value in pairs if value and _holds(value, made)]
    if isinstance(one, ast.Call) and _name(one.func) == "DeclareLaunchArgument" and one.args and _holds(one, {HIDDEN}):
        return [part.value for part in one.args[:1] if isinstance(part, ast.Constant) and isinstance(part.value, str)]
    return []


def _holds(one: ast.AST, made: set[str]) -> bool:
    return any(_name(part) in made or isinstance(part, ast.Constant) and isinstance(part.value, str) and HIDDEN in part.value
               for part in ast.walk(one))


def _name(one: ast.AST) -> str | None:
    """The word of a variable or a field, or a text."""
    return one.id if isinstance(one, ast.Name) else one.attr if isinstance(one, ast.Attribute) else (
        one.value if isinstance(one, ast.Constant) and isinstance(one.value, str) else None)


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
    """What stands for a hidden place, one text for each of its lines. `words` are those of the place and the one before it."""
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
            ends_here = (cut.end[0], cut.end[1] - len(cut.quote)) == start  # all of the text is still there
            filled[cut.end[0]] = cut.quote if ends_here else HIDDEN + cut.quote
    elif cut and cut.kind == "name":
        filled[first] = cut.text[start[1] - cut.start[1]:] if named(cut.text) == cut.text and cut.end <= end else "_hidden"
    elif cut:
        filled[first] = HIDDEN  # the rest of a number would be another number
    values = [one for one in _values(inside) if [word.text for word in one] not in [[plain] for plain in PLAIN]] if begins and not cut else []
    firsts, held = [one[0] for one in values], [word for one in values for word in one]
    before = {row: one[1] for row, one in zip(filled, place)} | ({cut.end[0]: cut.end[1]} if cut else {})
    for one in inside:
        text = (one.text if one.kind == "sign" else TEXT if one.kind in ("text", "number") else
                named(one.text) if one.kind == "name" else "")
        if one in held:
            text = TEXT if one in firsts else ""
        row = one.start[0]
        filled[row] += " " * (one.start[1] - before[row]) * bool(text) + text
        before[one.end[0]] = one.end[1]
    if open_ := next((one for one in words if start <= one.start < end < one.end), None):  # its end is still there
        gap = " " * (open_.start[1] - before[open_.start[0]])
        filled[open_.start[0]] += gap + {"text": open_.quote + HIDDEN, "name": "hidden_", "comment": "# "}.get(open_.kind, HIDDEN)
    elif not cut or cut.end <= end:
        filled[last] += " " * (end[1] - before[last])
    return list(filled.values())


def _values(inside: list[Word]) -> list[list[Word]]:
    """The value that a place begins with. Of a step of a launch file it is each value in its brackets, but no list."""
    value = _value(inside)
    if len(value) < 3 or value[0].text not in STEPS or value[1].text != "(":
        return [value] if value else []
    found, rest = [], value[2:]
    while one := _value(rest):
        found += [one] if one[0].text != "[" else []
        rest = rest[rest.index(one[-1]) + 2:]
    return found


def _value(inside: list[Word]) -> list[Word]:
    """The words of the value that a place begins with: up to the next comma or the bracket that closes around it."""
    at, depth = 2 if [one.text for one in inside[1:2]] == ["="] and inside[0].kind == "name" else 0, 0
    found = []
    for one in inside[at:]:
        if depth == 0 and (one.kind == "end" or one.text in (*CLOSE, ",", "=", ":", ";")):
            break
        depth += (one.text in OPEN) - (one.text in CLOSE) if one.kind == "sign" else 0
        found += [one] if one.kind != "comment" else []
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
