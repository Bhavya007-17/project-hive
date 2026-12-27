"""Copies a robot's code and hides every password and key in the copy. Models only ever read the copy.

Three searches run over each text file: Betterleaks, the names of fields such as password, and the usual forms of a
login such as user:password@address. The word <hidden> takes the place of a value, and no line moves. Values are never
printed, logged or written down. When in doubt more is hidden than needed: a fact that is lost this way becomes a gap, a
key that gets out cannot be called back. What the three cannot find is in the README of this folder.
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
LONG = 2000  # signs; so far before the end of a hidden place no other name is looked at, or a long line takes hours
SHORTEST_REPEAT = 8  # guess; a shorter value is not searched for in the other places, it would hit ordinary words
QUOTES = "\"'"
PAIRS = {"(": ")", "[": "]", "{": "}"}
FIELD = "the name of its field"
WORDS = "it stands after a word for a password"
LOGIN = "the form of a login"

# These names are missing on the shared list in contracts/package/lists.json and belong there (open point).
MORE_NAMES = ("pass", "pw", "pword", "passcode", "passwort", "pass_word", "pass_phrase", "credential", "creds",
              "auth", "bearer", "login", "fi_key", "network_key")  # fi_key: wifi_key, Wi-Fi key
CHINESE = "|".join(word.encode().decode("latin-1") for word in ("密码", "口令"))  # the texts have one character per byte
NO_PASSWORD = re.compile(r"(?:com|by|encom|sur|tres|over|under|low|high|band|all)[-_]?pass", re.IGNORECASE)
NO_VALUE = re.compile(r"[-_]?(?:file|path|dir|length|len|size|count|type|index)", re.IGNORECASE)  # password_file
ALSO_WORDS = ("pass", "auth", "bearer", "login", "token")  # in a comment these often mean something else

ADDRESS = re.compile(r"(?:://|(?<![\w.+-])[\w.+-]+:(?!//))([^\s\"'<>]{1,500})@(?=[\w\[{$<])")  # user:password@address
CALL = re.compile(r"(?<!def )\b(?:(begin|beginAP|softAP|addAP|connect|authenticate)|sendline|stdin\.write)\s*\(")
COMMAND = re.compile(
    r"\bsudo\b(?:[^\n;]|\\\r?\n)*?[\s\"'](?:-[A-Za-z]*S|--stdin\b)|\bchpasswd\b|\bsshpass\b|"
    r"\b(?:mosquitto_\w+|curl|mysql\w*|smbclient|redis-cli|mongo\w*|useradd|usermod)\b(?:[^\n]|\\\r?\n)*?[\s\"'](?:-[uUpPa]|--user\b)|"
    r"^[ \t]*send[ \t]+[\"'-]", re.MULTILINE)
RULE = re.compile(r"\n[ \t]*[|+]?[ \t]*:?[-=]+[-=|+: \t]*\r?(?=\n)")  # the line under the names of a table
ROWS = re.compile(r"(?:\n[^\n]*\|[^\n]*|\n[ \t]*\+[-=+]+[ \t]*\r?)+")
PART = re.compile(r"[^\s\"'`,;:|=@\\()\[\]{}<>]+")
SIGN = re.compile(r"\"\"\"|'''|[\"'()\[\]{}\n]")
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
    names = [*pages.values("package:hidden_field_name"), *MORE_NAMES]
    return "|".join(re.escape(name).replace("_", "[-_ ]?") for name in sorted(names, key=len, reverse=True))


@lru_cache
def _name_form() -> re.Pattern:
    """A field name alone or inside a longer one: wifi_password, PASSWORDS, password2, passwordLab, WIFI_PASS_LAB."""
    return re.compile(rf"(?<![\w-])[\w-]*(?P<word>{_names()})s?"
                      rf"(?P<more>_*|[-_]?\d+|[-_]\w[\w-]*|(?-i:(?<=[a-z\d])[A-Z]\w*))(?![\w-])|{CHINESE}", re.IGNORECASE)


def field_values(text: str) -> list[tuple[int, int, str]]:
    """The places of all values that belong to a field name, and of all logins in a known form."""
    spans = [(*find.span(1), LOGIN) for find in ADDRESS.finditer(text)]
    for call in CALL.finditer(text):
        end = _closing(text, call.end())
        if re.search(r",[^,]*[\"']" if call[1] else r"[\"']", text[call.end():end]):
            spans.append((call.end(), end, LOGIN))
    spans += [(*_command(text, find), LOGIN) for find in COMMAND.finditer(text)]
    top = _line_end(text, len(text) - len(text.lstrip("\xef\xbb\xbf\r\n")))
    covered = 0
    for name in _name_form().finditer(text):
        word = (name["word"] or "").lower()
        if NO_VALUE.fullmatch(name["more"] or "") or (word == "pass" and NO_PASSWORD.search(name[0])):
            continue
        if name["word"] == "pWord" or name.end() < covered - LONG:  # stepWord
            continue
        values = [(start, end, why) for start, end, why in _values_of(text, name) if text[start:end].strip()]
        covered = max([covered, *(end for _, end, _ in values)])
        line = text.rfind("\n", 0, name.start()) + 1
        spans += values + [(start, end, FIELD) for start, end in _rows_below(text, line)]
        spans += [(start, end, FIELD) for start, end in _before(text, line, name, bool(values), word in ALSO_WORDS)]
        if name.start() < top and _is_csv(text):
            spans.append((top, len(text), FIELD))
    return spans


def _rows_below(text: str, line: int) -> list[tuple[int, int]]:
    """The rows of a table that has the name in its top line."""
    end = text.find("\n", line)
    if end < 0 or "|" not in text[line:end] or not (rule := RULE.match(text, end)):
        return []
    rows = ROWS.match(text, rule.end())
    return [rows.span()] if rows else []


def _before(text: str, line: int, name: re.Match, value_after: bool, other_meaning: bool) -> list[tuple[int, int]]:
    """Values that stand before the name or, when the name is a title or a comment of its own, on the next line."""
    at, before = name.start(), text[line:name.start()]
    if re.search(r"\bname[\"']?\s*[:=]\s*[\"']?$", before):  # - value: x, then name: password
        above = text.rfind("\n", 0, max(0, line - 1)) + 1
        values = re.compile(r"\b(?:value|default)[\"']?\s*[:=][ \t]*([^\r\n]*)").finditer(text, above, at)
        return [value.span(1) for value in values]
    if other_meaning:
        return []
    comment = re.compile(r"#|//|/\*|<!--").search(text, line, at)
    code = comment and re.compile(r"[=:(,][ \t]*|^[ \t]*-[ \t]|(?=[\"'])", re.MULTILINE).search(text, line, comment.start())
    if code:  # key: x  # the password
        return [(code.end(), comment.start())]
    if re.match(r"[ \t]*(?:#(?!\s*(?:define|undef|if|else|endif|include|pragma)\b)|//|/\*|<!--)", before):
        return [(name.end(), _next_line_end(text, _line_end(text, at)))]
    if value_after:
        return []
    if not re.search(r"[;(){}=]", text[line:_line_end(text, at)]):  # x is the password
        return [(line, at)]
    return [(line + quoted.start(1), line + quoted.end(1)) for quoted in re.finditer(r"[\"']([^\"'\n]+)[\"']", before)]


def _values_of(text: str, name: re.Match) -> list[tuple[int, int, str]]:
    if (known := _known_form(text, name)) is not None:
        return [(start, end, FIELD) for start, end in known]
    why = FIELD if name["word"] and name["word"].lower() in ALSO_WORDS else WORDS
    return [(start, end, why) for start, end in _rest(text, name)]


def _known_form(text: str, name: re.Match) -> list[tuple[int, int]] | None:
    after = name.end()
    if tag := _named_tag(text, name.start()):  # <param name="password" value="x"/>, <param name="password">x</param>
        inside = re.finditer(r"\b(?:value|default)\s*=\s*(?:\"([^\"]*)\"|'([^']*)')", tag[0])
        spans = [value.span(value.lastindex) for value in inside if value.lastindex]
        return [(tag.start() + start, tag.start() + end) for start, end in spans] + _content(text, tag)
    if text[name.start() - 1:name.start()] == "<" and (tag := TAG.match(text, name.start() - 1)):
        return _content(text, tag)  # <password>x</password>
    if listed := re.compile(r"[\"']\s*,\s*|\s*,\s*(?=[\"'])").match(text, after):  # declare_parameter("password", "x")
        return [(listed.end(), _closing(text, listed.end()))]
    if sign := re.compile(r"[\"'\]*`]*(?:[ \t]*\[[^\]\n]*\])*[ \t]*(?:=>|:=|[=!]=|=|:(?!:))[ \t]*").match(text, after):
        return [_value(text, name.start(), sign.end())]
    if value := re.compile(r"[\"']?\s*\bvalue\s*:[ \t]*").match(text, after):  # - name: password, then value: x
        return [_value(text, name.start(), value.end())]
    return None


def _rest(text: str, name: re.Match) -> list[tuple[int, int]]:
    """No known sign after the name, as in a sentence, a command or a call: everything up to the end is hidden."""
    if text.startswith("::", name.end()):  # token::number, a namespace
        return []
    start = re.compile(r"[ \t]*").match(text, name.end()).end()
    end = _statement_end(text, text.rfind("\n", 0, name.start()) + 1, start)
    if re.search(r"(?:\b(?:is|are)|^[^<]?</\w+>)[ \t]*$", text[start:end]):  # the value stands on the next line
        end = _next_line_end(text, end)
    return [(start, end)] if re.search(r"\w", text[start:end]) else []


def _command(text: str, find: re.Match) -> tuple[int, int]:
    """The whole command, with the lines before and after it that belong to it."""
    start, end = text.rfind("\n", 0, find.start()) + 1, _statement_end(text, find.start(), find.end())
    while start and re.search(r"[\\|][ \t]*\r?\n$", text[max(0, start - 99):start]):
        start = text.rfind("\n", 0, start - 1) + 1
    while more := re.compile(r"(?<=\|)[ \t]*\r?\n[^\r\n]+|\r?\n[ \t]*\|[^\r\n]*").match(text, end):
        end = _statement_end(text, end, more.end())
    return start, end


def _is_csv(text: str) -> bool:
    """Lines of values with a line of names on top."""
    lines = [line for line in text.splitlines() if line.strip()]
    signs = [[line.count(sign) for line in lines] for sign in ",;\t"]
    return len(lines) > 1 and any(min(counts) > 0 and len(set(counts)) == 1 for counts in signs)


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
    """One value: a text in quotes with all that is joined to it, or the rest of the line, or the lines under it."""
    if quote := re.compile(r"[bBfFrRuUL]{0,2}(\"\"\"|\'\'\'|\"|')").match(text, start):
        end = _string_end(text, quote.end(), quote[1])
        joined = re.compile(r"\s*(?:[bBfFrRuUL]{0,2}(?=[\"'])|\+\s*)|[ \t]*(?:[%.|?]|<<|(?:if|or|and)\b)\s*").match(text, end + len(quote[1]))
        return quote.end(), max(end, _value(text, name_at, joined.end())[1]) if joined else end
    end = _line_end(text, start)
    line = text[text.rfind("\n", 0, name_at) + 1:name_at]
    python_block = re.match(r"\s*(class|def|if|elif|while|for|with|case)\b", line)  # the lines under it are no value
    if not python_block and re.fullmatch(r"([|>][-+0-9]*|[(\[{\\])?", text[start:end].strip()):
        block = _block_end(text, line, end)
        if not text[start:block].strip():  # Password: and the value on the next line
            return start, _next_line_end(text, end)
        end = block
    return start, max(end, _statement_end(text, start, start))


def _next_line_end(text: str, at: int) -> int:
    """The end of the next line with words. A fence of ``` before it does not count."""
    return re.compile(r"(?:\s*(?:```|~~~)\w*[ \t]*(?=[\r\n]))?\s*[^\r\n]*").match(text, at).end()


def _statement_end(text: str, start: int, at: int) -> int:
    """The end of the line of `at`, or of a later line when a bracket is still open or a line ends with \\."""
    open_, place = [], start
    while found := SIGN.search(text, place):
        sign, place = found[0], found.start()
        before = text[max(0, place - 20):place]
        place = found.end()
        if sign[0] in QUOTES:
            end = _string_end(text, place, sign)
            if end < _line_end(text, place) or (len(sign) == 3 and re.search(r"[=(\[{,:+]\s*[a-zA-Z]{0,2}$", before)):
                place = end + len(sign)  # else it is an apostrophe, or the end of a text that began above
        elif sign == "{" and not re.search(r"(?:[=(\[{,:]\s*|[\w>])$", before):
            if place > at:  # the body of a function, no value
                return _line_end(text, place)
        elif sign in PAIRS:
            open_.append(PAIRS[sign])
        elif open_ and sign == open_[-1]:
            open_.pop()
        elif sign == "\n" and place > at and not open_ and not before.endswith(("\\", "\\\r")):
            return _line_end(text, place - 1)
    return _line_end(text, at) if open_ else len(text)


def _line_end(text: str, at: int) -> int:
    end = text.find("\n", at)
    end = len(text) if end < 0 else end
    return end - 1 if end > at and text[end - 1] == "\r" else end


def _string_end(text: str, at: int, quote: str) -> int:
    """Where a text in quotes ends. Without a closing quote everything up to the end of the file is hidden."""
    for found in re.compile(rf"\\.|{quote}", re.DOTALL).finditer(text, at):
        if found[0] == quote:
            return found.start()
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
    at, open_ = start, 0
    while found := SIGN.search(text, at):
        sign, at = found[0], found.end()
        if sign[0] in QUOTES:
            at = _string_end(text, at, sign) + len(sign)
            if at > len(text):
                return len(text)
        elif sign in PAIRS:
            open_ += 1
        elif sign != "\n":
            if not open_:
                return found.start()
            open_ -= 1
    return _line_end(text, start)


def _worth_finding(text: str, start: int, end: int, why: str) -> set[str]:
    """The parts of a hidden place that are surely secret. Words like std::string or odom can stand there too."""
    whole = text[start:end]
    value = re.split(r"\s+(?:#|//)", whole.strip())[0].rstrip(";,)}]").strip(QUOTES)
    if why not in (FIELD, WORDS, LOGIN):  # Betterleaks found it
        found = set() if re.search(r"\s", value) else {value}
    else:
        places = [whole] if why != FIELD else re.findall(r"\"[^\"\n]*\"|'[^'\n]*'", whole)
        parts = {part.rstrip(".!?*") for place in places for part in PART.findall(place)}
        parts = {part for part in parts if re.search("[A-Za-z]", part) and not re.search("[/_.]", part)}  # no file, no topic
        found = {part for part in parts | {value} if re.search(r"\d", part) and not re.search(r"\s|^[A-Za-z]+-\d{1,2}$", part)}
        if text[start - 1:start] in set(QUOTES) and re.search(r"\S\s+\S", whole):
            found.add(whole)  # a phrase in quotes
    return {value for value in found if len(value) >= SHORTEST_REPEAT and value != HIDDEN}


def _add_repeats(texts: dict[str, str], places: dict[str, list]) -> None:
    """A value that was hidden once is hidden wherever it stands, such as a Wi-Fi password in the README."""
    values = {value for name, spans in places.items() for span in spans for value in _worth_finding(texts[name], *span)}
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
