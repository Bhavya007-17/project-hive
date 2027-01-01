"""A PX4 drone: its parameter file, the MAVLink messages of its companion code and other ground stations."""

import json
import math
import re

from . import tree
from .code import File
from .items import Found, MavMessage
from .px4_metadata import TABLES

INT, FLOAT = 6, 9  # MAV_PARAM_TYPE_INT32 and REAL32, the two that PX4 has
SENDS = re.compile(r"\.mav\.(\w+?)_send\s*\(|\bmavlink_msg_(\w+?)_(?:pack|encode|send)(?:_chan)?\s*\(")
RECEIVES = re.compile(r"recv_match\s*\(\s*(?:type\s*=\s*)?\[?\s*['\"](\w+)['\"]|MAVLINK_MSG_ID_(\w+)")
COMMAND = re.compile(r"\bMAV_CMD_\w+")
ENDPOINT = re.compile(r"^\s*\[(?:Udp|Tcp|Uart)Endpoint\b.*\]", re.MULTILINE)


def metadata(version: str) -> dict:
    """The table of this firmware release, or {} when there is none. Another release's names and units are never used."""
    path = TABLES / f"v{version}.json"
    return json.loads(path.read_text("utf-8"))["parameters"] if path.is_file() else {}


def parameters(file: File, found: Found, version: str) -> None:
    """Every line: vehicle, component, name, value and type, split by tabs. A line that starts with # is a comment."""
    table = metadata(version)
    if not table:
        found.gaps.append(_gap(f"px4_metadata.{len(found.gaps) + 1}", "unreadable_source", "firmware_version",
                               f"Hive has no parameter table for PX4 {version or 'of an unknown version'}.", "all_motion"))
    _header(file, found, version)
    if _of_several(file, found):  # nobody can tell which lines are the ones of this drone, so none counts
        return
    for number, line in enumerate(file.lines, 1):
        if not line.strip() or line.startswith("#"):
            continue
        where = file.source(number, kind="param_file")
        fields = line.split("\t")
        value = _value(fields[3], fields[4]) if len(fields) == 5 else None
        if value is None:
            found.gaps.append(_gap(f"param_line{number}", "unreadable_source", file.name,
                                   f"Line {number} of {file.name} is not five fields with a number.", "nothing", where))
            continue
        name, about = fields[2], table.get(fields[2])
        if about is None:  # no type and no unit are known, so it is no fact
            found.unsettled(name, f"PX4 does not list it for this release. The file sets it to {value}.", "", where)
            continue
        found.settings.append((name, value, "", where, ""))
        found.hints[name] = _hint(about)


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


def _header(file: File, found: Found, version: str) -> None:
    """A ground station writes the firmware above the values, as `# Stack: PX4` and `# Version: 1.15.4`."""
    said = {key.strip(): (value.strip(), number) for number, line in enumerate(file.lines, 1)
            if line.startswith("#") for key, colon, value in [line[1:].partition(":")] if colon}
    if not said.get("Stack", ("",))[0].startswith("PX4") or not said.get("Version", ("",))[0]:
        return
    value, number = said["Version"]
    found.firmware.append((value, file.source(number, kind="param_file")))
    if version and value.split()[0] != version:
        found.gaps.append(_gap(f"px4_version{number}", "unreadable_source", "firmware_version",
                               f"The export says PX4 {value}, the intake says {version}.", "all_motion",
                               file.source(number, kind="param_file")))


def companion(file: File, package: str, found: Found) -> None:
    """MAVLink messages that code sends or waits for, by their names in the calls."""
    built = {}  # line: the node that starts there, to see the build settings around it
    if not file.name.endswith(".py"):
        for node in tree.walk(tree.CPP.parse(file.data).root_node):
            if node.is_named and node.type != "translation_unit":
                built.setdefault(tree.line(node), node)
    for number, line in enumerate(file.lines, 1):
        here = built.get(number)
        if here is not None and tree.dead(here):
            continue
        only_if = tree.condition(here) if here is not None and here.type != "if_statement" else ""
        only_if = only_if if only_if.startswith("#") else ""
        code = line.split("//")[0].split("#")[0] if not line.lstrip().startswith("#") else ""
        where = file.source(number)
        for match in SENDS.finditer(code):
            name = (match[1] or match[2]).upper()
            command = COMMAND.search(" ".join(file.lines[number - 1:number + 4]))
            found.messages.append(MavMessage(name, "publishes", command[0] if command and name.startswith("COMMAND")
                                             else "", package, where, only_if))
        for match in RECEIVES.finditer(code):
            found.messages.append(MavMessage((match[1] or match[2]).upper(), "subscribes", "", package, where, only_if))


def ground_stations(file: File, found: Found) -> bool:
    """Every endpoint of mavlink-router may be a second ground station; PX4 counts any heartbeat. Whether there is one."""
    text = "\n".join(file.lines)
    for match in ENDPOINT.finditer(text):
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
