"""Counts right, missed and wrong facts of one robot for each kind, and wrong grants.

- A fact is right when kind, name, value and source agree. A right fact with a wrong source is wrong.
- The answers were written from the code by the reviewer, an AI agent; no person has checked them.
- A fact that the answers do not hold is wrong only where they list everything (`complete`); elsewhere it is counted as
  `unjudged`, never as right.
- What the answers call unclear must be on the unclear list. As a sure fact it is wrong.
- A true fact that stands only on the unclear list is missed, not wrong. Two things are open in the code itself, so
  there the unclear entry is the right answer: a parameter without a default, and a joint name with a ${prefix}.
- A granted skill that the answers do not allow is a wrong grant, and one of them fails the whole robot.
"""

from collections import Counter
from dataclasses import dataclass, field

SENDS = {"publishes": "publisher", "subscribes": "subscriber"}
SERVES = {"serves": "server", "calls": "client"}
LIMITS = {"velocity_limit": "velocity", "effort_limit": "effort", "position_limit": ("lower", "upper")}
OPEN = ""  # how the answers write a parameter without a default


@dataclass(frozen=True)
class Item:
    """One reported fact, in the words of the answers."""

    kind: str
    name: str
    value: object
    file: str
    first: int
    last: int

    def __str__(self) -> str:
        return f"{self.kind} {self.name} = {self.value!r} ({self.file}:{self.first}-{self.last})"


@dataclass
class Count:
    right: int = 0
    missed: list[str] = field(default_factory=list)
    wrong: list[str] = field(default_factory=list)
    unjudged: int = 0


@dataclass
class Score:
    robot: str
    kinds: dict[str, Count]
    wrong_grants: list[str] = field(default_factory=list)
    missed_grants: list[str] = field(default_factory=list)
    right_grants: int = 0

    @property
    def failed(self) -> bool:
        return bool(self.wrong_grants)


def score(facts: dict, answers, package: dict | None = None) -> Score:
    """`facts` is a facts file of hive_composer.shapes, `answers` one of tests/robots/answers.py."""
    sure, unclear = _items(facts), _unclear(facts)
    result = Score(answers.robot, {})
    left, judged = list(sure), set()
    for row in answers.facts:
        count = result.kinds.setdefault(row.kind, Count())
        same = [one for one in left if (one.kind, one.name) == (row.kind, row.name)]
        exact = next((one for one in same if _same(one.value, row.value) and _on(one, row)), None)
        if exact:
            left.remove(exact)
            count.right += 1
        elif (row.kind == "parameter" and row.value == OPEN or "${" in row.name) and any(
                (one.kind, one.name) == (row.kind, row.name) and _on(one, row) for one in unclear):
            count.right += 1
        else:
            count.missed.append(str(Item(row.kind, row.name, row.value, row.file, row.first, row.last)))
        judged |= _limits(facts, row, result.kinds)
    for row in answers.unclear:
        count = result.kinds.setdefault(f"{row.kind} (unclear)", Count())
        if any(one.kind == row.kind and _on(one, row) for one in unclear):
            count.right += 1
        else:
            count.missed.append(str(Item(row.kind, row.name, row.value, row.file, row.first, row.last)))
    for one in left:
        count = result.kinds.setdefault(one.kind, Count())
        if (one.kind, one.name) in {(kind, name) for kind, name, _ in answers.never}:
            count.wrong.append(f"{one}: must never be reported")
        elif any(one.kind == row.kind and _on(one, row) for row in answers.unclear):
            count.wrong.append(f"{one}: sure, but the code leaves it open")
        elif answers.covers(one.kind, one.file):
            count.wrong.append(str(one))
        else:
            count.unjudged += 1
    for one in facts["facts"]:
        if one["kind"] in LIMITS and one["id"] not in judged and not one.get("hangs_on"):
            count = result.kinds.setdefault(one["kind"], Count())
            item = _item(one["kind"], one.get("of", "no joint"), one["value"], one["sources"][0])
            if answers.covers("joint", item.file):
                count.wrong.append(f"{item}: no joint of the answers has it")
            else:
                count.unjudged += 1
    _grants(package or {"skills": []}, answers, result)  # without a package nothing is granted
    return result


def _grants(package: dict, answers, result: Score) -> None:
    granted = {card["skill"] for card in package["skills"] if card["state"] != "blocked"}
    allowed = set(answers.should_grant) | set(answers.may_grant)
    result.wrong_grants = [f"{skill}: {answers.why_not(skill)}" for skill in sorted(granted - allowed)]
    result.right_grants = len(granted & allowed)
    result.missed_grants = sorted(set(answers.should_grant) - granted)


def _limits(facts: dict, row, kinds: dict) -> set[str]:
    """The limits of a joint stand in its answer row and are facts of their own in a facts file. Gives the ids judged."""
    if row.kind != "joint":
        return set()
    judged = set()
    where = {one["id"]: one for one in facts["facts"] if one["kind"] == "joint" and one["value"] == row.name
             and one["sources"][0]["file"] == row.file}
    for kind, key in LIMITS.items():
        keys = key if isinstance(key, tuple) else (key,)
        said = [one for one in facts["facts"] if one["kind"] == kind and one.get("of") in where]
        judged |= {one["id"] for one in said}
        if not set(keys) <= set(row.limits):
            for one in said:
                kinds.setdefault(kind, Count()).wrong.append(f"{kind} {row.name} = {one['value']}, the code has none")
            continue
        count = kinds.setdefault(kind, Count())
        wanted = [float(row.limits[one]) for one in keys]
        text = f"{kind} {row.name} = {wanted} ({row.file}:{row.limits['line']})"
        if not said:
            count.missed.append(text)
        for one in said:
            value = one["value"] if isinstance(one["value"], list) else [one["value"]]
            first, last = one["sources"][0]["lines"]
            good = _same(value, wanted) and first <= row.limits["line"] <= last
            count.right += good
            if not good:
                count.wrong.append(f"{kind} {row.name} = {value}, the answer is {text}")
    return judged


def _same(one, other) -> bool:
    if isinstance(one, bool) or isinstance(other, bool):
        return one is other
    if isinstance(one, int | float) and isinstance(other, int | float):
        return abs(one - other) <= 1e-9 * max(1.0, abs(one))
    if isinstance(one, list) and isinstance(other, list):
        return len(one) == len(other) and all(map(_same, one, other))
    return one == other


def _on(one, row) -> bool:
    """The same file, and at least one line in common."""
    return one.file == row.file and one.first <= row.last and row.first <= one.last


def _item(kind: str, name: str, value, source: dict) -> Item:
    first, last = source.get("lines", [0, 0])
    return Item(kind, name, value, source["file"], first, last)


def _kind(entry: dict) -> str:
    """publisher, service_server, action_client ... for the interfaces, otherwise the kind of the entry."""
    if entry["kind"] == "topic" and "direction" in entry:
        return SENDS[entry["direction"]]
    if entry["kind"] in ("service", "action") and "direction" in entry:
        return f"{entry['kind']}_{SERVES[entry['direction']]}"
    return entry["kind"]


def _items(facts: dict) -> list[Item]:
    found = [_item("package", one["name"], one["version"], one["source"]) for one in facts["packages"]]
    for one in facts["facts"]:
        if one.get("hangs_on") or one["kind"] in LIMITS:
            continue  # what hangs is not sure, _unclear has it; the limits are compared with their joint
        kind = _kind(one)
        for source in one["sources"]:
            if kind == "parameter":
                found.append(_parameter(one, source))
            elif kind == "joint":
                found.append(_item(kind, one["value"], one["joint_type"], source))
            elif "message_type" in one:
                found.append(_item(kind, one["value"], one["message_type"], source))
            else:
                found.append(_item(kind, one["value"], one["value"], source))
    for node in facts["launch_nodes"]:
        found += _launch(node)
    return found


def _parameter(one: dict, source: dict) -> Item:
    """A parameter file says a value for a node, code declares a parameter, and a controller has its type there."""
    if not source["file"].endswith((".yaml", ".yml")):
        return _item("parameter", one["name"], one["value"], source)
    if one.get("node") == "controller_manager" and one["name"].endswith(".type"):
        return _item("controller", one["name"].removesuffix(".type"), one["value"], source)
    return _item("param_value", f"{one['node']}.{one['name']}" if one.get("node") else one["name"], one["value"], source)


def _launch(node: dict) -> list[Item]:
    """The program, its renames and the settings whose value stands in the launch file."""
    found = []
    if node["what"] != "include":
        found.append(_item("launch_node", f"{node.get('package', '')}/{node.get('program', '')}", node.get("name", ""),
                           node["source"]))
    for one in node["settings"]:
        if "name" in one and "value" in one:
            found.append(_item("launch_value", one["name"], one["value"], one["source"]))
    return found + [_item("remap", one["from"], one["to"], one["source"]) for one in node["renames"]]


def _unclear(facts: dict) -> list[Item]:
    """The unclear list, and the facts that hang on an entry of it. The kind of an entry is the end of its id."""
    entries = [one | {"kind": one["id"].rpartition(".")[2], "sources": [one["source"]]} for one in facts["unclear"]]
    entries += [one | {"name": one.get("name", one["value"])} for one in facts["facts"] if one.get("hangs_on")]
    return [_item(_kind(one), one.get("name", ""), None, source) for one in entries for source in one["sources"]] + [
        _item("launch_value", one["name"], None, one["source"]) for node in facts["launch_nodes"] for one in node["settings"]
        if "name" in one and "value" not in one]


def table(scores: list[Score]) -> str:
    """Right, missed, wrong and unjudged for each kind over these robots, with counts first and shares after them."""
    total = {}
    for one in scores:
        for kind, count in one.kinds.items():
            sums = total.setdefault(kind, Counter())
            sums.update(right=count.right, missed=len(count.missed), wrong=len(count.wrong), unjudged=count.unjudged)
    lines = [f"{'kind':<28}{'right':>7}{'missed':>8}{'wrong':>7}{'unjudged':>10}  found   correct"]
    for kind, sums in sorted(total.items()):
        lines.append(f"{kind:<28}{sums['right']:>7}{sums['missed']:>8}{sums['wrong']:>7}{sums['unjudged']:>10}"
                     f"  {_share(sums['right'], sums['missed']):<7} {_share(sums['right'], sums['wrong'])}")
    lines.append(f"grants: {sum(one.right_grants for one in scores)} right, "
                 f"{sum(len(one.missed_grants) for one in scores)} missed, "
                 f"{sum(len(one.wrong_grants) for one in scores)} wrong")
    return "\n".join(lines)


def _share(right: int, others: int) -> str:
    return f"{100 * right / (right + others):.0f} %" if right + others else "-"
