"""The files that the sandbox expanded for the chosen setup, added to the findings from the plain code.

A job of the sandbox gives back text files: `result.json`, and a robot's body or parameter files. Robot code could have
written any of them, so each goes through the secret filter and is read as data. The expanded body and the walked launch
file say how the robot really runs, so they take the place of what the plain code says about the same things.
"""

import json
import re
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path

from . import launch, params, redact, safety, xmlfiles
from .code import File
from .intake import Intake, Taken, _files, _tree_hash
from .items import Found, LaunchNode

BODY_FILES = (".urdf", ".xacro", ".srdf", ".sdf")
RESULT = "result.json"
PUT_INTO_GAZEBO = (("ros_gz_sim", "create"), ("ros_ign_gazebo", "create"))  # the programs that hand a model to the simulator
FIND_PACKAGE = re.compile(r"\$\(find(?:-pkg-share)?\s+([^\s)]+)\s*\)")  # in a launch file of XML or YAML


@dataclass(frozen=True)
class Job:
    """One run of the sandbox: what it was asked, and what it wrote or why it failed."""

    made_from: tuple[str, ...]  # input ids of the code it ran on
    program: str  # xacro or launch, or "" for a sentence about the setups that no run stands behind
    version: str
    file: str  # what was expanded or walked; of a failed job with its folder in the sandbox in front: repo1/a.launch.py
    arguments: dict[str, str]
    files: dict[str, bytes]
    why: str = ""  # the sentence of a failed job


def add(found: Found, taken: Intake, jobs: list[Job], place: Path, program: Path) -> tuple[Found, Intake, dict]:
    """The findings and the inputs with the expanded files in them, and their clean folders by input id.

    `program` is Betterleaks. A failed or unreadable job is a gap, and what the plain code says about its file stays.
    The jobs are those of the chosen setup, so the launch files of the other setups are not this robot's.
    """
    place = place / "setup"
    expanded, gaps, owners = [], [], _owners(taken)
    walked, unwalked = [], []  # launch files
    for job in jobs:
        ident = f"expanded{len(expanded) + 1}"
        if job.why:
            words = " ".join([_places(job, owners)[0][1], *(f"{name}:={value}" for name, value in job.arguments.items())])
            gaps.append(_gap(len(gaps), words, f"{words}{' could not be expanded' if job.program else ''}: {job.why}"))
            if job.program == "launch":
                unwalked.append(job)
            continue
        expanded.append((_write(ident, job, place / ident), job))
    if not expanded:
        _replace_launch(found, Found(), owners, unwalked, gaps)
        found.gaps.extend(gaps)
        return found, taken, {}
    cleaned = redact.clean(replace(taken, taken=tuple(one for one, _ in expanded)), place, program)
    bodies, launches = Found(), Found()
    for one, job in expanded:
        folder = cleaned.folders[one.id]
        read = {name: File(one.id, name, (folder / name).read_bytes()) for name in one.files if (folder / name).is_file()}
        managers = []
        for name, file in read.items():
            if name.endswith(".urdf"):
                xmlfiles.urdf(file, bodies, "")
                managers += xmlfiles.simulated_manager(file, job.file, partial(_as_facts_name_it, owners=owners))
            elif name.endswith(".yaml"):
                params.read(file, launches, "")
        gaps += _unsure(read.get(RESULT), job, gaps)
        if job.program == "launch":
            before = len(launches.launch)
            (walked if _walked(read.get(RESULT), job, owners, launches, gaps) else unwalked).append(job)
            if any((node.package, node.executable) in PUT_INTO_GAZEBO for node in launches.launch[before:]):
                launches.launch += managers
    # While a body file failed, what only its plain code says cannot be told apart, so all plain entries stay.
    _replace_body(found, bodies, not any(job.why and job.program == "xacro" for job in jobs))
    _replace_launch(found, launches, owners, unwalked, gaps, bool(walked))
    found.gaps.extend(gaps)
    return found, replace(taken, taken=taken.taken + tuple(one for one, _ in expanded)), cleaned.folders


def _write(ident: str, job: Job, folder: Path) -> Taken:
    folder.mkdir(parents=True)
    for name, content in job.files.items():
        if Path(name).name != name or name.startswith("."):
            raise ValueError(f"The job's file name {name!r} is not a plain name.")
        (folder / name).write_bytes(content)
    files, _, _ = _files(folder, folder)
    recipe = {"made_from": list(job.made_from), "program": job.program, "version": job.version,
              "arguments": {str(key): str(value) for key, value in job.arguments.items()}}
    return Taken(ident, "urdf" if job.program == "xacro" else "code", job.file, _tree_hash(files, folder, folder),
                 folder=folder, files=files, recipe=recipe)


def _owners(taken: Intake) -> dict[str, tuple[str, str, str]]:
    """What the sandbox calls repo1/config/x.yaml, as the facts name it: input, file, and its kind. As in parse.read, a file
    of several inputs belongs to the first one."""
    found = {}
    for one in taken.taken:
        for name, about in one.files.items():
            found.setdefault(f"{one.folder.name}/{name}", (one.id, name, about["kind"]))
    return found


def _walked(file: File | None, job: Job, owners: dict, found: Found, gaps: list) -> bool:
    """The nodes of the walked launch file, each quoted from its lines of result.json."""
    try:
        result = json.loads(file.data)
        lines = _node_lines(file.lines)
        nodes = [_node(one, file.source(first, last), job.file, owners) for one, (first, last) in
                 zip(result["nodes"], lines, strict=True)]
        skipped = [f"{one}" for one in result["not_followed"]]
        for one in result["processes"]:
            command, where = [str(word) for word in one["command"]], file.source(1, len(file.lines))
            if spawner := launch.started(command, "", where, job.file):
                nodes.append(spawner)
            elif package := safety.sender(command):
                nodes.append(LaunchNode(package, command[-1], "", "", (), (), "", where, job.file))
            else:
                skipped.append(f"the program {' '.join(command)}")
    except (AttributeError, KeyError, TypeError, ValueError):
        gaps.append(_gap(len(gaps), job.file, f"The result of walking {job.file} cannot be read."))
        return False
    found.launch += nodes
    gaps += [_gap(len(gaps) + number, job.file, f"The launch file starts something that was not read: {one}")
             for number, one in enumerate(skipped)]
    return True


def _unsure(file: File | None, job: Job, gaps: list) -> list[dict]:
    """What the sandbox had to guess, in its own words. Of a launch file, _walked says when its result cannot be read."""
    try:
        said = [f"{one}" for one in json.loads(file.data).get("unsure", [])] if file else []
    except (AttributeError, TypeError, ValueError):
        return [] if job.program == "launch" else [_gap(len(gaps), job.file, f"The result of expanding {job.file} cannot be read.")]
    return [_gap(len(gaps) + number, job.file, one) for number, one in enumerate(said)]


def _node_lines(lines: list[str]) -> list[tuple[int, int]]:
    """First and last line of each node. job.py writes the JSON with one space for each level."""
    spans, inside = [], False
    for number, line in enumerate(lines, 1):
        if line.startswith(' "nodes": ['):
            inside = not line.startswith(' "nodes": []')
        elif inside and line.startswith(" ]"):
            break
        elif inside and line == "  {":
            start = number
        elif inside and line.rstrip(",") == "  }":
            spans.append((start, number))
    return spans


def _node(one: dict, source: dict, launch_file: str, owners: dict) -> LaunchNode:
    def text(value) -> str:
        if value is not None and not isinstance(value, str):
            raise TypeError("A word of a node is no text.")
        return value or ""

    settings = tuple((None, _as_facts_name_it(text(each["file"]), owners), source) if "file" in each else
                     (text(each["name"]), each["value"], source) for each in one["settings"])
    return LaunchNode(text(one["package"]), text(one["program"]), text(one["name"]), text(one["namespace"]),
                      tuple((text(each["from"]), text(each["to"]), source) for each in one["renames"]), settings,
                      "", source, launch_file, "component" if one["what"] == "component" else "node",
                      arguments=tuple(_as_facts_name_it(word, owners) for word in map(text, one["arguments"]) if word))


def _as_facts_name_it(word: str, owners: dict) -> str:
    """repo1/config/x.yaml or /code/repo1/config/x.yaml of the sandbox as code1/config/x.yaml."""
    return "/".join(owners[word.removeprefix("/code/")][:2]) if word.removeprefix("/code/") in owners else word


def _plain_body(source: dict) -> bool:
    return not source["input"].startswith("expanded") and (source["kind"] == "urdf_element"
                                                           or source["file"].endswith(BODY_FILES))


def _replace_body(found: Found, bodies: Found, all_expanded: bool) -> None:
    """The expanded body is the robot's body. The plain files still hold macros and names with placeholders."""
    if bodies.links and all_expanded:
        found.links = [one for one in found.links if not _plain_body(one[1])]
        found.joints = [one for one in found.joints if not _plain_body(one.source)]
        found.actuators = [one for one in found.actuators if not _plain_body(one.source)]
        found.sensors = [one for one in found.sensors if not _plain_body(one.source)]
        found.unclear = [one for one in found.unclear if not _plain_body(one.source)]
    for key in ("links", "joints", "actuators", "sensors", "unclear", "gaps"):
        getattr(found, key).extend(getattr(bodies, key))


def _replace_launch(found: Found, launches: Found, owners: dict, unwalked: list[Job], gaps: list, walked: bool = False) -> None:
    """Only the chosen launch files count. A walked one has its conditions and arguments settled, so its plain entries go.
    Of one that was not walked the plain entries stay, with those of the launch files that it includes."""
    files = {(ident, name) for ident, name, kind in owners.values() if kind == "launch"}
    files |= {_place(one.source) for one in found.launch} | {_place(source) for *_, source in found.launch_args}
    chosen = {place for job in unwalked for place in _places(job, owners) if place in files}
    if chosen or walked:
        others = files - _with_included(found, chosen, files, gaps)
        found.launch = [one for one in found.launch if _place(one.source) not in others]
        found.launch_args = [one for one in found.launch_args if _place(one[-1]) not in others]
        found.unclear = [one for one in found.unclear if _place(one.source) not in others]
    found.launch += launches.launch
    found.settings += launches.settings
    found.gaps += launches.gaps


def _with_included(found: Found, chosen: set, files: set, gaps: list) -> set:
    """The chosen launch files and every one that they surely include. An include that may mean several files is a gap."""
    reached, new = set(), sorted(chosen)
    while new:
        place = new.pop()
        reached.add(place)
        for one in found.launch:
            if one.what != "include" or _place(one.source) != place:
                continue
            meant = _meant(found, one, files)
            if len(meant) == 1:
                new += meant - reached
            else:
                gaps.append(_gap(len(gaps), place[1], f"{place[1]} includes {one.file}, and the code holds "
                                                      f"{len(meant) or 'no'} launch files that this can mean."))
    return reached


def _meant(found: Found, include: LaunchNode, files: set) -> set:
    """The launch files that an include can mean: <package>/launch/a.launch.py, or only the end of a path."""
    words = FIND_PACKAGE.sub(r"\1", include.file.rpartition("/share/")[2])
    words = re.sub("//+", "/", words).removeprefix("$(dirname)").lstrip("./")
    package, _, rest = words.partition("/")
    if folders := [(one.input, one.folder) for one in found.packages if one.name == package and rest]:
        return {(ident, f"{folder}/{rest}".lstrip("/")) for ident, folder in folders} & files
    fitting = {place for place in files if words and f"/{place[1]}".endswith(f"/{words}")}
    near = {place for place in fitting if place[0] == include.source["input"]
            and place[1].startswith(_home(found, include.source))}
    return near if len(near) == 1 else fitting


def _home(found: Found, source: dict) -> str:
    """The folder of the package in which this file stands."""
    folders = [f"{one.folder}/".lstrip("/") for one in found.packages if one.input == source["input"]]
    return max((one for one in folders if source["file"].startswith(one)), key=len, default="")


def _places(job: Job, owners: dict) -> list[tuple[str, str]]:
    """Input and file that a job was about."""
    first, _, rest = job.file.partition("/")
    if job.file in owners:
        return [owners[job.file][:2]]
    return [(first, rest)] if first in job.made_from else [(ident, job.file) for ident in job.made_from]


def _place(source: dict) -> tuple[str, str]:
    return source["input"], source["file"]


def _gap(number: int, about: str, text: str) -> dict:
    return {"id": f"setup{number + 1}", "kind": "unreadable_source", "about": about[:200], "text": text[:300],
            "blocks": "nothing", "closed_by": "person"}
