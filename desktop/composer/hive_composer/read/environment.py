"""The ROS environment that a compose file, a Dockerfile, a systemd unit, an .env file or a start script sets.

A value that hangs on something, such as another variable or an `if` around it, is asked and never taken.
"""

import re
from collections.abc import Iterator

from .code import File
from .items import Found

# What each variable may hold. Anything else, such as ${X:-0} or a hidden value, is no value that stands here.
VALUES = {"ROS_DOMAIN_ID": r"\d{1,3}", "RMW_IMPLEMENTATION": r"\w+", "ROS_SECURITY_ENABLE": r"\w+",
          "ROS_SECURITY_STRATEGY": r"\w+", "ROS_AUTOMATIC_DISCOVERY_RANGE": r"\w+", "ROS_STATIC_PEERS": r"[\w.:;-]+"}
NAME = rf"(?<![\w$])(?P<default>\$\{{)?(?P<name>{'|'.join(VALUES)})"
GIVEN = r"""(?P<value>"[^"]*"|'[^']*'|[^\s"'`)}\]]*)"""
SET = re.compile(rf"{NAME}(?P<sign>:?=){GIVEN}")
SET_IN_YAML = re.compile(rf"""{NAME}(?P<sign>=|["']?\s*(?::\s+|:?$)){GIVEN}""")  # a name alone: Docker passes it on
DOCKER_ENV = re.compile(r"^(\s*ENV\s+\w+)\s+(?=\S)")  # the old form, ENV NAME value
COMMENT = re.compile(r"(^|\s)#.*|^\s*;.*")
QUOTED = re.compile(r"""'[^']*'|"[^"]*\"""")
PRINTS = re.compile(r"\s*(?:echo|printf|cat|grep)\b")
SETS = re.compile(r"\s*(?:$|(?:export|declare|typeset|env|exec|sudo|docker|podman|bash|sh|-e|--env)\b|\w+=)")  # what a script sets it with
KEPT = re.compile(r"\||>(?!>?\s*(?:&|/dev/))")  # a pipe or a file, so a text is not only printed
TESTED = re.compile(r"\|\||(?:\[|\btest\s).*&&")
HERE = re.compile(r"(?<!<)<<-?\s*[\"'\\]?(\w+)")  # the word that ends a here-document
BLOCK = re.compile(r"(?:^|[;&|{]|\b(?:then|do|else)\b)\s*(?:(?P<opens>if|case|for|while|until|select)|fi|esac|done)\b"
                   r"|(?P<body>^\s*\{|\)\s*\{)|(?:^|;)\s*\}")
SURE, ASKED, SILENT = "sure", "asked", "silent"


def read(file: File, package: str, found: Found) -> bool:
    """Whether the file says anything about one of these variables."""
    name, says = file.name.lower(), False
    docker, script = name.rpartition("/")[2].startswith("dockerfile"), name.endswith((".sh", ".bash")) or file.data.startswith(b"#!")
    pattern = SET_IN_YAML if name.endswith((".yaml", ".yml")) else SET
    for number, code, state in _docker(file) if docker else _shell(file):
        for one in pattern.finditer(code):
            before, value = code[:one.start()], _value(one, code)
            command = _command(before)
            if state == SILENT or value == "" or PRINTS.match(command) and not KEPT.search(code[one.start():]):
                continue
            hangs = (state == ASKED or one["default"] or _opened(before) > 0 or TESTED.search(before.rpartition(";")[2])
                     or script and not SETS.match(command))
            where, says = file.source(number, kind="deploy_config"), True
            if value is None or hangs:
                found.unsettled(one["name"], "This file sets it, and its value hangs on something else.", package, where)
            else:
                found.environment.append((one["name"], value, package, where))
    return says


def _docker(file: File) -> Iterator[tuple[int, str, str]]:
    """Only ENV and the start commands count: an ARG ends with the build, and what RUN leaves behind is not seen here."""
    word, goes_on = "", False
    for number, line in enumerate(file.lines, 1):
        code = "" if line.lstrip().startswith("#") else line
        if code.strip():
            word = word if goes_on else code.split()[0].upper()
            goes_on = code.rstrip().endswith("\\")
        yield number, DOCKER_ENV.sub(r"\1=", code), {"ARG": SILENT, "RUN": ASKED}.get(word, SURE)


def _shell(file: File) -> Iterator[tuple[int, str, str]]:
    """What stands in an if, a loop, a function or a text for another file may never be set."""
    depth, until, state = 0, "", SURE
    for number, line in enumerate(file.lines, 1):
        if until and line.strip() != until:
            yield number, COMMENT.sub("", line), state
            continue
        code, until = "" if until else COMMENT.sub("", line), ""
        yield number, code, ASKED if depth else SURE
        depth = max(0, depth + _opened(code))
        if here := HERE.search(code):
            until, state = here[1], SILENT if PRINTS.match(code) and not KEPT.search(code) else ASKED


def _opened(text: str) -> int:
    return sum(1 if one["opens"] or one["body"] else -1 for one in BLOCK.finditer(text))


def _command(before: str) -> str:
    """The command that a place on a line belongs to, also when the place stands in a quoted text of it."""
    before = re.split(r"[\"']", QUOTED.sub("", before))[0]
    return re.split(r"&&|\|\||;", before)[-1]


def _value(one: re.Match, code: str) -> str | None:
    """"" when the variable is set to nothing, None when the value does not stand here."""
    value, after = one["value"], code[one.end():one.end() + 1]
    if not value and not one["sign"].endswith("="):
        return None
    value = value[1:-1] if value[:1] in ("'", '"') else value.rstrip(";,&|")
    ends = not after or after in " \t;,&|)}]" or after in "\"'`" and code[:one.start()].count(after) % 2 == 1
    return value if value == "" or ends and re.fullmatch(VALUES[one["name"]], value) else None
