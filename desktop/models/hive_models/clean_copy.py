"""Copies a robot's code and hides every password and key in the copy. Models only ever read the copy.

Two searches run over each text file: Betterleaks, and the field names in contracts/package/lists.json. The word
<hidden> takes the place of a value, and no line moves. Values are never printed, logged or written down. When in doubt
more is hidden than needed: a fact that is lost this way becomes a gap, a key that gets out cannot be called back.
"""

import json
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from hive_common import pages

HIDDEN = "<hidden>"
VERSION = "2.0.3"  # Betterleaks, MIT
SCAN_S = 600  # guess; the scan of a small repository takes under a second
SHORTEST_REPEAT = 8  # guess; a shorter value is not searched for in the other places, it would hit ordinary words
QUOTES = "\"'"
PAIRS = {"(": ")", "[": "]", "{": "}"}
FIELD = "the name of its field"
TAG = re.compile(r"<(?:[^<>\"']|\"[^\"]*\"|'[^']*')*>")


class NotClean(RuntimeError):
    """There is no copy that a model may read. The text says why, without the value."""


@dataclass(frozen=True)
class CleanCopy:
    folder: Path
    hidden: list[dict]  # file, line and why; never the value
    left_out: list[dict]  # file and why


def make(source: Path, target: Path, program: Path) -> CleanCopy:
    """Copies the text files of `source` into the new folder `target`. NotClean when that is not safe."""
    source, target = source.resolve(), target.resolve()
    if target.exists():
        raise NotClean(f"{target} exists already. A clean copy needs a new folder.")
    if target.is_relative_to(source):
        raise NotClean("The clean copy must not lie inside the code.")
    texts, left_out = _read(source)
    places = {name: field_values(text) for name, text in texts.items()}
    known = {file["file"] for file in left_out}
    for find in scan(program, source):
        name = _name(find, source)
        if name in texts:
            places[name].append((*_span(texts[name], find["location"]), find["rule_id"]))
        elif name not in known and not name.startswith(".git/"):
            raise NotClean(f"Betterleaks found something in {name}, a file that was not read.")
    _add_repeats(texts, places)
    target.mkdir(parents=True)
    try:
        for name, text in texts.items():
            file = target / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(_hide(text, places[name]).encode("latin-1"))
        if left := scan(program, target):
            where = ", ".join(sorted({f"{_name(find, target)} line {find['location']['start_line']}" for find in left}))
            raise NotClean(f"Betterleaks still finds something in the copy: {where}.")
    except BaseException:
        shutil.rmtree(target)  # this call made the folder
        raise
    hidden = {(name, texts[name].count("\n", 0, start) + 1, why)
              for name, spans in places.items() for start, _, why in spans}
    return CleanCopy(target, [{"file": f, "line": n, "why": why} for f, n, why in sorted(hidden)], left_out)


def scan(program: Path, folder: Path) -> list[dict]:
    """The finds of Betterleaks, without their values. It never tries a key at the service it belongs to."""
    env = {name: value for name, value in os.environ.items() if not name.upper().startswith("BETTERLEAKS")}
    env |= {"BETTERLEAKS_VALIDATE": "false", "BETTERLEAKS_ANALYZE": "false"}
    with tempfile.TemporaryDirectory() as place:
        report = Path(place) / "report.json"
        command = [str(program), "filesystem", "--redact", "--silent", "--no-banner", "--no-color",
                   "--no-allow-signatures", "--max-archive-depth=0", "--output", str(report), str(folder)]
        try:
            done = subprocess.run(command, env=env, cwd=place, capture_output=True, timeout=SCAN_S, check=False)
            found = json.loads(report.read_text("utf-8"))
        except (OSError, ValueError, subprocess.TimeoutExpired) as wrong:
            raise NotClean(f"Betterleaks gave no report: {type(wrong).__name__}.") from wrong
    ran = found["scan"]
    if ran["betterleaks_version"] != VERSION:
        raise NotClean(f"This is Betterleaks {ran['betterleaks_version']}, not {VERSION}.")
    if ran["state"] != "complete" or done.returncode not in (0, 1) or ran["num_findings"] != len(found["findings"] or []):
        raise NotClean("Betterleaks did not finish its scan.")
    return found["findings"] or []


def _read(source: Path) -> tuple[dict[str, str], list[dict]]:
    """Every text file, one character per byte so that columns stay right, and what is left out."""
    texts, left_out = {}, []
    for folder, folders, files in os.walk(source):
        here = Path(folder)
        links = [name for name in folders if (here / name).is_symlink() or (here / name).is_junction()]
        folders[:] = sorted(name for name in folders if name != ".git" and name not in links)
        for name in sorted(files + links):
            path = here / name
            shown = path.relative_to(source).as_posix()
            if path.is_symlink() or path.is_junction():
                left_out.append({"file": shown, "why": "It is a link."})
                continue
            if shown == ".git":
                continue
            content = path.read_bytes()
            if b"\0" in content:
                left_out.append({"file": shown, "why": "It is not a text file."})
            else:
                texts[shown] = content.decode("latin-1")
    return texts, left_out


def _name(find: dict, folder: Path) -> str:
    try:
        return Path(find["location"]["path"]).resolve().relative_to(folder).as_posix()
    except ValueError as wrong:
        raise NotClean("Betterleaks named a file outside the code.") from wrong


def _span(text: str, place: dict) -> tuple[int, int]:
    """From lines and columns, both counted from 1 and in bytes, to places in the text. The name of a field stays."""
    start = _line_start(text, place["start_line"]) + place["start_column"] - 1
    end = _line_start(text, place["end_line"]) + place["end_column"]
    if not 0 <= start < end <= len(text):
        raise NotClean("Betterleaks named a place that is not in the file.")
    named = re.compile(rf"[\w-]*(?:{_names()})[\"']?\s*(?:=>|:=|=|:)\s*([\"']?)", re.IGNORECASE).match(text, start, end)
    if named and named.end() < end:
        start = named.end()
        end -= bool(named[1]) and text[end - 1] == named[1]
    return start, end


def _line_start(text: str, line: int) -> int:
    start = 0
    for _ in range(line - 1):
        start = text.find("\n", start) + 1
        if not start:
            raise NotClean("Betterleaks named a line that is not in the file.")
    return start


@lru_cache
def _names() -> str:
    names = pages.values("package:hidden_field_name")
    return "|".join(re.escape(name).replace("_", "[-_]") for name in sorted(names, key=len, reverse=True))


def field_values(text: str) -> list[tuple[int, int, str]]:
    """The places of all values that belong to a field name such as password or wifi_token."""
    spans = []
    for name in re.finditer(rf"(?<![\w-])[\w-]*(?:{_names()})_*(?![\w-])", text, re.IGNORECASE):
        for start, end in _values_of(text, name):
            if text[start:end].strip():
                spans.append((start, end, FIELD))
    return spans


def _values_of(text: str, name: re.Match) -> list[tuple[int, int]]:
    after = name.end()
    if tag := _named_tag(text, name.start()):  # <param name="password" value="x"/>, <param name="password">x</param>
        inside = re.finditer(r"\b(?:value|default)\s*=\s*(?:\"([^\"]*)\"|'([^']*)')", tag[0])
        spans = [value.span(value.lastindex) for value in inside if value.lastindex]
        return [(tag.start() + start, tag.start() + end) for start, end in spans] + _content(text, tag)
    if text[name.start() - 1:name.start()] == "<" and (tag := TAG.match(text, name.start() - 1)):
        return _content(text, tag)  # <password>x</password>
    if listed := re.compile(r"[\"']\s*,\s*").match(text, after):  # declare_parameter("password", "x")
        return [(listed.end(), _closing(text, listed.end()))]
    if sign := re.compile(r"[\"'\]]*[ \t]*(?:=>|:=|[=!]=|=|:(?!:))[ \t]*|[({]\s*(?=[\"'])").match(text, after):
        return [_value(text, name.start(), sign.end())]
    if value := re.compile(r"[\"']?\s*\bvalue\s*:[ \t]*").match(text, after):  # - name: password, then value: x
        return [_value(text, name.start(), value.end())]
    before = text[text.rfind("\n", 0, name.start()) + 1:name.start()].strip()
    if (before == "#define" or name[0].startswith("--")) and (gap := re.compile(r"[ \t]+").match(text, after)):
        return [_value(text, name.start(), gap.end())]
    return []


def _named_tag(text: str, at: int) -> re.Match | None:
    """The tag around this place, when the place is the value of its attribute name."""
    start = text.rfind("<", 0, at)
    if start < 0 or not re.search(r"\b(name|key|id)\s*=\s*[\"'][^\"']*$", text[start:at]):
        return None
    return TAG.match(text, start)


def _content(text: str, tag: re.Match) -> list[tuple[int, int]]:
    if tag[0].endswith("/>"):
        return []
    end = text.find("<", tag.end())
    return [(tag.end(), len(text) if end < 0 else end)]


def _value(text: str, name_at: int, start: int) -> tuple[int, int]:
    """One value: a text in quotes, or the rest of the line, or the deeper lines under it."""
    if quote := re.compile(r"[bBfFrRuUL]{0,2}(\"\"\"|'''|\"|')").match(text, start):
        return quote.end(), _string_end(text, quote.end(), quote[1])
    end = _line_end(text, start)
    line = text[text.rfind("\n", 0, name_at) + 1:name_at]
    python_block = re.match(r"\s*(class|def|if|elif|while|for|with|case)\b", line)  # the lines under it are no value
    if not python_block and re.fullmatch(r"([|>][-+0-9]*|[(\[{\\])?", text[start:end].strip()):
        return start, _block_end(text, line, end)
    return start, end


def _line_end(text: str, at: int) -> int:
    end = text.find("\n", at)
    end = len(text) if end < 0 else end
    return end - 1 if end > at and text[end - 1] == "\r" else end


def _string_end(text: str, at: int, quote: str) -> int:
    """Where a text in quotes ends. Without a closing quote everything up to the end of the file is hidden."""
    while at < len(text):
        if text[at] == "\\":
            at += 2
        elif text.startswith(quote, at):
            return at
        else:
            at += 1
    return len(text)


def _block_end(text: str, before: str, end: int) -> int:
    """The end of the lines that stand deeper than the line of the name, or that are items of its list."""
    depth = len(before) - len(before.lstrip(" \t"))
    for line in re.compile(r"\r?\n([ \t]*)([^\r\n]*)").finditer(text, end):
        inside = len(line[1]) > depth or (len(line[1]) == depth and line[2].startswith("- "))
        if line[2] and not inside:
            break
        end = line.end()
    return end


def _closing(text: str, start: int) -> int:
    """Where the bracket around this place closes. Brackets in quotes do not count. Else the end of the line."""
    at, open_ = start, []
    while at < len(text):
        sign = text[at]
        if sign in QUOTES:
            at = _string_end(text, at + 1, sign)
            if at == len(text):
                return at
        elif sign in PAIRS:
            open_.append(sign)
        elif sign in PAIRS.values():
            if not open_:
                return at
            open_.pop()
        at += 1
    return _line_end(text, start)


def _add_repeats(texts: dict[str, str], places: dict[str, list]) -> None:
    """A value that was hidden once is hidden wherever it stands, such as a Wi-Fi password in the README."""
    values = set()
    for name, spans in places.items():
        for start, end, why in spans:
            value = re.split(r"\s+(?:#|//)", texts[name][start:end].strip())[0].rstrip(";,)}]").strip(QUOTES)
            sure = why != FIELD or re.search(r"\d", value)  # std::string can stand there too
            if len(value) >= SHORTEST_REPEAT and sure and not re.search(r"\s", value) and value != HIDDEN:
                values.add(value)
    for value in values:
        for name, text in texts.items():
            places[name] += [(find.start(), find.end(), "the same value again")
                             for find in re.finditer(re.escape(value), text)
                             if not any(start <= find.start() and find.end() <= end for start, end, _ in places[name])]


def _hide(text: str, spans: list[tuple[int, int, str]]) -> str:
    """Puts <hidden> on every line of every span. The line ends stay, so every line keeps its number."""
    joined: list[list[int]] = []
    for start, end, _ in sorted(spans):
        if joined and start <= joined[-1][1]:
            joined[-1][1] = max(joined[-1][1], end)
        else:
            joined.append([start, end])
    parts, at = [], 0
    for start, end in joined:
        parts += [text[at:start], re.sub(r"[^\r\n]+", HIDDEN, text[start:end])]
        at = end
    return "".join(parts) + text[at:]
