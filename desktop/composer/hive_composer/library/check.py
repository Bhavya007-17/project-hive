"""Checks every brick against the mined repositories: it fires where it says, and on nothing made unlike them.

    uv run python -m hive_composer.library.survey    once, to read the clones
    uv run python -m hive_composer.library.check

For every brick: each `seen_in` repository gives a hit and its lines exist at the pinned commit; the line of a released
endpoint names it; and two look-alikes of each repository stay silent: one whose interface points the other way (or is
gone), and one without the entries that the context found. Two kinds of bricks need more than a repository has, and the last
line counts them: what a PX4 drone exports, and the model of an arm when it lies elsewhere or only a program can expand it.
"""

from __future__ import annotations

import copy
import json
import re
import sys
from pathlib import Path

from hive_composer import library
from hive_composer.library import clones, recognize, survey

OTHER_WAY = {"publishes": "subscribes", "subscribes": "publishes", "serves": "calls", "calls": "serves"}


def turned_round(brick: dict, facts: dict, hits: list) -> dict:
    """The interface the wrong way round; a parameter or a launch node has no way round, so it goes."""
    clause = brick["recognizer"]["interface"]
    found = copy.deepcopy(facts)
    ids = {ident for hit in hits for ident in hit.interface}
    if "direction" in clause:
        for entry in found["facts"]:
            if entry["id"] in ids:
                entry["direction"] = OTHER_WAY[entry["direction"]]
        return found
    for _, entry in recognize.matches(clause, facts, {}, doubtful=True):
        kept = found[clause["in"]]
        found[clause["in"]] = [other for other in kept if other != entry]
    return found


def without_context(brick: dict, facts: dict, hits: list) -> dict:
    """Everything that any context clause could have used is gone; the interface stays."""
    found = copy.deepcopy(facts)
    main = [entry for _, entry in recognize.matches(brick["recognizer"]["interface"], facts, {})]
    for hit in hits:
        for clause in brick["recognizer"]["context"]:
            used = [entry for _, entry in recognize.matches(clause, facts, hit.bindings) if entry not in main]
            found[clause["in"]] = [entry for entry in found[clause["in"]] if entry not in used]
    return found


def look_alike_problems(brick: dict, name: str, facts: dict, hits: list):
    for what, made in (("turned round", turned_round), ("without its context", without_context)):
        other = made(brick, facts, hits)
        if other == facts:
            continue  # nothing to take away: the context is the interface itself (a released node)
        left = recognize.run_brick(brick, other)
        if any(set(hit.interface) & set(old.interface) for hit in left for old in hits if hit.interface):
            yield f"{brick['id']}: it still fires on {name} {what}"


def line_problems(where: dict, work: Path, label: str, needle: str | None = None):
    path = work / clones.folder_name(where["repository"]) / where["file"]
    if not path.is_file():
        yield f"{label}: {where['file']} is not in the clone"
        return
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    first, last = where["lines"]
    if last > len(lines):
        yield f"{label}: {where['file']} has no line {last}"
    elif needle and needle not in "\n".join(lines[first - 1 : last]):
        yield f"{label}: {where['file']}:{first} does not name {needle!r}"


def without_a_model(bricks: list, facts_of: dict) -> list[tuple[str, str]]:
    """(brick, repository) where a controller and its joints fit, and no model that was read tells that they are an arm."""
    named = [(brick, clones.folder_name(seen["repository"])) for brick in bricks for seen in brick["seen_in"]]
    return [(brick["id"], name) for brick, name in named
            if name in facts_of and not recognize.run_brick(brick, facts_of[name]) and recognize.no_arm(brick, facts_of[name])]


def problems(bricks: list, facts_of: dict, work: Path = clones.WORK):
    """(brick, problem) for every rule that does not hold. `facts_of` maps a clone's folder name to its facts."""
    unshown = without_a_model(bricks, facts_of)
    for brick in bricks:
        firmware = brick.get("release", {}).get("package") == "PX4"
        for seen in brick["seen_in"]:
            name = clones.folder_name(seen["repository"])
            yield from line_problems(seen, work, brick["id"])
            if firmware or (brick["id"], name) in unshown:
                continue  # a parameter export comes from a drone, and a model from the robot, not from this repository
            hits = recognize.run_brick(brick, facts_of[name]) if name in facts_of else []
            if not hits:
                yield f"{brick['id']}: it does not fire on {name}"
                continue
            yield from look_alike_problems(brick, name, facts_of[name], hits)
        if "endpoint" in brick and not firmware:
            word = re.split(r"[/_]", brick["endpoint"]["name"].rstrip("/"))[-1]
            yield from line_problems(brick["endpoint"]["source"], work, brick["id"], word)


def read_facts(folder: Path = survey.FACTS) -> dict:
    return {path.stem: json.loads(path.read_text(encoding="utf-8")) for path in sorted(folder.glob("*.json"))}


def main() -> int:
    bricks = list(library.load(drafts=True).bricks.values())
    facts_of = read_facts()
    if not facts_of:
        print(f"FAILED: no facts in {survey.FACTS}; run hive_composer.library.survey first")
        return 1
    found = list(problems(bricks, facts_of))
    for line in found:
        print(line)
    not_fired = sum(brick.get("release", {}).get("package") == "PX4" for brick in bricks)
    print(
        f"{len(bricks)} bricks over {len(facts_of)} facts files: {len(found)} problems; "
        f"{not_fired} PX4 bricks have no drone export to fire on, and {len(without_a_model(bricks, facts_of))} times the "
        "repository of an arm brick has no model that can be read"
    )
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
