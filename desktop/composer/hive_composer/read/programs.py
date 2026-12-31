"""Which program names a package builds, and from which files. Read as text; nothing is configured or built."""

import re

from . import tree
from .code import File
from .items import Found

COMMAND = re.compile(r"(?m)^[ \t]*(add_executable|add_library|ament_target_dependencies|target_link_libraries|install|"
                     r"rclcpp_components_register_nodes?)[ \t]*\(([^)]*)\)", re.IGNORECASE)
INCLUDE = re.compile(r'(?m)^[ \t]*#include[ \t]*[<"]([^>"]+)[>"]')
IMPORT = re.compile(r"(?m)^[ \t]*(?:from[ \t]+([\w.]+)[ \t]+import[ \t]+([\w, \t]+)|import[ \t]+([\w.]+))")
ENTRY = re.compile(r"^\s*([\w.-]+)\s*=\s*([\w.]+):\w+\s*$")


def cmake(file: File, package: str, found: Found) -> None:
    text = file.data.decode("utf-8", errors="replace")
    folder = file.name.rpartition("/")[0]
    programs, libraries, links = [], {}, {}
    for match in COMMAND.finditer(text):
        words = [word.strip('"') for word in re.sub(r"#.*", "", match[2]).split()]
        words = [word.replace("${PROJECT_NAME}", package) for word in words]
        first = text.count("\n", 0, match.start()) + 1
        where = file.source(first, first + match[0].count("\n"))
        command = match[1].lower()
        if command in ("add_executable", "add_library") and words and "$" not in words[0]:
            files = [_join(folder, word) for word in words[1:] if "$" not in word and "." in word]
            if command == "add_library":
                libraries[words[0]] = files
            elif files:
                programs.append((words[0], files, where, words[0]))
        elif command == "target_link_libraries" and words:
            links.setdefault(words[0], []).extend(words[1:])
        elif command == "install" and words[:1] == ["PROGRAMS"]:
            for word in words[1:]:
                if word == "DESTINATION":
                    break
                if "$" not in word:
                    programs.append((word.rpartition("/")[2], [_join(folder, word)], where, ""))
        elif command.startswith("rclcpp_components") and "EXECUTABLE" in words[:-1]:
            name = words[words.index("EXECUTABLE") + 1]
            if "$" not in name:
                programs.append((name, libraries.get(words[0]) or [_join(folder, "CMakeLists.txt")], where, words[0]))
    for name, files, where, target in programs:
        found.programs.append((package, name, tuple(dict.fromkeys(files + _linked(target, links, libraries))), where))


def _linked(target: str, links: dict, libraries: dict) -> list[str]:
    """The sources of the libraries of this package that the target links, and of theirs."""
    files, todo, seen = [], list(links.get(target, [])), set()
    while todo:
        library = todo.pop()
        if library in libraries and library not in seen:
            seen.add(library)
            files += libraries[library]
            todo += links.get(library, [])
    return files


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
