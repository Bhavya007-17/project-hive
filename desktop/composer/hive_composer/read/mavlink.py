"""A PX4 drone: its parameter file, the MAVLink messages of its companion code and other ground stations."""

import json
import math
import re

from hive_models.clean_copy import HIDDEN

from . import tree
from .code import File
from .items import Found, MavMessage
from .px4_metadata import TABLES

INT, FLOAT = 6, 9  # MAV_PARAM_TYPE_INT32 and REAL32, the two that PX4 has
SENDS = re.compile(r"\.mav\.(\w+?)_send\s*\(|\bmavlink_msg_(\w+?)_(?:pack|encode|send)(?:_chan)?\s*\(")
RECEIVES = re.compile(r"recv_match\s*\(\s*(?:type\s*=\s*)?\[?\s*['\"](\w+)['\"]|MAVLINK_MSG_ID_(\w+)")
COMMAND = re.compile(r"\bMAV_CMD_\w+")
ENDPOINT = re.compile(r"^[ \t]*\[(Udp|Tcp|Uart)Endpoint\b.*\]", re.MULTILINE)
HEARTBEAT = re.compile(r"\.heartbeat_(?:send|encode)\s*\(|\bmavlink_msg_heartbeat_((?:send|pack|encode)\w*)\s*\(")
TYPE_AT = {None: 0, "send": 1, "pack": 3, "pack_chan": 4, "pack_status": 4}  # which argument is the type; the other calls take a struct last
TYPE = re.compile(r"\bMAV_TYPE_(\w+)|^(\d+)$")
TYPE_SET = re.compile(r"(?<![=!<>])=\s*[\w.:]*\bMAV_TYPE_(\w+)")
NAMED = re.compile(r"\s*(\w+)\s*=(?!=)\s*|\s*\*\*")  # an argument with its name, in Python
# What mavgen writes: it defines the messages and sends none.
LIBRARY = re.compile(r"^static (?:inline \w+ mavlink_msg_|void mavlink_test_)\w+\(|^#define MAVLINK_MSG_ID_\w+ \d"
                     r"|^\s+def heartbeat_(?:send|encode)\(self, type\b[^,]*, autopilot\b", re.MULTILINE)
NAME_AND_NUMBER = re.compile(r"\s*[A-Z][A-Z0-9_]*(?:\s*,\s*|\s+)-?[\d.]+(?:[eE][-+]?\d+)?\s*(?:#.*)?")  # as ArduPilot keeps them
HARMLESS = "COM_ARM_AUTH_"  # whether PX4 asks another computer before it arms: no value of these lets the drone do more
GROUND_STATION = {"GCS", "6"}  # MAV_TYPE_GCS is 6


def metadata(version: str) -> dict:
    """The table of this firmware release, or {} when there is none. Another release's names and units are never used."""
    path = TABLES / f"v{version}.json"
    return json.loads(path.read_text("utf-8"))["parameters"] if path.is_file() else {}


def parameters(file: File, found: Found, version: str) -> None:
    """Every line: vehicle, component, name, value and type, split by tabs. A line that starts with # is a comment."""
    lines = [(number, line) for number, line in enumerate(file.lines, 1) if line.strip() and not line.startswith("#")]
    if other := _not_of_px4(file, lines):
        found.gaps.append(_gap(f"no_export{lines[0][0] if lines else 0}", "unreadable_source", file.name,
                               f"{file.name} is no parameter export of PX4: {other}", "nothing",
                               file.source(lines[0][0], kind="param_file") if lines else None))
        return
    table = metadata(version)
    release(version, found)
    _header(file, found, version)
    if _of_several(file, found):  # nobody can tell which lines are the ones of this drone, so none counts
        return
    bad = []
    for number, line in lines:
        where = file.source(number, kind="param_file")
        fields = line.split("\t")
        if HIDDEN in line:  # the secret filter took the value, and with it the type, or even the name
            name = fields[2] if len(fields) > 3 and HIDDEN not in fields[2] else ""
            text = (f"The secret filter hid the value of `{name}`, so Hive does not know it." if name else
                    f"The secret filter hid which setting stands in line {number} of {file.name}, so Hive does not know it.")
            found.gaps.append(_gap(f"param_hidden{number}", "unreadable_source", name or file.name, text,
                                   "nothing" if name.startswith(HARMLESS) else "all_motion", where))
            continue
        value = _value(fields[3], fields[4]) if len(fields) == 5 else None
        if value is None:
            bad.append(where)
            continue
        name, about = fields[2], table.get(fields[2])
        if about is None:  # no type and no unit are known, so it is no fact
            found.unsettled(name, f"PX4 does not list it for this release. The file sets it to {value}.", "", where)
            continue
        found.settings.append((name, value, "", where, ""))
        found.hints[name] = _hint(about)
    if bad:
        first = bad[0]["lines"][0]
        found.gaps.append(_gap(f"param_line{first}", "unreadable_source", file.name, f"{len(bad)} of the {len(lines)} lines of "
                               f"{file.name} are not five fields with a number. The first is line {first}.", "nothing", bad[0]))


def release(version: str, found: Found) -> None:
    """Says once that Hive does not know the parameters of this release."""
    if not metadata(version) and not any(gap["id"] == "px4_metadata" for gap in found.gaps):
        found.gaps.append(_gap("px4_metadata", "unreadable_source", "firmware_version",
                               f"Hive has no parameter table for PX4 {version or 'of an unknown version'}.", "all_motion"))


def _not_of_px4(file: File, lines: list[tuple[int, str]]) -> str:
    """Why the file is no export of PX4, or "". `lines` are the ones that hold a value."""
    stack = _said(file).get("Stack", ("", 0))[0]
    if stack and not stack.startswith("PX4"):
        return f"its first lines name {stack[:40]}, which Hive does not read."
    if not lines:
        return "it holds no value."
    if any(len(line.split("\t")) == 5 for _, line in lines):
        return ""
    alike = sum(bool(NAME_AND_NUMBER.fullmatch(line)) for _, line in lines)  # not all: a hidden value is no number
    more = " It looks like a parameter file of ArduPilot, which Hive does not read." if not stack and 2 * alike > len(lines) else ""
    return f"none of its {len(lines)} lines has five fields split by tabs.{more}"


def _of_several(file: File, found: Found) -> bool:
    """Whether the export holds lines of more than one vehicle or component, and then the gap that says so."""
    first: dict = {}  # (vehicle, component): the first line of that pair
    for number, line in enumerate(file.lines, 1):
        fields = line.split("\t")
        if len(fields) == 5 and not line.startswith("#"):
            first.setdefault((fields[0].strip(), fields[1].strip()), number)
    if len(first) < 2:
        return False
    one, other = list(first.values())[:2]
    found.gaps.append(_gap(f"px4_vehicles{other}", "unreadable_source", file.name,
                           f"{file.name} holds values of more than one vehicle or component, as lines {one} and {other} show. "
                           "None of its values is used: give a file with the lines of the flight controller only.", "all_motion",
                           file.source(other, kind="param_file")))
    return True


def _said(file: File) -> dict:
    """A ground station writes the firmware above the values, as `# Stack: PX4` and `# Version: 1.15.4`: word: (value, line)."""
    return {key.strip(): (value.strip(), number) for number, line in enumerate(file.lines, 1)
            if line.startswith("#") for key, colon, value in [line[1:].partition(":")] if colon}


def _header(file: File, found: Found, version: str) -> None:
    said = _said(file)
    if not said.get("Stack", ("",))[0].startswith("PX4") or not said.get("Version", ("",))[0]:
        return
    value, number = said["Version"]
    found.firmware.append((value, file.source(number, kind="param_file")))
    if version and value.split()[0] != version:
        found.gaps.append(_gap(f"px4_version{number}", "unreadable_source", "firmware_version",
                               f"The export says PX4 {value}, the intake says {version}.", "all_motion",
                               file.source(number, kind="param_file")))


def companion(file: File, package: str, found: Found) -> None:
    """MAVLink messages that code sends or waits for, by their names in the calls, and whose heartbeat it sends."""
    lines, beats = [_code(line) for line in file.lines], {}
    speaks = [number for number, code in enumerate(lines, 1) if any(word.search(code) for word in (HEARTBEAT, SENDS, RECEIVES))]
    if speaks and LIBRARY.search("\n".join(file.lines)):
        return
    built = {}  # line: the node that starts there, to see the build settings around it
    if speaks and not file.name.endswith(".py"):
        for node in tree.walk(tree.CPP.parse(file.data).root_node):
            if node.is_named and node.type != "translation_unit":
                built.setdefault(tree.line(node), node)
    for number in speaks:
        here = built.get(number)
        if here is not None and tree.dead(here):
            continue
        only_if = tree.condition(here) if here is not None and here.type != "if_statement" else ""
        only_if = only_if if only_if.startswith("#") else ""
        code, where = lines[number - 1], file.source(number)
        if beat := HEARTBEAT.search(code):
            beats.setdefault(_beats_as(beat[1], "\n".join([code[beat.end():], *lines[number:number + 9]]), lines), where)
        for match in SENDS.finditer(code):
            name = (match[1] or match[2]).upper()
            command = COMMAND.search(" ".join(file.lines[number - 1:number + 4]))
            found.messages.append(MavMessage(name, "publishes", command[0] if command and name.startswith("COMMAND")
                                             else "", package, where, only_if))
        for match in RECEIVES.finditer(code):
            found.messages.append(MavMessage((match[1] or match[2]).upper(), "subscribes", "", package, where, only_if))
    if where := beats.pop("GCS", None):
        text = f"{file.name.rpartition('/')[2]} sends heartbeats as a second ground station ({file.name} line {where['lines'][0]})."
        found.gaps.append(_gap(f"ground_station.{len(found.gaps) + 1}", "command_source", "other_command_source", text, "nothing", where))
    for written in filter(None, beats):
        found.unsettled(written, "It is the type in a heartbeat, and a ground station beside Hive would be a second sender.",
                        package, beats[written])


def _code(line: str) -> str:
    return line.split("//")[0].split("#")[0]


def _beats_as(call: str | None, rest: str, lines: list[str]) -> str:
    """"GCS" for a heartbeat that says it comes from a ground station, "" for another one, else what nobody can read."""
    given, depth = [""], 0
    for letter in rest:  # up to the end of the call
        depth += (letter in "([{") - (letter in ")]}")
        if depth < 0:
            break
        given = [*given, ""] if letter == "," and not depth else [*given[:-1], given[-1] + letter]
    at = TYPE_AT.get(call, -1)
    kind = given[at] if at < len(given) else ""
    if call is None and any(NAMED.match(one) for one in given[:at + 1]):
        kind = next((one[name.end():] for one in given if (name := NAMED.match(one)) and name[1] == "type"), "")
    kind = " ".join(kind.split())
    types = [name or number for name, number in TYPE.findall(kind)] or TYPE_SET.findall("\n".join(lines))
    return "GCS" if GROUND_STATION & set(types) else "" if types else kind[:80] or "heartbeat"


def ground_stations(file: File, found: Found) -> bool:
    """Every network endpoint of mavlink-router may be a second ground station; PX4 counts any heartbeat. A Uart endpoint
    is the cable to the flight controller. Whether the file has an endpoint at all."""
    text = "\n".join(file.lines)
    for match in ENDPOINT.finditer(text):
        if match[1] == "Uart":
            continue
        number = text.count("\n", 0, match.start()) + 1
        found.gaps.append(_gap(f"endpoint.{len(found.gaps) + 1}", "command_source", "other_command_source",
                               f"mavlink-router has another endpoint in {file.name} line {number}.", "nothing",
                               file.source(number, kind="deploy_config")))
    return ENDPOINT.search(text) is not None


def _value(text: str, kind: str) -> int | float | None:
    try:
        number = float(text)
        if int(kind) == INT:
            return int(number) if number.is_integer() else None
        return number if int(kind) == FLOAT and math.isfinite(number) else None
    except ValueError:
        return None


def _hint(about: dict) -> str:
    words = [about.get("short", "")]
    if "unit" in about:
        words.append(f"unit {about['unit']}")
    if "min" in about or "max" in about:
        words.append(f"range {about.get('min', '')} to {about.get('max', '')}")
    return ", ".join(word for word in words if word)[:300]


def _gap(ident: str, kind: str, about: str, text: str, blocks: str, source: dict | None = None) -> dict:
    gap = {"id": ident, "kind": kind, "about": about[:200], "text": text[:300], "blocks": blocks, "closed_by": "person"}
    return gap | ({"source": source} if source else {})
