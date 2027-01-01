"""Reads every file of the clean copy into one set of findings. The same files give the same findings."""

from pathlib import Path

from . import cpp, environment, helpers, launch, mavlink, params, programs, python, speeds, switches, video, xmlfiles
from .code import File
from .intake import SHAPES, Intake
from .items import Found
from .redact import Cleaned

EXAMPLES = {"example", "examples"}
NOT_BUILT = {"COLCON_IGNORE", "AMENT_IGNORE", "CATKIN_IGNORE"}  # colcon leaves out the folder that holds one
SKIPPED = {"test", "tests", "doc", "docs"} | EXAMPLES  # what a robot does not run
INTERFACES = (".msg", ".srv", ".action")
NOT_READ = {  # why a file reached no parser, as the sentence that counts them
    "not_built": "in a package that colcon does not build (COLCON_IGNORE or such a file)",
    "interface": "message, service and action definitions",
    "skipped": "in test, doc or hidden folders",
    "example": "in example folders that no installed program uses",
    "mesh": "3-D shapes of parts, which decide nothing here",
    "gone": "left out of the clean copy by the secret filter",
    "deployment": "deployment files and scripts in which no ROS environment, mavlink-router endpoint or video was found",
    "srdf": "MoveIt files that name the arm groups and the end effectors, which no fact can carry (SRDF)",
    "other": "of a kind that no parser reads, such as pictures and documents",
}
SRDF = (".srdf", ".srdf.xacro")
CPP_ENDS = (".c", ".cc", ".cpp", ".cxx", ".h", ".hh", ".hpp", ".hxx", ".ipp", ".tpp", ".ino")


def read(taken: Intake, cleaned: Cleaned, firmware: str = "") -> Found:
    """Every file of every input once, sorted by name, from the clean copy."""
    files = {}
    for one in taken.taken:
        for name, about in one.files.items():
            files.setdefault((cleaned.folders[one.id], name), (one.id, about["kind"]))
    return read_files([(input_id, folder, name, kind) for (folder, name), (input_id, kind) in sorted(
        files.items(), key=lambda entry: (entry[1][0], entry[0][1]))], firmware=firmware)


def read_folder(folder: Path, input_id: str = "code1", under: str = "") -> Found:
    """For a folder that is already clean, such as a tiny test folder. `under` limits it to one part of the repository."""
    from .intake import kind_of

    paths = sorted(path for path in folder.rglob("*") if path.is_file() and ".git" not in path.parts)
    named = [(path.relative_to(folder).as_posix(), path) for path in paths]
    return read_files([(input_id, folder, name, kind_of(name, path.read_bytes()))
                       for name, path in named if name.startswith(under) or name.endswith("package.xml")
                       or path.name in NOT_BUILT], under)


def read_files(listed: list[tuple[str, Path, str, str]], under: str = "", firmware: str = "") -> Found:
    found = Found()
    files = []
    ignored = [(input_id, name.rpartition("/")[0]) for input_id, _, name, _ in listed
               if name.rpartition("/")[2] in NOT_BUILT]
    unread: dict = {}  # (input, why): names. An empty name is one that must not be told
    for input_id, folder, name, kind in listed:
        path = folder / name
        not_built = any(input_id == one and (not top or name.startswith(top + "/")) for one, top in ignored)
        if not not_built and path.is_file() and not _skipped(name, SKIPPED - EXAMPLES):
            files.append((File(input_id, name, path.read_bytes()), kind))
        elif kind != "binary":  # intake counts the binary files in a sentence of its own
            why = ("mesh" if name.lower().endswith(SHAPES) else "gone" if not path.is_file()
                   else "not_built" if not_built else "skipped")
            _count(unread, input_id, why, name if path.is_file() else "")
    used = _without_unused_examples(files)
    kept = {id(file) for file, _ in used}
    for file, kind in files:
        if kind != "binary" and id(file) not in kept:
            _count(unread, file.input, "example", file.name)
    files = used
    for file, _ in files:
        if file.name.rpartition("/")[2] == "package.xml" and (package := xmlfiles.package_xml(file, found)):
            found.packages.append(package)
    folders = {(one.input, one.folder): one.name for one in found.packages}
    fixed = _constants(files, folders)
    beside: dict = {}  # (input, package, whether it is Python): the code of a package
    for file, kind in files:
        if kind == "source":
            beside.setdefault((file.input, _package_of(file, folders), python.is_python(file)), []).append(file)
    made = helpers.Helpers([(file, _package_of(file, folders)) for file, kind in files
                            if kind == "source" and file.name.lower().endswith(CPP_ENDS)], fixed)
    for file, kind in files:
        if under and not file.name.startswith(under):
            continue
        package = _package_of(file, folders)
        read = _one(file, kind, package, found, firmware, made.constants((file.input, file.name)),
                    beside.get((file.input, package, python.is_python(file)), []), made)
        if not read and kind != "binary" and file.name.rpartition("/")[2] != "package.xml":
            why = ("deployment" if kind == "deploy_config" else "srdf" if file.name.lower().endswith(SRDF)
                   else "mesh" if file.name.lower().endswith(SHAPES) else "other")
            _count(unread, file.input, why, file.name)
    found.for_all += switches.given(files)
    found.commands += programs.given_by_command(files, found)
    found.gaps += _not_read(unread) + programs.by_command(files, found)
    if firmware:  # also where no file of parameters was given
        mavlink.release(firmware, found)
    programs.reach(found, {file.name: file for file, _ in files})
    speeds.read(files, found)
    found.packages = [one for one in found.packages if not under or (one.folder + "/").startswith(under)]
    return found


def _count(unread: dict, input_id: str, why: str, name: str) -> None:
    """A message file or a package that is not built can matter for a fact, so each of the two has its own sentence."""
    why = "interface" if name.lower().endswith(INTERFACES) and why != "not_built" else why
    unread.setdefault((input_id, why), []).append(name)


def _not_read(unread: dict) -> list[dict]:
    """No file is passed over without a word: one gap for each reason, with the number of files and one of them."""
    gaps = []
    for (input_id, why), names in sorted(unread.items()):
        example = min(filter(None, names), default="")
        text = f"Files not read, {NOT_READ[why]}: {len(names)}{f', such as {example}' if example else ''}."
        gaps.append({"id": f"{input_id}.not_read_{why}", "kind": "unreadable_source", "about": input_id,
                     "text": text[:300], "blocks": "nothing", "closed_by": "person"})
    return gaps


def _constants(files: list, folders: dict) -> dict:
    """For each package the C++ constants that have one value everywhere in it, and whose name means nothing else there:
    (value, source) of each place where one stands."""
    seen: dict = {}
    used: dict = {}
    code = [(file, (file.input, _package_of(file, folders))) for file, kind in files
            if kind == "source" and file.name.lower().endswith(CPP_ENDS)]
    for file, package in code:
        used.setdefault(package, set()).update(cpp.used(file))
    for file, package in code:
        names = seen.setdefault(package, {})
        for name, value, source in cpp.constants(file, used[package]):
            names.setdefault(name, {}).setdefault((type(value), value), []).append((value, source))
    return {key: {name: places for name, values in names.items() if len(values) == 1 and (places := next(iter(values.values())))[0][0] is not None}
            for key, names in seen.items()}


def _one(file: File, kind: str, package: str, found: Found, firmware: str, fixed: dict, beside: list,
         made: helpers.Helpers) -> bool:
    """Whether any parser took the file."""
    name = file.name.lower()
    last = name.rpartition("/")[2]
    if last == "cmakelists.txt":
        programs.cmake(file, package, found)
    elif last == "setup.py":
        programs.setup_py(file, package, found)
    if name.endswith((".params", ".parm")):
        mavlink.parameters(file, found, firmware)
        return True
    shows = kind in ("source", "launch", "deploy_config", "parameter") and video.read(file, kind, found)
    if kind == "source":
        mavlink.companion(file, package, found)
    elif kind == "deploy_config":
        routes = mavlink.ground_stations(file, found)
        return environment.read(file, package, found) or routes or shows
    if kind == "source" and python.is_python(file):
        python.read(file, package, found, beside)
    elif kind == "source" and name.endswith(CPP_ENDS):
        cpp.read(file, package, found, fixed, beside, made)
    elif kind == "launch":
        launch.read(file, package, found)
        if name.endswith(".py"):
            python.read(file, package, found)
    elif name.endswith(SRDF):
        return False  # its root is <robot> too, but its links only name those of the body
    elif kind == "urdf" or name.endswith(".xml") and name.rpartition("/")[2] != "package.xml" and b"<robot" in file.data:
        xmlfiles.urdf(file, found, package)
    elif kind == "parameter" and name.endswith((".yaml", ".yml")) and _is_parameters(file):
        params.read(file, found, package)
    else:
        return last in ("cmakelists.txt", "setup.py") or kind == "source" or shows
    return True


def _is_parameters(file: File) -> bool:
    folders = file.name.lower().split("/")[:-1]
    return b"ros__parameters" in file.data or any(part in ("config", "params", "param", "parameters") for part in folders)


def _skipped(name: str, folders: set) -> bool:
    parts = name.split("/")
    return any(part in folders or part.startswith(".") for part in parts[:-1])


def _without_unused_examples(files: list) -> list:
    """An example folder is read only when the package installs a program from it, as px4_ros_com does."""
    built, found = Found(), Found()
    packages = [xmlfiles.package_xml(file, built) for file, _ in files if file.name.rpartition("/")[2] == "package.xml"]
    folders = {(one.input, one.folder): one.name for one in packages if one}
    for file, _ in files:
        last = file.name.rpartition("/")[2].lower()
        if not _skipped(file.name, EXAMPLES):
            if last == "cmakelists.txt":
                programs.cmake(file, _package_of(file, folders), found)
            elif last == "setup.py":
                programs.setup_py(file, _package_of(file, folders), found)
    used = [(source["input"], path) for _, _, listed, source in found.programs for path in listed]

    def wanted(file: File) -> bool:
        parts = file.name.split("/")
        for end, part in enumerate(parts[:-1], 1):
            if part in EXAMPLES:
                under = "/".join(parts[:end]) + "/"
                return any(input_id == file.input and path.startswith(under) for input_id, path in used)
        return True

    return [(file, kind) for file, kind in files if wanted(file)]


def _package_of(file: File, folders: dict) -> str:
    """The name of the closest folder above the file that has a package.xml."""
    parts = file.name.split("/")[:-1]
    for end in range(len(parts), -1, -1):
        if name := folders.get((file.input, "/".join(parts[:end]))):
            return name
    return ""
