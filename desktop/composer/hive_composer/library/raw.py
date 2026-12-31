"""The raw layer: every interface the pinned definition repositories declare.

Names, field names and places only, never file contents.

    uv run python -m hive_composer.library.raw           writes raw.yaml from the clones
    uv run python -m hive_composer.library.raw --check   fails when raw.yaml is not what they give
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import yaml
from lxml import etree

from hive_composer.library import clones

RAW = Path(__file__).with_name("raw.yaml")
MAVLINK_DIALECTS = ("minimal.xml", "standard.xml", "common.xml")
INTERFACE_KINDS = {".msg": "msg", ".srv": "srv", ".action": "action"}
MAX_BYTES = 2_000_000
PARAM_DEFINE = re.compile(r"^\s*PARAM_DEFINE_(?:INT32|FLOAT)\(\s*([A-Z0-9_]+)\s*,")


class RawError(Exception):
    pass


def files(folder: Path, pattern: str):
    """Regular files inside the clone. Links are left alone: they may point outside it."""
    for path in sorted(folder.rglob(pattern)):
        if path.is_file() and not path.is_symlink() and ".git" not in path.parts:
            if path.stat().st_size <= MAX_BYTES:
                yield path


def text_of(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def package_of(path: Path, root: Path) -> str:
    for folder in path.parents:
        manifest = folder / "package.xml"
        if manifest.is_file() and not manifest.is_symlink():
            found = re.search(r"<name>\s*([A-Za-z0-9_]+)\s*</name>", text_of(manifest))
            if found:
                return found.group(1)
        if folder == root:
            break
    raise RawError(f"no package.xml above {path}")


def fields_of(text: str) -> list[list[str]]:
    """Field lines of a .msg, .srv or .action file, one list per part between `---`."""
    parts: list[list[str]] = [[]]
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if line.startswith("---"):
            parts.append([])
            continue
        words = line.split()
        if len(words) < 2 or "=" in words[1] or (len(words) > 2 and words[2].startswith("=")):
            continue  # empty, or a constant
        parts[-1].append(f"{words[0]} {words[1]}")
    return parts


def interfaces(root: Path):
    for suffix, kind in INTERFACE_KINDS.items():
        for path in files(root, f"*{suffix}"):
            if "test" in path.relative_to(root).as_posix().split("/")[0]:
                continue
            name = f"{package_of(path, root)}/{kind}/{path.stem}"
            yield {"id": name, "kind": kind, "file": path, "line": 1, "fields": fields_of(text_of(path))}


def mapping(node) -> dict:
    """The key nodes and value nodes of a YAML mapping, by key text."""
    if not isinstance(node, yaml.MappingNode):
        return {}
    return {key.value: (key, value) for key, value in node.value if isinstance(key, yaml.ScalarNode)}


def compose(path: Path):
    try:
        return yaml.compose(text_of(path), Loader=yaml.SafeLoader)
    except yaml.YAMLError as error:
        raise RawError(f"{path}: {str(error)[:200]}") from error


def controller_parameters(root: Path):
    """The parameter files of generate_parameter_library: one entry for each controller."""
    for path in files(root, "*_parameter*.yaml"):
        if "test" in path.parts or not path.stem.endswith(("_parameter", "_parameters")):
            continue
        for controller, (key, value) in mapping(compose(path)).items():
            yield {
                "id": f"controller/{controller}",
                "kind": "controller_parameters",
                "file": path,
                "line": key.start_mark.line + 1,
                "parameters": sorted(parameter_names(value)),
            }


def parameter_names(node, prefix: str = ""):
    for name, (_, value) in mapping(node).items():
        inner = mapping(value)
        if "type" in inner:
            yield prefix + name
        else:
            yield from parameter_names(value, f"{prefix}{name}.")


def dds_topics(root: Path):
    for path in files(root, "dds_topics.yaml"):
        for direction, (_, rows) in mapping(compose(path)).items():
            if not isinstance(rows, yaml.SequenceNode):
                continue
            for row in rows.value:
                entry = mapping(row)
                if "topic" not in entry or "type" not in entry:
                    continue
                topic = entry["topic"][1].value
                yield {
                    "id": f"px4_dds{topic}/{direction}",
                    "kind": "px4_dds_topic",
                    "file": path,
                    "line": entry["topic"][0].start_mark.line + 1,
                    "direction": direction,
                    "type": entry["type"][1].value,
                }


def px4_parameters(root: Path):
    """PX4 parameter names from the module YAML files and the older C definitions."""
    for path in files(root / "src", "*.yaml"):
        if not re.search(r"^parameters:", text_of(path), re.MULTILINE):
            continue
        groups = mapping(compose(path)).get("parameters")
        for group in groups[1].value if groups and isinstance(groups[1], yaml.SequenceNode) else []:
            definitions = mapping(group).get("definitions")
            for name, (key, value) in mapping(definitions[1] if definitions else None).items():
                entry = {
                    "id": f"px4_param/{name}",
                    "kind": "px4_parameter",
                    "file": path,
                    "line": key.start_mark.line + 1,
                }
                unit = mapping(value).get("unit")
                if unit:
                    entry["unit"] = unit[1].value
                yield entry
    for path in files(root / "src", "*.c"):
        for number, line in enumerate(text_of(path).splitlines(), 1):
            found = PARAM_DEFINE.match(line)
            if found:
                yield {"id": f"px4_param/{found.group(1)}", "kind": "px4_parameter", "file": path, "line": number}


def mavlink(root: Path):
    parser = etree.XMLParser(resolve_entities=False, no_network=True)
    for dialect in MAVLINK_DIALECTS:
        path = root / "message_definitions" / "v1.0" / dialect
        if not path.is_file() or path.is_symlink():
            continue
        tree = etree.parse(str(path), parser)
        for message in tree.iterfind("messages/message"):
            yield {
                "id": f"mavlink/{message.get('name')}",
                "kind": "mavlink_message",
                "file": path,
                "line": message.sourceline,
                "number": int(message.get("id")),
                "fields": [[f"{f.get('type')} {f.get('name')}" for f in message.iterfind("field")]],
            }
        for entry in tree.iterfind("enums/enum[@name='MAV_CMD']/entry"):
            yield {
                "id": f"mavlink/{entry.get('name')}",
                "kind": "mavlink_command",
                "file": path,
                "line": entry.sourceline,
                "number": int(entry.get("value")),
            }


# Which reader runs on which repository.
READERS = {
    "PX4__PX4-Autopilot": (dds_topics, px4_parameters),
    "mavlink__mavlink": (mavlink,),
    "ros-controls__ros2_controllers": (interfaces, controller_parameters),
}


def entries(folder: Path, readers) -> list[dict]:
    found = [entry for reader in readers for entry in reader(folder)]
    for entry in found:
        entry["file"] = entry["file"].relative_to(folder).as_posix()
    return sorted(found, key=lambda e: (e["id"], e["file"], e["line"]))


def raw_sources(sources_path: Path = clones.SOURCES) -> list[dict]:
    """The definition repositories, and PX4 itself for its topics and parameters."""
    px4 = [s for s in clones.sources(sources_path) if s["repo"].endswith("/PX4/PX4-Autopilot")]
    return clones.sources(sources_path, "raw") + px4


def build(work: Path = clones.WORK, sources_path: Path = clones.SOURCES) -> str:
    out = ["# Written by hive_composer.library.raw from the pinned clones. Do not edit.", "sources:"]
    for source in sorted(raw_sources(sources_path), key=lambda s: s["repo"]):
        name = clones.folder_name(source["repo"])
        folder = work / name
        if not folder.is_dir() or clones.git(folder, "rev-parse", "HEAD") != source["commit"]:
            raise RawError(f"{name} is not at {source['commit']}; run hive_composer.library.clones")
        found = entries(folder, READERS.get(name, (interfaces,)))
        if not found:
            raise RawError(f"{name} gave no entry")
        head = {key: source[key] for key in ("repo", "tag", "commit", "license") if key in source}
        head.setdefault("tag", "v1.18.0" if name == "PX4__PX4-Autopilot" else "none")
        out.append(f"- source: {json.dumps(head)}")
        out.append("  entries:")
        out += [f"  - {json.dumps(entry, sort_keys=True)}" for entry in found]
    return "\n".join(out) + "\n"


def load(path: Path = RAW) -> list[dict]:
    """Every entry with its repository, tag, commit and license."""
    data = yaml.load(path.read_text(encoding="utf-8"), Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))
    return [{**entry, **block["source"]} for block in data["sources"] for entry in block["entries"]]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--work", type=Path, default=clones.WORK)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    try:
        text = build(args.work)
    except (RawError, clones.FetchError) as error:
        print(f"FAILED: {error}")
        return 1
    if args.check:
        same = RAW.is_file() and RAW.read_text(encoding="utf-8") == text
        print("raw.yaml matches the clones" if same else "raw.yaml differs from the clones")
        return 0 if same else 1
    RAW.write_text(text, encoding="utf-8", newline="\n")
    kinds: dict[str, int] = {}
    for entry in load():
        kinds[entry["kind"]] = kinds.get(entry["kind"], 0) + 1
    print(f"raw.yaml: {sum(kinds.values())} entries {dict(sorted(kinds.items()))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
