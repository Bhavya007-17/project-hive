"""Which program names a package builds, and from which files. Read as text; nothing is configured or built."""

import posixpath
import re
import textwrap
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple

from . import tree
from .code import File
from .items import Found, LaunchNode

TOKEN = re.compile(r'#?\[(=*)\[.*?(?:\]\1\]|\Z)|#[^\n]*|"(?P<quoted>(?:\\.|[^"\\])*)"|[()]|[^\s()#"]+', re.DOTALL)
VARIABLE = re.compile(r"\$\{([^${}]+)\}")
BLOCKS = ("if", "foreach", "while", "function", "macro", "block")
MAKES = re.compile(r"(?:ament_auto_)?add_(?:executable|library)|target_sources")
# These only read the variables that they name. `_sets` says which ones another command may set.
READS = re.compile(rf"{MAKES.pattern}|target_\w+|set_target_properties|add_dependencies|ament_(?:target|export)_\w+|install|"
                   r"rclcpp_components_\w+|message|if|elseif|else|while|end\w+")
INCLUDE = re.compile(r'(?m)^[ \t]*#include[ \t]*[<"]([^>"]+)[>"]')
IMPORT = re.compile(r"(?m)^[ \t]*(?:from[ \t]+([\w.]+)[ \t]+import[ \t]+([\w, \t]+)|import[ \t]+([\w.]+))")
RUN = re.compile(r"""\bros2\s+run\s+(?:-\S+\s+(?:"[^"]*"\s+|'[^']*'\s+)?)*([^\s"'-][^\s"']*)\s+([^\s"'\\;&|)]+)""")
COMMENT = re.compile(r"(?:^|\s|<%)#|^\s*//")
ONLY_WORDS = re.compile(r"""\b(?:echo|printf|alias)\b(?:[^"';&|]|"[^"]*"|'[^']*')*(?:"[^"]*|'[^']*)?$""")  # up to the end of that command
LISTED = re.compile(r"""["']\s*,\s*["']""")  # Docker writes a command as a list of words, too
SHELL = re.compile(r"\$\([^)]*\)|\$\{[^}]*\}|\$[\w@*#]+|`[^`]*`|<%.*?%>|\{\{.*?\}\}")  # what only the shell or a template knows
CHOICE = re.compile(r"""<%=[^?%]*\?\s*(['"])(.*?)\1\s*:\s*(['"])(.*?)\3\s*%>""")  # a template that chooses between two plain texts
STARTS = (b"subprocess", b"os.system", b"Popen", b"popen", b"execv", b"system(", b"NodeOptions")  # how other code starts a program or a node
ENTRY = re.compile(r"^\s*([\w.-]+)\s*=\s*([\w.]+):\w+\s*$")


class Command(NamedTuple):
    name: str  # in small letters
    words: list[str]
    lines: tuple[int, int]
    inside: bool  # an if, a loop or a function decides whether it runs, and how often


@dataclass(eq=False)
class Target:
    """An executable or a library of a CMake file."""

    name: str
    files: list = field(default_factory=list)
    links: list = field(default_factory=list)
    unread: list = field(default_factory=list)  # words that stand for files which nobody can tell


def cmake(file: File, package: str, found: Found) -> None:
    """The programs of one CMake file. Where a name or a file is not settled, a gap says what is missing."""
    folder = file.name.rpartition("/")[0]
    commands, given = _filled(_commands(file.data.decode("utf-8", errors="replace")), package)
    targets: dict[str, Target] = {}
    automatic: list[str] = []
    programs = []  # names, target, source, and the file that stands for it when none of its own is known
    for command in commands:
        if not command.words or "IMPORTED" in command.words:
            continue
        name, (first, *rest), where = command.name, command.words, file.source(*command.lines)
        if name == "install" and first == "PROGRAMS":
            for word in rest[:rest.index("DESTINATION") if "DESTINATION" in rest else None]:
                programs.append(([word.rpartition("/")[2]], _made(Target(word), [word], folder), where, []))
        elif name == "target_link_libraries" or MAKES.fullmatch(name) and "ALIAS" in rest:
            targets.setdefault(first, Target(first)).links += rest
        elif MAKES.fullmatch(name):
            target = _made(targets.setdefault(first, Target(first)), [word for word in rest if "." in word or "$" in word], folder)
            if name.startswith("ament_auto"):
                _automatic(target, rest, automatic, name.endswith("library"))
            if name.endswith("executable"):
                programs.append(([first], target, where, []))
        elif name in ("rclcpp_components_register_node", "rclcpp_components_register_nodes"):
            target = targets.setdefault(first, Target(first))
            programs.append((_registered(name, rest), target, where, [_join(folder, "CMakeLists.txt")]))
    for names, target, where, instead in programs:
        files, unread = _whole(target, targets, given)
        unread = [one for one in names if "$" in one] + unread + ([] if files or unread else [target.name])
        for one in names:
            if "$" not in one and (files or instead):
                found.programs.append((package, one, tuple(files or instead), where))
        if unread and package:  # a program outside of every package is not listed at all
            text = (f"The program {' or '.join(names)}, or some of its files, is not known: {where['file']} does not settle "
                    f"{', '.join(dict.fromkeys(unread))}.")
            found.gaps.append({"id": f"program.{len(found.gaps) + 1}", "kind": "unreadable_source", "about": file.name[:200],
                               "text": text[:300], "blocks": "nothing", "closed_by": "person", "source": where})


def _made(target: Target, files: list[str], folder: str) -> Target:
    """The target with these files. A name with a variable in it can stand for several targets, so it keeps none of them."""
    if "$" in target.name:
        target.unread.append(target.name)
    else:
        target.files += [_join(folder, word) for word in files if "$" not in word]
        target.unread += [word for word in files if "$" in word]
    return target


def _automatic(target: Target, words: list[str], libraries: list[str], is_library: bool) -> None:
    """ament_auto_* takes every source file of a DIRECTORY, and links what ament_auto_add_library made before it."""
    target.unread += [f"DIRECTORY {name}" for word, name in zip(words, words[1:]) if word == "DIRECTORY"]
    target.links += [] if "NO_TARGET_LINK_LIBRARIES" in words else libraries
    if is_library:
        libraries.append(target.name)


def _registered(command: str, words: list[str]) -> list[str]:
    """What starts a component: the name of its own executable, and the plugin name that a launch file loads."""
    options = dict(zip(words, words[1:]))
    if command.endswith("node"):
        return [options[key] for key in ("EXECUTABLE", "PLUGIN") if key in options]
    return [word for word in words if word != "RESOURCE_INDEX" and word != options.get("RESOURCE_INDEX")]


def _whole(target: Target, targets: dict[str, Target], given: dict[str, set]) -> tuple[list[str], list[str]]:
    """The files of a target and of the libraries of this CMake file behind it, and what of them nobody can tell."""
    files, unread, todo, seen = [], [], [target], set()
    while todo:
        one = todo.pop()
        if one in seen:
            continue
        seen.add(one)
        files += one.files
        unread += one.unread
        for name in one.links:
            if name in targets:
                todo.append(targets[name])
            elif any(word in targets or "$" in word for variable in VARIABLE.findall(name) for word in given.get(variable, ())):
                unread.append(name)  # any other variable holds no library of this file
    return list(dict.fromkeys(files)), unread


def _commands(text: str) -> list[Command]:
    commands, name, words, depth, blocks = [], None, [], 0, 0
    for one in TOKEN.finditer(text):
        word = one[0]
        if word.startswith("#"):
            continue
        if word == "(":
            depth += 1
        elif word == ")":
            depth -= 1
            if depth == 0 and name:
                command, first = name[0].lower(), text.count("\n", 0, name.start()) + 1
                commands.append(Command(command, words, (first, first + text.count("\n", name.start(), one.end())), blocks > 0))
                blocks += (command in BLOCKS) - (command.removeprefix("end") in BLOCKS and command.startswith("end"))
            depth = max(depth, 0)
        elif depth == 0:
            name, words = one, []
        else:
            words.append(word if one["quoted"] is None else one["quoted"])
    return commands


def _filled(commands: list[Command], package: str) -> tuple[list[Command], dict[str, set]]:
    """The commands with each variable filled in that the file sets once, under no condition and before its use, and all
    words that the file ever puts into a variable."""
    times = Counter(name for command in commands for name in _sets(command))
    values = {"CMAKE_CURRENT_SOURCE_DIR": ".", "CMAKE_CURRENT_LIST_DIR": "."}
    if package and not times["PROJECT_NAME"]:
        values["PROJECT_NAME"] = package  # ament takes no other name for the project of a package
    filled, given = [], {}
    for command in commands:
        words = [part for word in command.words for part in _fill(word, values).split(";") if part]
        if words and not command.inside:
            plain = len(words) > 1 and "$" not in "".join(words) and not {"CACHE", "PARENT_SCOPE"} & set(words)
            if command.name == "set" and plain and times[command.words[0]] == 1:
                values[words[0]] = ";".join(words[1:])
            elif command.name == "project" and "$" not in words[0] and times["PROJECT_NAME"] == 1:
                values |= {"PROJECT_NAME": words[0], "PROJECT_SOURCE_DIR": "."}
        filled.append(command._replace(words=words))
        if command.name in ("set", "list", "foreach"):
            for name in _sets(filled[-1]):
                given.setdefault(name, set()).update(words)
    return filled, given


def _sets(command: Command) -> list[str]:
    """The names of the variables that a command may set."""
    name, words = command.name, command.words
    if READS.fullmatch(name) or not words:
        return []
    if name == "project":
        return [] if words[0] == "${PROJECT_NAME}" else ["PROJECT_NAME"]
    if name in ("function", "macro"):
        return words[1:]
    return words[:1] if name in ("set", "unset", "option", "foreach") else words


def _fill(word: str, values: dict[str, str]) -> str:
    while (new := VARIABLE.sub(lambda found: values.get(found[1], found[0]), word)) != word:
        word = new
    return word


def reach(found: Found, files: dict[str, File]) -> None:
    """Adds to each program the files of its package that it includes or imports, however far."""
    folders = {(one.input, one.name): one.folder for one in found.packages}
    for number, (package, name, listed, source) in enumerate(found.programs):
        folder = folders.get((source["input"], package), "")
        inside = [path for path, one in files.items() if one.input == source["input"]
                  and (not folder or path.startswith(folder + "/"))]
        done, todo = list(listed), list(listed)
        while todo:
            path = todo.pop()
            if path not in files:
                continue
            text = files[path].data.decode("utf-8", errors="replace")
            for wanted in _wanted(path, text):
                for other in inside:
                    if (other == wanted or other.endswith("/" + wanted)) and other not in done:
                        done.append(other)
                        todo.append(other)
        found.programs[number] = (package, name, tuple(done), source)


def _wanted(path: str, text: str) -> list[str]:
    """The endings of the file names that this file includes or imports."""
    if not path.endswith(".py"):
        return INCLUDE.findall(text)
    wanted = []
    here = path.rpartition("/")[0]
    for module, names, plain in IMPORT.findall(text):
        if plain:
            wanted.append(plain.replace(".", "/") + ".py")
            continue
        base = module.lstrip(".").replace(".", "/")
        if module.startswith("."):
            base = "/".join(part for part in (here, base) if part)
        wanted.append(f"{base}.py")
        wanted += [f"{base}/{one.strip()}.py" for one in names.split(",") if one.strip()]
    return wanted


class Included:
    """What a file of a folder includes or imports from the same folder, however far, the nearest first."""

    def __init__(self, folder: Path):
        self.folder, self.direct = folder, {}
        self.named: dict[str, list[str]] = {}  # the files with this last name
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                self.named.setdefault(path.name, []).append(path.relative_to(folder).as_posix())

    def of(self, name: str) -> list[str]:
        found = [name]
        for one in found:
            found += [other for other in self._directly(one) if other not in found]
        return found[1:]

    def _directly(self, name: str) -> list[str]:
        if name not in self.direct:
            found, folder = {}, posixpath.dirname(name)
            for wanted in _wanted(name, (self.folder / name).read_text("utf-8", "replace")):
                beside = posixpath.normpath(posixpath.join(folder, wanted))
                same = self.named.get(posixpath.basename(wanted), [])
                ends = [beside] if beside in same else [one for one in same if f"/{one}".endswith(f"/{wanted}")]
                shared = {one: len(posixpath.commonpath([f"/{one}", f"/{folder}"])) for one in ends}
                found |= {one: None for one in ends if shared[one] == max(shared.values())}
            self.direct[name] = list(found)
        return self.direct[name]


def by_command(files: list[tuple[File, str]], found: Found) -> list[dict]:
    """One gap for each input whose scripts start programs by `ros2 run`: Hive follows launch files only."""
    own, seen = {one.name for one in found.packages}, {}
    for file, kind in files:
        if kind not in ("deploy_config", "parameter", "other") or b"ros2" not in file.data:
            continue
        for number, line in enumerate(file.lines, 1):
            line = LISTED.sub(" ", line)
            for one in RUN.finditer(line):
                if not _only_said(line[:one.start()]):
                    seen.setdefault(file.input, {}).setdefault(one.groups(), file.source(number, kind="deploy_config"))
    gaps = []
    for input_id, programs in sorted(seen.items()):
        first = sorted(programs, key=lambda one: one[0] not in own)
        named = ", ".join(f"{package} {name} ({programs[package, name]['file']})" for package, name in first)
        start = f"{len(first)} programs start" if len(first) > 1 else "1 program starts"
        text = f"{start} by `ros2 run` and not from a launch file. Hive follows launch files only and does not count them as started: {named}"
        gaps.append({"id": f"{input_id}.by_command", "kind": "unreadable_source", "about": input_id, "blocks": "nothing", "closed_by": "person",
                     "text": textwrap.shorten(text, 300, placeholder=" ..."), "source": programs[first[0]]})
    return gaps


def given_by_command(files: list[tuple[File, str]], found: Found) -> list[LaunchNode]:
    """What commands in scripts, services and code give a program behind `--ros-args`. The package is "" where it is not clear."""
    own, given = [one.name for one in found.packages], []
    for file, kind in files:
        if b"--ros-args" not in file.data or kind in ("document", "binary") or kind in ("source", "launch") and not any(
                one in file.data for one in (*STARTS, b"ExecuteProcess", b"<executable")):
            continue
        text = file.data.decode("utf-8", errors="replace")
        for at in re.finditer(r"--ros-args\b", text):
            line = text.count("\n", 0, at.start()) + 1
            before = _one_line(text[max(at.start() - 400, 0):at.start()]).rpartition("\n")[2]
            if _only_said(before):
                continue
            before = re.split(r"[;&|]", before)[-1]
            after = CHOICE.sub(r"\2 \4", _one_line(text[at.start():at.start() + 2000]))
            after = re.split(r"[\n;|&]", after)[0]
            words = [word.strip("\"',[]()") for word in SHELL.sub("{env}", after).split()]
            runs = RUN.findall(before)
            named = [one for one in own if re.search(rf"\b{re.escape(one)}\b", before)]
            package = SHELL.sub("", runs[-1][0]) if runs else named[0] if len(named) == 1 else ""
            given.append(LaunchNode(package, "", "", "", (), (), "", file.source(line), file.name, arguments=tuple(words)))
    return given


def _only_said(before: str) -> bool:
    """Whether what follows is in a comment, or only words for the screen."""
    return bool(COMMENT.search(before) or ONLY_WORDS.search(before))


def _one_line(text: str) -> str:
    """A command over several lines, or as a list of words, on one line."""
    return LISTED.sub(" ", re.sub(r"\\\r?\n", " ", text))


def setup_py(file: File, package: str, found: Found) -> None:
    """entry_points={"console_scripts": ["drive = robot.drive:main"]}"""
    folder = file.name.rpartition("/")[0]
    for node in tree.walk(tree.PYTHON.parse(file.data).root_node):
        if node.type != "string_content" or not (match := ENTRY.match(tree.text(node))):
            continue
        path = _join(folder, match[2].replace(".", "/") + ".py")
        found.programs.append((package, match[1], (path,), file.source(tree.line(node))))


def _join(folder: str, name: str) -> str:
    return posixpath.normpath(posixpath.join(folder, name))
