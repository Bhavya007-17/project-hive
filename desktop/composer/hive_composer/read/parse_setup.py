"""The files that the sandbox expanded for the chosen setup, added to the findings from the plain code.

A job of the sandbox gives back text files: `result.json`, and a robot's body or parameter files. Robot code could have
written any of them, so each goes through the secret filter and is read as data. The expanded body and the walked launch
file say how the robot really runs, so they take the place of what the plain code says about the same things.
"""

import json
from dataclasses import dataclass, replace
from pathlib import Path

from . import params, redact, safety, xmlfiles
from .code import File
from .intake import Intake, Taken, _files, _tree_hash
from .items import Found, LaunchNode

BODY_FILES = (".urdf", ".xacro", ".srdf", ".sdf")
RESULT = "result.json"


@dataclass(frozen=True)
class Job:
    """One run of the sandbox: what it was asked, and what it wrote or why it failed."""

    made_from: tuple[str, ...]  # input ids of the code it ran on
    program: str  # xacro or launch
    version: str
    file: str  # what was expanded or walked
    arguments: dict[str, str]
    files: dict[str, bytes]
    why: str = ""  # the sentence of a failed job


def add(found: Found, taken: Intake, jobs: list[Job], place: Path, program: Path) -> tuple[Found, Intake, dict]:
    """The findings and the inputs with the expanded files in them, and their clean folders by input id.

    `program` is Betterleaks. A failed or unreadable job is a gap, and what the plain code says stays.
    """
    place = place / "setup"
    expanded, gaps = [], []
    for job in jobs:
        ident = f"expanded{len(expanded) + 1}"
        if job.why:
            gaps.append(_gap(len(gaps), job.file, f"{job.file} could not be expanded: {job.why}"))
            continue
        expanded.append((_write(ident, job, place / ident), job))
    if not expanded:
        found.gaps.extend(gaps)
        return found, taken, {}
    cleaned = redact.clean(replace(taken, taken=tuple(one for one, _ in expanded)), place, program)
    bodies, launches = Found(), Found()
    failed = {job.program for job in jobs if job.why}
    for one, job in expanded:
        folder = cleaned.folders[one.id]
        read = {name: File(one.id, name, (folder / name).read_bytes()) for name in one.files if (folder / name).is_file()}
        for name, file in read.items():
            if name.endswith(".urdf"):
                xmlfiles.urdf(file, bodies, "")
            elif name.endswith(".yaml"):
                params.read(file, launches, "")
        if job.program == "launch":
            if not _walked(read.get(RESULT), job, launches, gaps):
                failed.add(job.program)
    # While a file of one program failed, what only its plain code says cannot be told apart, so all plain entries stay.
    _replace_body(found, bodies, "xacro" not in failed)
    _replace_launch(found, launches, "launch" not in failed)
    found.gaps.extend(gaps)
    return found, replace(taken, taken=taken.taken + tuple(one for one, _ in expanded)), cleaned.folders


def _write(ident: str, job: Job, folder: Path) -> Taken:
    folder.mkdir(parents=True)
    for name, content in job.files.items():
        if Path(name).name != name or name.startswith("."):
            raise ValueError(f"The job's file name {name!r} is not a plain name.")
        (folder / name).write_bytes(content)
    files, _ = _files(folder, folder)
    recipe = {"made_from": list(job.made_from), "program": job.program, "version": job.version,
              "arguments": {str(key): str(value) for key, value in job.arguments.items()}}
    return Taken(ident, "urdf" if job.program == "xacro" else "code", job.file, _tree_hash(files, folder, folder),
                 folder=folder, files=files, recipe=recipe)


def _walked(file: File | None, job: Job, found: Found, gaps: list) -> bool:
    """The nodes of the walked launch file, each quoted from its lines of result.json."""
    try:
        result = json.loads(file.data)
        lines = _node_lines(file.lines)
        nodes = [_node(one, file.source(first, last), job.file) for one, (first, last) in
                 zip(result["nodes"], lines, strict=True)]
        skipped = [f"{one}" for one in result["not_followed"]]
        for one in result["processes"]:
            command = [str(word) for word in one["command"]]
            if package := safety.sender(command):
                where = file.source(1, len(file.lines))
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


def _node(one: dict, source: dict, launch_file: str) -> LaunchNode:
    def text(value) -> str:
        if value is not None and not isinstance(value, str):
            raise TypeError("A word of a node is no text.")
        return value or ""

    settings = tuple((None, text(each["file"]), source) if "file" in each else
                     (text(each["name"]), each["value"], source) for each in one["settings"])
    return LaunchNode(text(one["package"]), text(one["program"]), text(one["name"]), text(one["namespace"]),
                      tuple((text(each["from"]), text(each["to"]), source) for each in one["renames"]), settings,
                      "", source, launch_file, "component" if one["what"] == "component" else "node",
                      arguments=tuple(word for word in map(text, one["arguments"]) if word))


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


def _replace_launch(found: Found, launches: Found, all_walked: bool) -> None:
    """A walked launch file has its conditions and arguments settled, so the plain launch entries go."""
    if launches.launch and all_walked:
        files = {one.source["file"] for one in found.launch} | {source["file"] for *_, source in found.launch_args}
        found.launch, found.launch_args = [], []
        found.unclear = [one for one in found.unclear if one.source["file"] not in files]
    found.launch += launches.launch
    found.settings += launches.settings
    found.gaps += launches.gaps


def _gap(number: int, about: str, text: str) -> dict:
    return {"id": f"setup{number + 1}", "kind": "unreadable_source", "about": about[:200], "text": text[:300],
            "blocks": "nothing", "closed_by": "person"}
