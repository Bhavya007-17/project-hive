"""The robot description: the values of the parts that a brick was found for, each with all its sources.

Nothing is filled in. Where sources differ, the lower limit wins; otherwise the order in which ROS reads settings
decides; otherwise a person does. What nobody settled is a gap.
"""

from hive_common import pages

from .. import shapes
from . import startup

LOWEST, ORDER, CHANGED = "min_of_sources", "launch_order", "read_with_unit"
HANGS = "It hangs on a setting that nobody settled."
OPEN = "is a required property"  # the bundle is complete only at the end; until then its missing parts are no error


class NotSaved(ValueError):
    """The description breaks a rule. The text says which."""


def describe(facts: dict, matches: dict, library, robot_id: str, body: str) -> dict:
    """The parts of hive.package/v1 that the code settles: inputs, facts and gaps.

    The matches have to be made from exactly these facts and this library, so nothing of a look-alike gets in."""
    shapes.check("facts", facts)
    shapes.check_against(matches, facts)
    if matches["library_hash"] != library.hash:
        raise NotSaved("The matches were made with another version of the library.")
    entries = {one["id"]: one for one in facts["facts"]}
    results, values = [], {}
    for match in filter(shapes.binds, matches["matches"]):
        for ident in match["interface"]:
            results.append(interface(facts, entries[ident], f"{match['role']}.{entries[ident]['kind']}"))
        for read in library.bricks[match["brick"]]["reads"]:
            ids = match["reads"].get(shapes.read_key(read), [])
            for ident in ids:
                name = _name(match["part"], shapes.read_key(read), entries[ident])
                values.setdefault(name, {})[ident] = (entries[ident], read)
            if not ids:
                results.append((None, _missing(f"{match['part']}.{shapes.read_key(read)}", match["brick"])))
    results += [settle(facts, list(found.values()), name) for name, found in values.items()]
    found = {fact["id"] for fact, _ in results if fact}
    gaps = {gap["id"]: gap for _, gap in results if gap and (gap["kind"] != "missing_role" or gap["about"] not in found)}
    inputs = [{key: one[key] for key in ("id", "kind", "path", "content_hash", "commit") if key in one}
              for one in facts["inputs"]]
    return check({"schema": "hive.package/v1", "robot_id": robot_id, "body": body, "inputs": inputs,
                  "facts": [fact for fact, _ in results if fact],
                  "gaps": [*facts["gaps"], *_unclear(facts), *gaps.values()]})


def check(description: dict) -> dict:
    """Refuses a description that does not fit its page, or a value without a source. Missing parts are allowed."""
    wrong = [one for one in pages.errors(description, "hive.package/v1") if not (one.startswith("$: ") and OPEN in one)]
    if wrong:
        raise NotSaved(wrong[0])
    inputs = {one["id"] for one in description["inputs"]}
    about = {gap["about"] for gap in description["gaps"]}
    for fact in description["facts"]:
        if fact["kind"] != fact["id"].rpartition(".")[2]:
            raise NotSaved(f"{fact['id']} does not end in its kind {fact['kind']}")
        if not fact["sources"] and fact["id"] not in about:
            raise NotSaved(f"{fact['id']} has no source and no gap")
        for source in fact["sources"]:
            if source.get("input", next(iter(inputs), None)) not in inputs:
                raise NotSaved(f"{fact['id']}: its source names {source['input']!r}, which is no input of this robot")
    for name, ids in (("facts", [one["id"] for one in description["facts"]]), ("gaps", [one["id"] for one in description["gaps"]])):
        if double := {one for one in ids if ids.count(one) > 1}:
            raise NotSaved(f"{name}: {min(double)} stands there twice")
    return description


def check_next(old: dict, new: dict) -> dict:
    """A new version of the same robot may add sources. It never changes or drops one."""
    if new["robot_id"] != old["robot_id"]:
        raise NotSaved(f"This is a version of {new['robot_id']}, not of {old['robot_id']}.")
    later = {fact["id"]: fact["sources"] for fact in new["facts"]}
    for fact in old["facts"]:
        if any(source not in later.get(fact["id"], []) for source in fact["sources"]):
            raise NotSaved(f"{fact['id']}: a source was changed or dropped. Sources are only added.")
    return check(new)


def interface(facts: dict, entry: dict, name: str) -> tuple[dict, dict | None]:
    """A topic, service or action under the name it has once the robot has started."""
    names = startup.names_of(facts, entry)
    if names is None:
        return _undecided(name, entry["kind"], [entry["value"]], entry["sources"], "Which program holds it is not known, "
                          "so a launch file may rename it.")
    return _one_outcome(names, name, entry["kind"], None, "launch_rename")


def settle(facts: dict, found: list[tuple[dict, dict]], name: str) -> tuple[dict, dict | None]:
    """One fact out of all that the code says about a value, and a gap when a person has to choose.

    `found` holds each fact with the read of the brick that names its unit."""
    if sure := [pair for pair in found if pair[0]["status"] == "confirmed"]:
        found = sure
    entries, read, kind = [entry for entry, _ in found], found[0][1], name.rpartition(".")[2]
    sources = _once(source for one in entries for source in one["sources"])
    unit = next((one["unit"] for one in entries if "unit" in one), pages.entry("package:fact_kind", kind)["unit"])
    values = [_in_unit(entry["value"], way, unit) for entry, way in found]
    if not sure:
        gap = {"id": f"hint.{name}", "kind": "calibration_required", "about": name, "blocks": "nothing",
               "closed_by": "live_test", "text": "Only a hint says it, so a test on the robot has to show it."}
        return _fact(name, kind, entries[0]["value"], unit, "unconfirmed", sources) | {"hint": entries[0]["hint"]}, gap
    if None in values or any(one.get("unit", unit) != unit for one in entries):
        return _undecided(name, kind, [one["value"] for one in entries], sources, "It is no number with a unit.")
    ids = [one["id"] for one in entries]
    setting = entries[0]["kind"] == "parameter"
    if setting and startup.left_open(facts, entries[0]["name"], entries[0].get("package")):
        return _undecided(name, kind, values, sources, "A launch file sets it to something the code does not show.")
    outcomes = startup.values_of(facts, entries) if setting else None
    if setting and outcomes is not None:
        outcomes = [startup.Outcome(_in_unit(one.value, read, unit) if not one.facts else values[ids.index(one.facts[0])],
                                    one.sources, one.facts, one.hangs_on) for one in outcomes]
        sources = _once([*sources, *(source for one in outcomes for source in one.sources)])
    every = values + [one.value for one in outcomes or []]
    hanging = any("hangs_on" in one for one in entries) or any(one.hangs_on for one in outcomes or [])
    if None not in every and all(one == every[0] for one in every) and (_is_limit(kind) or not hanging):
        return _confirmed(name, kind, every[0], unit, sources, ids, read), None
    if _is_limit(kind):
        value = None if None in every else lowest(every)
        if value is None:
            return _undecided(name, kind, every, sources, "The limits do not fit together.")
        return _fact(name, kind, value, unit, "set_by_rule", sources) | {"derived_from": {"rule": LOWEST, "facts": ids}}, None
    if outcomes is not None:
        return _one_outcome(outcomes, name, kind, unit, ORDER, ids, sources)
    return _undecided(name, kind, values, sources, HANGS if hanging else "The sources differ.")


def lowest(values: list):
    """The strictest of several limits. A range keeps the part that all allow; None when there is none."""
    if all(isinstance(one, list) and len(one) == 2 for one in values):
        low, high = max(one[0] for one in values), min(one[1] for one in values)
        return [low, high] if low <= high else None
    numbers = [one for one in values if isinstance(one, (int, float)) and not isinstance(one, bool)]
    return min(numbers) if len(numbers) == len(values) else None


def _one_outcome(outcomes, name, kind, unit, rule, ids=None, sources=None):
    """The value when every node that runs gives the same one and none of them hangs on something unsettled."""
    sources = sources or _once(source for one in outcomes for source in one.sources)
    ids = ids or list(dict.fromkeys(ident for one in outcomes for ident in one.facts))
    values = [one.value for one in outcomes]
    if None in values or any(value != values[0] for value in values):
        return _undecided(name, kind, values, sources, "Several programs run with different ones.")
    if any(one.hangs_on for one in outcomes):
        return _undecided(name, kind, values, sources, HANGS)
    if len(sources) == 1:
        return _confirmed(name, kind, values[0], unit, sources, ids, {}), None
    return _fact(name, kind, values[0], unit, "set_by_rule", sources) | {"derived_from": {"rule": rule, "facts": ids}}, None


def _confirmed(name, kind, value, unit, sources, ids, read) -> dict:
    changed = {"derived_from": {"rule": CHANGED, "facts": ids}} if "times" in read else {}
    return _fact(name, kind, value, unit, "confirmed", sources) | changed


def _missing(name: str, brick: str) -> dict:
    return {"id": f"missing.{name}", "kind": "missing_role", "about": name, "blocks": "nothing", "closed_by": "person",
            "text": f"The code does not say it where {brick} has it."}


def _undecided(name, kind, values, sources, why):
    """A fact that nobody may use yet: its value is a text that names the choices, so that no program can take it."""
    choices = " or ".join(dict.fromkeys(map(_text, values)))[:200]
    gap = {"id": f"conflict.{name}", "kind": "conflict", "about": name, "blocks": "nothing", "closed_by": "person",
           "text": f"{why} In the code: {choices}"[:300]}
    return _fact(name, kind, choices, None, "conflict", _once(sources)), gap


def _fact(name, kind, value, unit, status, sources) -> dict:
    fact = {"id": name, "kind": kind, "value": value, "status": status, "sources": sources}
    return fact | ({"unit": unit} if unit else {})


def _in_unit(value, read: dict, unit: str):
    """The value in the unit of its kind. None when the kind has a unit and this is no number."""
    if not unit:
        return value
    if isinstance(value, list):
        inner = [_in_unit(one, read, unit) for one in value]
        return None if None in inner else inner
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return round(value * read["times"], 12) if "times" in read else value


def _is_limit(kind: str) -> bool:
    return pages.entry("package:fact_kind", kind)["group"] == "limit"


def _name(part: str, key: str, entry: dict) -> str:
    """Values of joints stand apart: arm.elbow.position_limit. All others are one value of the part."""
    joint = entry["of"].rpartition(".")[0] + "." if entry.get("of", "").endswith(".joint") else ""
    return f"{part}.{joint}{key}"


def _unclear(facts: dict) -> list[dict]:
    """One gap for each thing that neither the parsers nor the models settled."""
    set_elsewhere = {(one.get("package"), one["name"]) for one in facts["facts"] if one["kind"] == "parameter"}
    return [{"id": f"unclear.{one['id']}", "kind": "unreadable_source", "about": one["id"], "blocks": "nothing",
             "closed_by": "person", "text": f"The code does not settle it ({one['why']}). {one['question']}"[:300],
             "source": one["source"]} for one in facts["unclear"]
            if not (one["why"] == "no_value" and (one["package"], one.get("name")) in set_elsewhere)]


def _once(sources) -> list[dict]:
    kept = []
    for one in sources:
        if one not in kept:
            kept.append(one)
    return kept


def _text(value) -> str:
    return "yes" if value is True else "no" if value is False else str(value)
