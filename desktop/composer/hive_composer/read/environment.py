"""The ROS environment that a compose file, a Dockerfile, a systemd unit, an .env file or a start script sets.

A value that hangs on something, such as another variable, an `if` around it or a test in front of it, is asked and never taken.
"""

import re
from collections.abc import Iterator

import yaml

from .code import File
from .items import Found

# What each variable may hold. Anything else, such as ${X:-0} or a hidden value, is no value that stands here.
# ROS 2 takes the domains 0 to 232, and reads 042 as an octal number.
VALUES = {"ROS_DOMAIN_ID": r"\d|[1-9]\d|1\d\d|2[0-2]\d|23[0-2]", "RMW_IMPLEMENTATION": r"\w+", "ROS_SECURITY_ENABLE": r"\w+",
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
CARRIES = re.compile(r"\s*(?:(?:CMD|ENTRYPOINT|[\w-]+:)\s+)?(?:(?:source|\.|cd|export|set|echo|mkdir)\s|\w+=\S*\s*$)")  # `x && ` decides nothing for these
LEAVES = re.compile(r"(?:^|;)\s*(?:exit|return)\b")
UNSET = re.compile(r"\bunset\b([^;&|]*)")
STAGE = re.compile(r"\s*FROM\s+(?:--\S+\s+)*(\S+)(?:\s+AS\s+(\S+))?", re.IGNORECASE)
EXAMPLE = re.compile(r"(?:^|[._-])(?:example|sample|template|dist)(?:[._-]|$)")  # a person copies it and fills it in
GIVES = ("environment", "command", "entrypoint")  # what a container of a compose file runs with
HERE = re.compile(r"(?<!<)<<-?\s*[\"'\\]?(\w+)")  # the word that ends a here-document
BLOCK = re.compile(r"(?:^|[;&|{]|\b(?:then|do|else)\b)\s*(?:(?P<opens>if|case|for|while|until|select)|fi|esac|done)\b"
                   r"|(?P<body>^\s*\{|(?:\)|&&|\|\|)\s*\{|\bfunction\s+\S+\s*\{)|(?:^|;)\s*\}")
SURE, ASKED, SILENT = "sure", "asked", "silent"


def read(file: File, package: str, found: Found) -> bool:
    """Whether the file says anything about one of these variables."""
    if not any(one.encode() in file.data for one in VALUES):
        return False
    name, says, lead = file.name.lower(), False, ""
    docker, script = name.rpartition("/")[2].startswith("dockerfile"), name.endswith((".sh", ".bash")) or file.data.startswith(b"#!")
    compose = name.endswith((".yaml", ".yml"))
    given, unset = _given(file) if compose else [], _unset(file) if script else {}
    for number, code, state in _docker(file) if docker else _shell(file):
        for one in (SET_IN_YAML if compose else SET).finditer(code):
            before, value = code[:one.start()], _value(one, code)
            command = _command(lead + before)
            if state == SILENT or value == "" or PRINTS.match(command) and not KEPT.search(code[one.start():]):
                continue
            place = (number - 1, one.start("name"))
            hangs = (state == ASKED or one["default"] or _opened(before) > 0 or _tested(lead + before)
                     or script and not SETS.match(command) or number < unset.get(one["name"], 0)
                     or compose and not any(start <= place < end for start, end in given) or EXAMPLE.search(name.rpartition("/")[2]))
            says = True
            told(found, one["name"], None if hangs else value, package, file.source(number, kind="deploy_config"))
        if code.strip():  # a comment may stand between `test &&` and what hangs on it
            lead = lead + code.rstrip().rstrip("\\") + " " if _goes_on(code) else ""
    return says


def told(found: Found, name: str, value: str | None, package: str, where: dict) -> None:
    """A fact, or a question for a value that is not sure, None, or that this variable cannot hold."""
    if value is None or not re.fullmatch(VALUES[name], value):
        found.unsettled(name, "This file sets it, and its value hangs on something else.", package, where)
    else:
        found.environment.append((name, value, package, where))


def _goes_on(code: str) -> bool:
    return code.rstrip().endswith(("\\", "&&", "||"))


def _given(file: File) -> list[tuple[tuple[int, int], tuple[int, int]]]:
    """The places (line, column) of a compose file with what a container surely gets. One with a profile starts only on request."""
    try:
        todo = [(yaml.compose("\n".join(file.lines), Loader=yaml.SafeLoader), False)]
    except (yaml.YAMLError, ValueError, RecursionError):
        return []
    places, seen = [], set()
    while todo:
        node, sure = todo.pop()
        if node is None or (id(node), sure) in seen:  # an alias is the same node
            continue
        seen.add((id(node), sure))
        if sure:
            places.append(((node.start_mark.line, node.start_mark.column), (node.end_mark.line, node.end_mark.column)))
        if isinstance(node, yaml.SequenceNode):
            todo += [(one, sure) for one in node.value]
        elif isinstance(node, yaml.MappingNode) and not any(key.value == "profiles" for key, _ in node.value):
            todo += [(value, sure or key.value in GIVES) for key, value in node.value]
    return places


def _unset(file: File) -> dict[str, int]:
    """The last line on which a script takes each variable away."""
    return {name: number for number, line in enumerate(file.lines, 1)
            for one in UNSET.finditer(QUOTED.sub("", COMMENT.sub("", line))) for name in one[1].split()}


def _docker(file: File) -> Iterator[tuple[int, str, str]]:
    """Only ENV and the start commands count: an ARG ends with the build, and what RUN leaves behind is not seen here."""
    word, goes_on, kept = "", False, _last_stage(file)
    for number, line in enumerate(file.lines, 1):
        code = "" if line.lstrip().startswith("#") else line
        if code.strip():
            word = word if goes_on else code.split()[0].upper()
            goes_on = code.rstrip().endswith("\\")
        state = {"ARG": SILENT, "RUN": ASKED}.get(word, SURE if number in kept else ASKED)
        yield number, DOCKER_ENV.sub(r"\1=", code), state


def _last_stage(file: File) -> set[int]:
    """The lines of the last stage and of those that it builds on: nothing of another stage is in the image."""
    stages = [(number, found) for number, line in enumerate(file.lines, 1) if (found := STAGE.match(line))]
    lines, ends, wanted = set(), len(file.lines) + 1, None
    for number, found in reversed(stages):
        if wanted is None or (found[2] or "").lower() == wanted:
            lines |= set(range(number, ends))
            wanted = found[1].lower()
        ends = number
    return lines


def _shell(file: File) -> Iterator[tuple[int, str, str]]:
    """What stands in an if, a loop, a function or a text for another file, or behind an exit, may never be set."""
    depth, until, state, left, goes_on = 0, "", SURE, False, False
    for number, line in enumerate(file.lines, 1):
        if until and line.strip() != until:
            yield number, COMMENT.sub("", line), state
            continue
        code, until = "" if until else COMMENT.sub("", line), ""
        yield number, code, ASKED if depth or left else SURE
        leaves = LEAVES.search(QUOTED.sub("", code))
        left = left or bool(leaves) and not depth and not goes_on and not _opened(QUOTED.sub("", code)[:leaves.start()])
        depth, goes_on = max(0, depth + _opened(code)), _goes_on(code)
        if here := HERE.search(code):
            until, state = here[1], SILENT if PRINTS.match(code) and not KEPT.search(code) else ASKED


def _opened(text: str) -> int:
    return sum(1 if one["opens"] or one["body"] else -1 for one in BLOCK.finditer(QUOTED.sub("", text)))


def _tested(before: str) -> bool:
    """Whether a command in front of it on the line decides if it runs: `grep -q sim file && `, or any `||`."""
    for piece in re.split(r"[\"']", QUOTED.sub("", before)):  # the line, and the text in a quote that is still open
        first = piece.rpartition(";")[2].split("&&")[:-1]
        if "||" in piece.rpartition(";")[2] or not all(CARRIES.match(one) for one in first):
            return True
    return False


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
