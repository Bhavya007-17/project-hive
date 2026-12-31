"""The recognizer runner: which bricks fit a facts file, and by which entries.

A clause holds when at least one entry of its list fits every field. A `$name` is the same text in all clauses.
The interface and the context are satisfied only by confirmed facts and by launch nodes that hang on nothing;
`never` counts every entry and every open question of its kind, so a doubt keeps a brick silent. Launch renames are not applied to the endpoint here.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from hive_composer import shapes

NESTED = ("depends", "programs", "settings", "renames")
VARIABLE = re.compile(r"\$[a-z_]+")
LIMIT = re.compile(r"(?P<prefix>(.*\.)?)(max|min)_(?P<quantity>velocity|acceleration|jerk|effort|position)")


@dataclass(frozen=True)
class Hit:
    brick: str
    interface: tuple[str, ...]  # fact ids of the interface clause; empty when it is no fact
    bindings: dict
    endpoint: dict | None  # the endpoint of the released package, variables filled in
    sources: list  # hive.source/v1 of every entry used
    reads: dict  # shapes.read_key to the ids of all facts that say the value; which one counts is decided later


def word(pattern, actual, bindings: dict) -> dict | None:
    """The bindings after this word fits, or None."""
    if isinstance(pattern, bool):
        return bindings if actual is pattern else None
    if not isinstance(actual, str):
        return None
    if isinstance(pattern, dict):
        if "like" in pattern:
            return bindings if re.fullmatch(pattern["like"], actual) else None
        return bindings if actual in pattern["one_of"] else None
    if "$" not in pattern:  # most words; a match compares each with every fact, so no expression is built for them
        return bindings if actual == pattern else None
    groups: list[str] = []
    expression, end = "", 0
    for found in VARIABLE.finditer(pattern):
        expression += re.escape(pattern[end : found.start()])
        name, end = found.group(), found.end()
        if name in bindings:
            expression += re.escape(bindings[name])
        elif name in groups:
            expression += f"(?P={name[1:]})"
        else:
            groups.append(name)
            expression += f"(?P<{name[1:]}>.+?)"
    match = re.fullmatch(expression + re.escape(pattern[end:]), actual, re.DOTALL)
    if match is None:
        return None
    return bindings | {name: match.group(name[1:]) for name in groups}


def fit(fields: dict, entry: dict, bindings: dict):
    """Every set of bindings with which `entry` fits all `fields`."""
    if not fields:
        yield bindings
        return
    (key, pattern), *rest = fields.items()
    rest = dict(rest)
    actual = entry.get(key)
    if actual is None:
        return
    for one in actual if isinstance(actual, list) else [actual]:
        if key in NESTED:
            for bound in fit(pattern, one, bindings):
                yield from fit(rest, entry, bound)
        else:
            bound = word(pattern, one, bindings)
            if bound is not None:
                yield from fit(rest, entry, bound)


def entries(facts: dict, name: str, doubtful: bool = False) -> list[dict]:
    found = facts.get(name, [])
    if doubtful:
        return found
    return [e for e in found if e.get("status", "confirmed") == "confirmed" and "hangs_on" not in e]


def open_questions(clause: dict, facts: dict, bindings: dict):
    """Unclear entries that may be what the clause asks for: what they do not say counts as fitting."""
    if clause["in"] != "facts":
        return
    for entry in facts.get("unclear", []):
        if "kind" in clause and entry["id"].rpartition(".")[2] != clause["kind"]:
            continue
        fields = {k: v for k, v in clause.items() if k not in ("in", "kind", "value") and k in entry}
        for bound in fit(fields, entry, bindings):
            yield bound, entry


def matches(clause: dict, facts: dict, bindings: dict, doubtful: bool = False):
    """(bindings, entry) for every entry of the clause's list that fits."""
    fields = {key: value for key, value in clause.items() if key != "in"}
    for entry in entries(facts, clause["in"], doubtful):
        for bound in fit(fields, entry, bindings):
            yield bound, entry


def solve(clauses: list, facts: dict, bindings: dict):
    """(bindings, used entries) for every way all clauses hold together."""
    if not clauses:
        yield bindings, []
        return
    for bound, entry in matches(clauses[0], facts, bindings):
        for final, used in solve(clauses[1:], facts, bound):
            yield final, [entry, *used]


def sources_of(entry: dict) -> list:
    return entry.get("sources") or ([entry["source"]] if "source" in entry else [])


def fill(text: str, bindings: dict) -> str:
    return VARIABLE.sub(lambda found: bindings[found.group()], text)


def switched_off(entry: dict, facts: dict) -> bool:
    """ros2_control ignores `max_velocity` and its like while `has_velocity_limits` beside it is false."""
    found = LIMIT.fullmatch(entry.get("name", ""))
    if not found:
        return False
    flag = f"{found['prefix']}has_{found['quantity']}_limits"
    return any(
        one.get("name") == flag and one.get("value") is False and one.get("node") == entry.get("node")
        for one in facts["facts"]
    )


def reads_of(brick: dict, facts: dict, bindings: dict) -> dict:
    found: dict[str, set] = {}
    for read in brick["reads"]:
        for _, entry in matches(read["from"], facts, bindings):
            if "id" in entry and not switched_off(entry, facts):
                found.setdefault(shapes.read_key(read), set()).add(entry["id"])
    return {kind: sorted(ids) for kind, ids in found.items()}


def run_brick(brick: dict, facts: dict) -> list[Hit]:
    recognizer = brick["recognizer"]
    hits: dict[tuple, Hit] = {}
    for bound, main in matches(recognizer["interface"], facts, {}):
        for final, used in solve(recognizer["context"], facts, bound):
            if any(
                next(matches(no, facts, final, doubtful=True), None) or next(open_questions(no, facts, final), None)
                for no in recognizer.get("never", [])
            ):
                continue
            ids = (main["id"],) if recognizer["interface"]["in"] == "facts" else ()
            key = (ids, tuple(sorted(final.items())))
            if key in hits:
                continue
            endpoint = None
            if "endpoint" in brick:
                endpoint = {k: fill(v, final) for k, v in brick["endpoint"].items() if k != "source"}
            sources = [source for entry in [main, *used] for source in sources_of(entry)]
            hits[key] = Hit(brick["id"], ids, final, endpoint, sources, reads_of(brick, facts, final))
    return [hits[key] for key in sorted(hits)]


def run(bricks: list[dict], facts: dict) -> list[Hit]:
    """Every hit of every brick, in a fixed order."""
    return [hit for brick in sorted(bricks, key=lambda b: b["id"]) for hit in run_brick(brick, facts)]
