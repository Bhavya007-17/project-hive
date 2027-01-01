"""Video that runs beside ROS 2: GStreamer, RTSP and WebRTC. Nothing is read from it, each place only becomes a gap."""

import re

from . import environment, tree
from .code import File
from .items import Found
from .mavlink import _gap

STARTS = {
    "GStreamer": re.compile(r"\bgst-launch\b|\bgst_parse_launch\w*\s*\(|\bGst\.parse_launch\w*\s*\(|\bCAP_GSTREAMER\b"
                            r"|\bgst_pipeline_new\s*\(|\bGst\.Pipeline\b[\w.]*\("),
    "RTSP": re.compile(r"\brtsps?://|\bgst_rtsp_server_new\s*\(|\bGstRtspServer\.RTSPServer\b[\w.]*\("),
    "WebRTC": re.compile(r"\bwebrtc(?:bin|sink|src)\b|PeerConnection>?\s*\("),
}
XML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)


def read(file: File, kind: str, found: Found) -> bool:
    """Whether any place of the file starts such a video."""
    says, whole = False, "\n".join(file.lines)
    if not any(pattern.search(whole) for pattern in STARTS.values()):
        return False  # most files: nothing to parse a second time
    for number, code in enumerate(_lines(file, kind), 1):
        if names := [name for name, pattern in STARTS.items() if pattern.search(code)]:
            says = True
            found.gaps.append(_gap(f"video{len(found.gaps) + 1}", "unreadable_source", file.name,
                                   f"Video that does not run over ROS 2 may start here ({' and '.join(names)}). It is not read: only "
                                   "a ROS 2 topic with pictures gets a stream card.", "nothing", file.source(number)))
    return says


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
