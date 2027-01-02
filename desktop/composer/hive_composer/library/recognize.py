"""The recognizer runner: which bricks fit a facts file, and by which entries.

A clause holds when at least one entry of its list fits every field. A `$name` is the same text in all clauses.
The interface and the context are satisfied only by confirmed facts and by launch nodes that hang on nothing;
`never` counts every entry and every open question of its kind, so a doubt keeps a brick silent. Launch renames are not applied to the endpoint here.

`program` is no field of an entry: it is the program that the entry stands in, so `program: $program` in two clauses asks
for two entries of one program. In `never` an entry counts too when nobody knows which program it is in. In `reads` only one
of a parameter file does: what it says to every node may set the value, and the match step asks each launch node about it.
`file` of a fact is a file that says it, so `file: $file` in two clauses asks for two entries of one file.
`arm: true` asks that the value names the joints of an arm, as arms.py tells them from the model of the robot.
`export: true` asks that the flight controller itself says it, in an export of its parameters that the intake gives.
`unnamed: true` takes an open question as well, when only the name of the topic is open: the program surely gives it or takes it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from hive_composer import shapes
from hive_composer.describe import startup
from hive_composer.library import arms
from hive_composer.outputs.join_record import exported

ASKED = ("in", "program", "file", "arm", "export", "unnamed")  # words of a clause that are no field of an entry
ROWS = "rows_of_joints"  # of the models: worked out once for all bricks, and no list of hive.facts/v1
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
    node: str | None  # the id of the launch node of the interface clause; None when that is a fact
    reads: dict  # shapes.read_key to the ids of all facts that say the value; which one counts is decided later


def word(pattern, actual, bindings: dict) -> dict | None:
    """The bindings after this word fits, or None."""
    if isinstance(pattern, bool):
        return bindings if actual is pattern else None
    if isinstance(pattern, (int, float)):
        return bindings if actual == pattern and not isinstance(actual, bool) else None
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
    if isinstance(pattern, dict) and "lacks" in pattern:
        listed = actual if isinstance(actual, list) else [actual]
        if not any(word({"like": pattern["lacks"]}, one, bindings) is not None for one in listed):
            yield from fit(rest, entry, bindings)
        return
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


def programs_of(facts: dict, entry: dict) -> list[str]:
    """The programs that an entry stands in, each as package/program. None are known when no program is made of its file.

    A parameter file says it of each node that it names. What it says to every node (/**) tells nothing about one of them."""
    sources = sources_of(entry)
    if sources[0]["kind"] != "param_file":
        return [f"{entry.get('package')}/{one}" for one in sorted(startup.programs_of(facts, entry | {"sources": sources}))]
    if "*" in entry.get("node", "*"):
        return []
    return [f"{node.get('package')}/{node.get('program')}" for node in facts["launch_nodes"]
            if node["what"] in startup.PROGRAMS and startup.set_for(facts, entry, node)]


def in_place(clause: dict, facts: dict, entry: dict, bindings: dict, any_program: bool):
    """The bindings with which the entry stands in the file and in the program that the clause asks for."""
    if clause["in"] != "facts" or "file" not in clause:
        yield from in_program(clause, facts, entry, bindings, any_program)
        return
    for one in sorted({source.get("file", "") for source in sources_of(entry)}):
        bound = word(clause["file"], one, bindings)
        if bound is not None:
            yield from in_program(clause, facts, entry, bound, any_program)


def in_program(clause: dict, facts: dict, entry: dict, bindings: dict, any_program: bool):
    if "program" not in clause or clause["in"] != "facts":
        yield bindings
        return
    known = programs_of(facts, entry)
    if any_program and not known:
        yield bindings
        return
    for one in known or sorted({source.get("file", "") for source in sources_of(entry)}):  # one file is in one program
        bound = word(clause["program"], one, bindings)
        if bound is not None:
            yield bound


def from_export(facts: dict, entry: dict) -> bool:
    inputs = {one["id"]: one for one in facts.get("inputs", [])}
    return entry["sources"][0].get("input") in inputs and exported(entry, inputs)


def open_questions(clause: dict, facts: dict, bindings: dict):
    """Unclear entries that may be what the clause asks for: what they do not say counts as fitting.

    A yes-or-no question asks whether something starts, not for a value: what hangs on it is in the facts and says so.
    """
    if clause["in"] != "facts":
        return
    for entry in facts.get("unclear", []):
        if entry.get("type") == "yes_no" or "kind" in clause and entry["id"].rpartition(".")[2] != clause["kind"]:
            continue
        fields = {k: v for k, v in clause.items() if k not in ("in", "kind", "value") and k in entry}
        for bound in fit(fields, entry, bindings):
            for final in in_place(clause, facts, entry, bound, any_program=True):
                yield final, entry


def type_by_manager(entry: dict) -> dict:
    """A controller of ros2_control may say its type in its own section, where its spawner takes it. Read like the
    `<controller>.type` of the manager."""
    own = entry.get("name") == "type" and entry["kind"] == "parameter" and "*" not in entry.get("node", "*")
    return entry | {"name": f"{entry['node']}.type"} if own else entry


def matches(clause: dict, facts: dict, bindings: dict, doubtful: bool = False, any_file: bool = False):
    """(bindings, entry) for every entry of the clause's list that fits. `any_file`: one of a parameter file whose program is unknown, too."""
    asked = ASKED if clause["in"] == "facts" else ("in",)
    fields = {key: value for key, value in clause.items() if key not in asked}
    rows = (facts[ROWS] if ROWS in facts else arms.rows(facts)) if "arm" in clause else None
    of_controller = str(fields.get("name", "")).endswith(".type")
    for entry in entries(facts, clause["in"], doubtful):
        for bound in fit(fields, type_by_manager(entry) if of_controller else entry, bindings):
            if "arm" in clause and arms.is_arm(entry["value"], rows) is not clause["arm"]:
                break
            if "export" in clause and not from_export(facts, entry):
                break
            in_file = any_file and sources_of(entry)[0]["kind"] == "param_file"
            for final in in_place(clause, facts, entry, bound, doubtful or in_file):
                yield final, entry
    if "unnamed" in clause:
        yield from without_a_name(clause, facts, bindings)


def without_a_name(clause: dict, facts: dict, bindings: dict):
    """The open questions that fit in all but the name, which the code keeps in a variable. What may not run at all is none."""
    fields = {key: value for key, value in clause.items() if key not in (*ASKED, "kind", "value")}
    for entry in facts.get("unclear", []):
        if entry["id"].rpartition(".")[2] != clause["kind"] or entry["why"] != "variable" or "hangs_on" in entry:
            continue
        for bound in fit(fields, entry, bindings):
            for final in in_place(clause, facts, entry, bound, any_program=False):
                yield final, entry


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
        for _, entry in matches(read["from"], facts, bindings, any_file=True):
            if "id" in entry and not switched_off(entry, facts):
                found.setdefault(shapes.read_key(read), set()).add(entry["id"])
    return {kind: sorted(ids) for kind, ids in found.items()}


def prepared(bricks: list[dict], facts: dict) -> dict:
    """The facts with the rows of joints beside them, when one of the bricks asks for an arm."""
    asks = any("arm" in clause for brick in bricks for clause in brick["recognizer"]["context"])
    return facts | {ROWS: arms.rows(facts)} if asks and ROWS not in facts else facts


def no_arm(brick: dict, facts: dict) -> str | None:
    """Why this brick has no hit, when only the arm is missing: all else of it fits some controller."""
    facts = prepared([brick], facts)
    if ROWS not in facts or not any("arm" in one for one in brick["recognizer"]["context"]):
        return None
    clauses = [{key: value for key, value in one.items() if key != "arm"} for one in brick["recognizer"]["context"]]
    for bound, _ in matches(brick["recognizer"]["interface"], facts, {}):
        for _, used in solve(clauses, facts, bound):
            named = next(one["value"] for one, clause in zip(used, brick["recognizer"]["context"]) if "arm" in clause)
            if isinstance(named, list) and named:
                more = f" and {len(named) - 1} more" if len(named) > 1 else ""
                return f"A controller names {str(named[0])[:30]}{more}. {arms.why_not(named, facts[ROWS])}"
    return None


def run_brick(brick: dict, facts: dict) -> list[Hit]:
    recognizer, facts = brick["recognizer"], prepared([brick], facts)
    around = [one for one in recognizer["context"] if one != recognizer["interface"]]  # the same words say nothing more
    hits: dict[tuple, Hit] = {}
    for bound, main in matches(recognizer["interface"], facts, {}):
        for final, used in solve(around, facts, bound):
            if any(
                next(matches(no, facts, final, doubtful=True), None) or next(open_questions(no, facts, final), None)
                for no in recognizer.get("never", [])
            ):
                continue
            ids = (main["id"],) if recognizer["interface"]["in"] == "facts" else ()
            node = None if ids else main.get("id")
            key = (ids, node or "", tuple(sorted(final.items())))
            if key in hits:
                continue
            endpoint = None
            if "endpoint" in brick:
                endpoint = {k: fill(v, final) for k, v in brick["endpoint"].items() if k != "source"}
            sources = [source for entry in [main, *used] for source in sources_of(entry)]
            hits[key] = Hit(brick["id"], ids, final, endpoint, sources, node, reads_of(brick, facts, final))
    return [hits[key] for key in sorted(hits)]


def run(bricks: list[dict], facts: dict) -> list[Hit]:
    """Every hit of every brick, in a fixed order."""
    facts = prepared(bricks, facts)
    return [hit for brick in sorted(bricks, key=lambda b: b["id"]) for hit in run_brick(brick, facts)]
