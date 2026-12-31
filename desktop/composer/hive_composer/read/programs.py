"""Which program names a package builds, and from which files. Read as text; nothing is configured or built."""

import re

from . import tree
from .code import File
from .items import Found

COMMAND = re.compile(r"(?m)^[ \t]*(add_executable|install|rclcpp_components_register_nodes?)[ \t]*\(([^)]*)\)", re.IGNORECASE)
ENTRY = re.compile(r"^\s*([\w.-]+)\s*=\s*([\w.]+):\w+\s*$")


def cmake(file: File, package: str, found: Found) -> None:
    text = file.data.decode("utf-8", errors="replace")
    folder = file.name.rpartition("/")[0]
    for match in COMMAND.finditer(text):
        words = [word.strip('"') for word in re.sub(r"#.*", "", match[2]).split()]
        words = [word.replace("${PROJECT_NAME}", package) for word in words]
        first = text.count("\n", 0, match.start()) + 1
        where = file.source(first, first + match[0].count("\n"))
        command = match[1].lower()
        if command == "add_executable" and words and "$" not in words[0]:
            files = [_join(folder, word) for word in words[1:] if "$" not in word and "." in word]
            if files:
                found.programs.append((package, words[0], tuple(files), where))
        elif command == "install" and words[:1] == ["PROGRAMS"]:
            for word in words[1:]:
                if word == "DESTINATION":
                    break
                if "$" not in word:
                    found.programs.append((package, word.rpartition("/")[2], (_join(folder, word),), where))
        elif command.startswith("rclcpp_components") and "EXECUTABLE" in words[:-1]:
            name = words[words.index("EXECUTABLE") + 1]
            if "$" not in name:
                found.programs.append((package, name, (_join(folder, "CMakeLists.txt"),), where))


def setup_py(file: File, package: str, found: Found) -> None:
    """entry_points={"console_scripts": ["drive = robot.drive:main"]}"""
    folder = file.name.rpartition("/")[0]
    for node in tree.walk(tree.PYTHON.parse(file.data).root_node):
        if node.type != "string_content" or not (match := ENTRY.match(tree.text(node))):
            continue
        path = _join(folder, match[2].replace(".", "/") + ".py")
        found.programs.append((package, match[1], (path,), file.source(tree.line(node))))


def _join(folder: str, name: str) -> str:
    return f"{folder}/{name}" if folder else name
