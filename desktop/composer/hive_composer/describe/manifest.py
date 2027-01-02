"""The robot description: the values of the parts that a brick was found for, each with all its sources.

Nothing is filled in. Where sources differ, the lower limit wins; otherwise the order in which ROS reads settings
decides; otherwise a person does. What nobody settled is a gap.
"""

import textwrap
from collections import Counter

from hive_common import pages

from .. import shapes
from . import disagree, startup
from .body import not_seen

LOWEST, ORDER, CHANGED, RELEASED = "min_of_sources", "launch_order", "read_with_unit", "brick_endpoint"
HANGS = "It hangs on a setting that nobody settled."
ASKED_TIMEOUT_S = 0.5  # site/notes/software/composer.md, "Ground robot command timeout asked for"
# Above this a number is hardly a time-out in seconds: milliseconds start near 100. A guess, for a person to confirm: the
# plan names no bound, and the longest time-out of a base in the collected real robots is 2 s.
SANE_TIMEOUT_S = 2.0
OPEN = "is a required property"  # the bundle is complete only at the end; until then its missing parts are no error


class NotSaved(ValueError):
    """The description breaks a rule. The text says which."""


def describe(facts: dict, matches: dict, library, robot_id: str, body: str, *, told: bool = False) -> dict:
    """The parts of hive.package/v1 that the code settles: inputs, facts and gaps.

    `told`: a person named the kind of body. The matches have to be made from exactly these facts and this library, so nothing of a look-alike gets in."""
    shapes.check("facts", facts)
    shapes.check_against(matches, facts)
    if matches["library_hash"] != library.hash:
        raise NotSaved("The matches were made with another version of the library.")
    entries = {one["id"]: one for one in facts["facts"]}
    results, values, own = [], {}, set()
    for match in filter(shapes.binds, matches["matches"]):
        results.append(interface(facts, match, [entries[ident] for ident in match["interface"]]))
        for at, place in enumerate([match, *match.get("behind", [])]):
            for read in library.bricks[place["brick"]]["reads"]:
                ids = place["reads"].get(shapes.read_key(read), [])
                for ident in ids:
                    name = _name(match["part"], shapes.read_key(read), entries[ident])
                    values.setdefault(name, {}).setdefault(at and (match["role"], at), {})[ident] = (entries[ident], read)
                    if "release" not in library.bricks[place["brick"]] and entries[ident]["kind"] == "parameter":
                        own.add(name)
                if not ids and not at:
                    results.append((None, _missing(f"{match['part']}.{shapes.read_key(read)}", place["brick"])))
        if (role := library.roles[match["role"]])["part"] == "arm" and role["direction"] == "robot_takes":
            results += [one for one in _joints(facts, match, values) if one not in results]
    settled = {name: _along([settle(facts, list(one.values()), name) for one in found.values()],
                            list(dict.fromkeys(ident for one in found.values() for ident in one)))
               for name, found in values.items()}
    results += [_unit_assumed(*one) if name in own else one for name, one in settled.items()]
    found = {fact["id"] for fact, _ in results if fact}
    gaps = {gap["id"]: gap for _, gap in results if gap and (gap["kind"] != "missing_role" or gap["about"] not in found)}
    for part in sorted({one["part"] for one in filter(shapes.binds, matches["matches"])
                        if library.roles[one["role"]]["on_silence"] == "robot_stops"}):
        if gap := _silence(f"{part}.command_timeout", {fact["id"]: fact for fact, _ in results if fact}):
            gaps[gap["id"]] = gap
    inputs = [{key: one[key] for key in ("id", "kind", "path", "content_hash", "commit") if key in one}
              for one in facts["inputs"]]
    return check({"schema": "hive.package/v1", "robot_id": robot_id, "body": body, "inputs": inputs,
                  "facts": [fact for fact, _ in results if fact],
                  "gaps": [*facts["gaps"], *_unclear(facts), *disagree.gaps(facts), *_not_bound(matches), *([] if told else not_seen(facts, body)),
                           *gaps.values()]})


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


def interface(facts: dict, match: dict, entries: list[dict]) -> tuple[dict, dict | None]:
    """A topic, service or action of a match under the name it has once the robot has started.

    The endpoint of a released package stands in no code of the robot: the brick knows it, the robot's lines set it up.
    Where only a launch file starts the package, no fact stands behind it, and the line of the launch file is the source."""
    if endpoint := match.get("endpoint"):
        rule = {"derived_from": {"rule": RELEASED, "facts": [one["id"] for one in entries]}} if entries else {}
        return _fact(f"{match['role']}.{endpoint['kind']}", endpoint["kind"], endpoint["name"], None, "set_by_rule",
                     _once(match["evidence"])) | rule, None
    kind, names = entries[0]["kind"], [startup.names_of(facts, one) for one in entries]
    if None in names:
        return _undecided(f"{match['role']}.{kind}", kind, [one["value"] for one in entries], entries[0]["sources"],
                          "Which program holds it is not known, so a launch file may rename it.")
    return _one_outcome([one for some in names for one in some], f"{match['role']}.{kind}", kind, None, "launch_rename")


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
        gap = _to_test(name, "Only a hint says it, so a test on the robot has to show it.")
        return _fact(name, kind, entries[0]["value"], unit, "unconfirmed", sources) | {"hint": entries[0]["hint"]}, gap
    if None in values or any(one.get("unit", unit) != unit for one in entries):
        return _undecided(name, kind, [one["value"] for one in entries], sources, "It is no number with a unit.")
    if shapes.is_limit(kind) and any(not isinstance(one, list) and one <= 0 for one in values):
        return _undecided(name, kind, values, sources, "A limit of zero or less often means that there is none.")
    ids = [one["id"] for one in entries]
    setting = entries[0]["kind"] == "parameter"
    if setting and startup.left_open(facts, entries):
        return _undecided(name, kind, values, sources, "A launch file sets it to something the code does not show.")
    outcomes = startup.values_of(facts, entries) if setting else None
    if setting and outcomes is not None:
        outcomes = [startup.Outcome(_in_unit(one.value, read, unit) if not one.facts else values[ids.index(one.facts[0])],
                                    one.sources, one.facts, one.hangs_on) for one in outcomes]
        sources = _once([*sources, *(source for one in outcomes for source in one.sources)])
    every = values + [one.value for one in outcomes or []]
    if problem := next((said for one in every if one is not None and (said := shapes.value_problem(kind, one))), None):
        return _undecided(name, kind, every, sources, f"{problem[0].upper()}{problem[1:]}.")
    hanging = any("hangs_on" in one for one in entries) or any(one.hangs_on for one in outcomes or [])
    if None not in every and all(one == every[0] for one in every) and not hanging:
        return _confirmed(name, kind, every[0], unit, sources, ids, read), None
    if shapes.is_limit(kind):
        value = None if None in every else lowest(every)
        if value is None:
            return _undecided(name, kind, every, sources, "The limits do not fit together.")
        said = [*zip(values, (one["sources"] for one in entries)), *((one.value, one.sources) for one in outcomes or [])]
        sources = _once([*(source for number, some in said if number == value for source in some), *sources])
        return _fact(name, kind, value, unit, "set_by_rule", sources) | {"derived_from": {"rule": LOWEST, "facts": ids}}, None
    if outcomes is not None:
        return _one_outcome(outcomes, name, kind, unit, ORDER, ids, sources)
    return _undecided(name, kind, values, sources, HANGS if hanging else "The sources differ.")


def _along(found: list[tuple[dict, dict | None]], ids: list[str]) -> tuple[dict, dict | None]:
    """One limit out of those of all programs that a command passes: each cuts off what is above its own."""
    if len(found) == 1:
        return found[0]
    fact, values = found[0][0], [one["value"] for one, _ in found]
    sources = _once(source for one, _ in found for source in one["sources"])
    value = None if any(gap for _, gap in found) else lowest(values)
    if value is None:
        return _undecided(fact["id"], fact["kind"], values, sources, "The programs that pass the command on do not settle it.")
    sources = _once([*(source for one, _ in found if one["value"] == value for source in one["sources"]), *sources])
    return _fact(fact["id"], fact["kind"], value, fact["unit"], "set_by_rule", sources) | {
        "derived_from": {"rule": LOWEST, "facts": ids}}, None


def _unit_assumed(fact: dict, gap: dict | None) -> tuple[dict, dict | None]:
    """A parameter of the robot's own program carries no unit in the code, so a test on the robot has to show it."""
    if gap or not fact.get("unit"):
        return fact, gap
    text = f"The code gives no unit. Hive reads {_text(fact['value'])} as {fact['unit']}."
    return fact | {"status": "unconfirmed", "hint": text}, _to_test(fact["id"], text)


def _joints(facts: dict, match: dict, values: dict) -> list[tuple[dict | None, dict | None]]:
    """The joints that this command moves, each a fact. What the robot model says about them goes into `values`.

    A joint that turns without end has no range. Several models of one joint are several sources of one value."""
    done, joints = [], startup.joints_of(facts, match)
    if not joints:
        done.append((None, _missing(f"{match['part']}.joint", match["brick"])))
    for name in joints:
        models = [one for one in facts["facts"] if one["kind"] == "joint" and one["value"] == name]
        word = f"{match['part']}.{shapes.fact_id(name, 'joint').rpartition('.')[0]}"
        done.append((_fact(f"{word}.joint", "joint", name, None, "confirmed",
                           _once(source for one in models for source in one["sources"])), None))
        ids = [one["id"] for one in models]
        for kind in ("position_limit", "velocity_limit", "effort_limit"):
            said = {one["id"]: (one, {}) for one in facts["facts"] if one["kind"] == kind and one.get("of") in ids}
            if said:
                values.setdefault(f"{word}.{kind}", {}).setdefault(False, {}).update(said)
            elif kind == "velocity_limit" or kind == "position_limit" and any(one["joint_type"] != "continuous" for one in models):
                done.append((None, _missing(f"{word}.{kind}", "the robot model")))
    return done


def _silence(name: str, facts: dict) -> dict | None:
    """What the owner has to change when nothing stops this base once the commands stop. Zero in any unit is off."""
    fact = facts.get(name)
    gap = {"id": f"unsafe.{name}", "kind": "unsafe_setting", "about": name, "blocks": "all_motion", "closed_by": "robot_owner"}
    if fact is None:
        return gap | {"text": "The code does not show a command time-out: nothing says that the base stops when the commands stop."}
    if not isinstance(fact["value"], (int, float)):
        return gap | {"text": f"The command time-out is not settled, so the base may not stop by itself. In the code: {fact['value']}"[:300]}
    if fact["value"] <= 0:
        return gap | {"text": f"The command time-out is off ({fact['value']}): the base goes on when the commands stop."}
    if fact["value"] > SANE_TIMEOUT_S:
        return gap | {"text": f"The command time-out is {fact['value']}. In seconds, the base would go on for that long once the "
                              f"commands stop, and Hive knows no base with more than {SANE_TIMEOUT_S} s. The owner has to say "
                              "which unit it is, or make it shorter."}
    if fact["value"] <= ASKED_TIMEOUT_S:
        return None
    return {"id": f"slow.{name}", "kind": "calibration_required", "about": name, "blocks": "nothing", "closed_by": "person",
            "text": f"Without commands the base goes on for {fact['value']} s. Hive asks for {ASKED_TIMEOUT_S} s."}


def _to_test(name: str, text: str) -> dict:
    return {"id": f"hint.{name}", "kind": "calibration_required", "about": name, "blocks": "nothing",
            "closed_by": "live_test", "text": text}


def lowest(values: list):
    """The strictest of several limits, whose source goes first in the fact. A range keeps the part that all allow; None when there is none."""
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
    if all(one.hangs_on for one in outcomes):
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


def _name(part: str, key: str, entry: dict) -> str:
    """Values of joints stand apart: arm.elbow.position_limit. All others are one value of the part."""
    joint = entry["of"].rpartition(".")[0] + "." if entry.get("of", "").endswith(".joint") else ""
    return f"{part}.{joint}{key}"


def _not_bound(matches: dict) -> list[dict]:
    """One gap for each role that nothing fills, and one for all the code that no brick fits."""
    gaps = [{"id": one["gap"], "kind": "missing_role" if one["level"] == "L0" else "low_confidence_match",
             "about": one["role"], "text": one["why"], "blocks": "nothing", "closed_by": "person"}
            | ({"source": one["evidence"][0]} if one["evidence"] else {})
            for one in matches["matches"] if not shapes.binds(one)]
    if others := [one["fact"] for one in matches["unmatched"]]:
        more = Counter(one["why"].removeprefix(shapes.NO_BRICK).strip() for one in matches["unmatched"])
        said = "".join(f"For {more[why]} of them: {why} " for why in sorted(more) if why)
        gaps.append({"id": "match.no_brick", "kind": "low_confidence_match", "about": "code that no brick fits",
                     "blocks": "nothing", "closed_by": "person",
                     "text": textwrap.shorten(f"{said}Hive does not use these {len(others)} places: {', '.join(others)}",
                                              300, placeholder=" ...")})
    return gaps


def _unclear(facts: dict) -> list[dict]:
    """One gap for each thing that neither the parsers nor the models settled. Hive uses no battery data, so nobody is asked
    for any."""
    set_elsewhere = {(one.get("package"), one["name"]) for one in facts["facts"] if one["kind"] == "parameter"}
    return [{"id": f"unclear.{one['id']}", "kind": "unreadable_source", "about": one["id"], "blocks": "nothing",
             "closed_by": "person", "text": f"The code does not settle it ({one['why']}). {one['question']}"[:300],
             "source": one["source"]} for one in facts["unclear"]
            if "batter" not in one["id"].lower()
            and not (one["why"] == "no_value" and (one["package"], one.get("name")) in set_elsewhere)]


def _once(sources) -> list[dict]:
    kept = []
    for one in sources:
        if one not in kept:
            kept.append(one)
    return kept


def _text(value) -> str:
    return "yes" if value is True else "no" if value is False else str(value)
