"""Video that runs beside ROS 2: GStreamer, RTSP, WebRTC and FFmpeg. Nothing is read from it, each place only becomes a gap."""

import re

from . import environment, tree
from .code import File
from .items import Found
from .mavlink import _gap

STARTS = {
    "GStreamer": re.compile(r"\bgst-launch\b|\bgst_parse_launch\w*\s*\(|\bGst\.parse_launch\w*\s*\(|\bCAP_GSTREAMER\b"
                            r"|\bgst_pipeline_new\s*\(|\bGst\.Pipeline\b[\w.]*\("),
    # an address: with a host behind it, or one that the code adds
    "RTSP": re.compile(r"(?i:\brtsps?://)(?:[^\s\"'`)\\,;]|[\"']\)?\s*(?:\+|<<))|\bgst_rtsp_server_new\s*\(|\bGstRtspServer\.RTSPServer\b[\w.]*\("),
    "WebRTC": re.compile(r"\bwebrtc(?:bin|sink|src)\b|PeerConnection>?\s*\("),
    "FFmpeg": re.compile(r"\bffmpeg[\"',\s].*\b(?:udp|rtp|srt|rtmps?|tcp)://"),
}
RTSP_KEY = re.compile(r"(?i)rtsps?_(?:url|uri|address)[\"']?\s*:\s*[\"']?[^\s\"'#]")  # in a YAML file, whatever the address looks like
SAID = re.compile(r"\b(?:raise|throw)\s|\bhelp\s*=|\blogg(?:er|ing)\b|get_logger\(|\bprint\(|\bf?printf\(|\bRCLCPP_[A-Z]|\bROS_[A-Z]+\(|\bstd::c(?:out|err)\b")
MANY = 10  # more places than this in one file are one gap
XML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)


def read(file: File, kind: str, found: Found) -> bool:
    """Whether any place of the file starts such a video."""
    whole, yaml = "\n".join(file.lines), file.name.lower().endswith((".yaml", ".yml"))
    if not any(pattern.search(whole) for pattern in STARTS.values()) and "ffmpeg" not in whole and not (yaml and RTSP_KEY.search(whole)):
        return False  # most files: nothing to parse a second time
    lines = _lines(file, kind)
    places = {number: names for number in range(1, len(lines) + 1) if (names := _names(lines, number - 1, yaml))}
    many = f", at {len(places)} places of this file" if len(places) > MANY else ""
    for number, names in list(places.items())[:1 if many else None]:
        found.gaps.append(_gap(f"video{len(found.gaps) + 1}", "unreadable_source", file.name,
                               f"Video that does not run over ROS 2 may start here ({' and '.join(names)}){many}. It is not read: only "
                               "a ROS 2 topic with pictures gets a stream card.", "nothing", file.source(number)))
    return bool(places)


def _names(lines: list[str], at: int, yaml: bool) -> list[str]:
    """What starts on this line. An address in an error text or a log starts nothing."""
    code = _whole_command(lines, at) if "ffmpeg" in lines[at] else lines[at]
    starts = {name: found for name, pattern in STARTS.items() if (found := pattern.search(code))}
    if "RTSP" in starts and SAID.search(code[:starts["RTSP"].start()]):
        del starts["RTSP"]
    return [name for name in STARTS if name in starts or name == "RTSP" and yaml and RTSP_KEY.search(code)]


def _whole_command(lines: list[str], at: int) -> str:
    """The line with those behind it that belong to its command: after a backslash, or the next ones of a list."""
    end = at + 1
    while end < len(lines) and lines[end - 1].rstrip().endswith(("\\", ",")):
        end += 1
    return " ".join(lines[at:end])


def _lines(file: File, kind: str) -> list[str]:
    """The lines without comments, and without what a script only prints."""
    name = file.name.lower()
    if name.endswith((".xml", ".launch")):
        return XML_COMMENT.sub(lambda one: "\n" * one[0].count("\n"), "\n".join(file.lines)).split("\n")
    if kind == "source" or name.endswith(".py"):
        return _code(file)
    lines = [environment.COMMENT.sub("", line) for line in file.lines]
    return ["" if environment.PRINTS.match(line) and not environment.KEPT.search(line) else line for line in lines]


def _code(file: File) -> list[str]:
    python = file.name.lower().endswith(".py") or file.data.startswith(b"#!")
    code = bytearray(file.data)
    for node in tree.walk((tree.PYTHON if python else tree.CPP).parse(file.data).root_node):
        docstring = node.type == "string" and node.parent.type == "expression_statement"
        off = node.parent is not None and node.parent.type == "preproc_if" and tree.dead(node)
        if node.type == "comment" or docstring or off:
            code[node.start_byte:node.end_byte] = re.sub(rb"[^\r\n]", b" ", code[node.start_byte:node.end_byte])
    return File(file.input, file.name, bytes(code)).lines
