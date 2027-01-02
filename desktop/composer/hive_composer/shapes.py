"""The files that the parts of the Composer hand to each other: facts, role, brick, module and matches.

They stay inside the Composer; what leaves it has its page in contracts/. `check` refuses a file with its first error
and never repairs it. A made-up example of each shape is in tests/shapes/.
"""

import json
import math
import re
from functools import lru_cache
from hashlib import sha256

import rfc8785
from hive_common import pages
from jsonschema import Draft202012Validator

BadShape = pages.BadMessage
SPOT_TYPES = ("text", "number", "yes_no")  # what hive_models.code_readers can ask for
FROM_CODE = ("code_line", "urdf_element", "param_file", "deploy_config")  # calibration and people write the other kinds
SLIDING = {"position_limit": "m", "velocity_limit": "m/s", "effort_limit": "N"}  # the list has the units of a turning joint
ENDPOINTS = ("topic", "service", "action", "parameter", "mavlink_message", "command_input")
DIRECTIONS = {"topic": ("publishes", "subscribes"), "service": ("serves", "calls"), "action": ("serves", "calls"),
              "mavlink_message": ("publishes", "subscribes")}
NEEDS = {"topic": ("message_type", "direction"), "service": ("message_type", "direction"),
         "action": ("message_type", "direction"), "mavlink_message": ("direction",), "parameter": ("name",),
         "joint": ("joint_type",), "position_limit": ("of",), "velocity_limit": ("of",), "effort_limit": ("of",),
         "actuator": ("of",), "qos": ("of",), "stream_rate": ("of",), "encoding": ("of",), "frame": ("of",)}
ABOUT_A_TOPIC = ("qos", "stream_rate", "encoding", "frame")  # their `of` is a topic; of all others it is a joint
ROS_NAME = r"(~/?|/)?[A-Za-z_{][A-Za-z0-9_/{}]*"
ROS_TYPE = r"[A-Za-z][A-Za-z0-9_]*/(msg|srv|action)/[A-Z][A-Za-z0-9]*"
WHY_UNCLEAR = ("variable", "condition", "launch_argument", "prefix", "built_name", "no_value", "other")
LEVELS = ("L4", "L3", "L2", "L1", "L0")
NO_BRICK = "No brick fits it."  # of a place in `unmatched`; what else is to say about it follows
HOW = {"L4": "exact", "L3": "structure", "L2": "meaning"}
OWN_LIMIT = {"speed": "speed_limit", "vertical_speed": "speed_limit", "turn_rate": "turn_rate_limit",
             "acceleration": "acceleration_limit", "deceleration": "acceleration_limit", "tilt": "tilt_limit",
             "altitude": "altitude_limit", "reach": "reach_limit", "joint_position": "position_limit",
             "joint_speed": "velocity_limit", "joint_effort": "effort_limit", "grip_force": "force_limit",
             "grip_width": "gripper_opening"}  # what the robot itself can take; the other quantities are Hive's own margins
FLOORS = ("wall_distance", "ceiling_distance", "clearance", "stop_distance")  # here the larger number is the stricter one
SHOWN_BY = {"color_camera": "encoding", "depth_camera": "encoding"}  # the message type of both is the same
WORD, ID, DOTTED = r"^[a-z][a-z0-9_]*$", r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$", r"^[a-z][a-z0-9_.]*$"
HASH, COMMIT = r"^sha256:[0-9a-f]{64}$", r"^[0-9a-f]{40}$"

TEXT, BOOL, NUMBER = {"type": "string", "minLength": 1}, {"type": "boolean"}, {"type": "number"}
SENTENCE = {"type": "string", "minLength": 1, "maxLength": 300}
SOURCE = {"type": "object"}  # its page is hive.source/v1; _sources() checks it


def _word(pattern: str) -> dict:
    return {"type": "string", "pattern": pattern}


def _one_of(*words) -> dict:
    return {"enum": list(words)}


def _many(item: dict, least: int = 0) -> dict:
    return {"type": "array", "items": item, "minItems": least}


def _form(needed: dict, optional: dict | None = None) -> dict:
    return {"type": "object", "additionalProperties": False, "required": list(needed),
            "properties": needed | (optional or {})}


def _list(name: str) -> dict:
    return {"enum": pages.values(name)}


def _facts_form() -> dict:
    kind = _list("package:fact_kind")
    value = {"type": ["number", "string", "boolean", "array"],
             "items": {"type": ["number", "string", "array"], "items": NUMBER}}
    about = {"package": TEXT, "message_type": TEXT, "direction": TEXT, "name": TEXT, "node": TEXT, "node_path": TEXT,
             "joint_type": TEXT, "parent": TEXT, "child": TEXT, "axis": _many(NUMBER, 3), "commands": _many(TEXT), "states": _many(TEXT),
             "hardware": _many(TEXT), "of": _word(ID), "hangs_on": _many(_word(ID), 1)}
    entry = _form({"id": _word(DOTTED), "kind": _list("onboarding:input_kind"), "path": TEXT, "content_hash": _word(HASH)},
                  {"repository": TEXT, "commit": _word(COMMIT),
                   "recipe": _form({"made_from": _many(_word(DOTTED), 1), "program": TEXT, "version": TEXT,
                                    "arguments": {"type": "object", "additionalProperties": {"type": "string"}}},
                                   {"ros_distro": TEXT, "image": _word(HASH)})})
    package = _form({"name": TEXT, "version": TEXT, "depends": _many(_form({"name": TEXT, "tag": TEXT, "source": SOURCE})),
                     "programs": _many(_form({"name": TEXT, "files": _many(TEXT, 1), "source": SOURCE})), "source": SOURCE},
                    {"license": TEXT})
    node = _form({"id": _word(DOTTED), "what": _one_of("node", "component", "include"), "source": SOURCE,
                  "settings": _many(_form({"source": SOURCE}, {"name": TEXT, "value": value, "file": TEXT})),
                  "renames": _many(_form({"from": TEXT, "to": TEXT, "source": SOURCE},
                                         {"node": TEXT}))},  # it holds only for the node of this name
                 {"package": TEXT, "program": TEXT, "name": TEXT, "namespace": TEXT, "arguments": _many(TEXT, 1),
                  "file": TEXT,
                  "hangs_on": _many(_word(ID), 1)})
    fact = _form({"id": _word(ID), "kind": kind, "value": value, "status": _one_of("confirmed", "unconfirmed"),
                  "sources": _many(SOURCE)}, about | {"unit": TEXT, "hint": SENTENCE})
    unclear = _form({"id": _word(ID), "package": TEXT, "type": _one_of(*SPOT_TYPES), "files": _many(TEXT, 1),
                     "question": TEXT, "why": _one_of(*WHY_UNCLEAR), "source": SOURCE},
                    {k: v for k, v in about.items() if k != "package"})
    return _form({"robot": TEXT, "inputs": _many(entry, 1), "packages": _many(package), "facts": _many(fact),
                  "launch_nodes": _many(node), "unclear": _many(unclear), "gaps": _many({"type": "object"})},
                 {"picked": {"const": True}})  # the launch nodes are those of a chosen setup, expanded or not


def _role_form() -> dict:
    return _form({"id": _word(ID), "part": _list("package:part_kind"), "what": SENTENCE,
                  "direction": _one_of("robot_takes", "robot_gives"),
                  "units": {"type": "object", "additionalProperties": TEXT}, "frame": {"type": ["string", "null"]},
                  "rate_hz": {"type": ["array", "null"], "items": NUMBER, "minItems": 2, "maxItems": 2},
                  "on_silence": _one_of("robot_stops", "robot_holds", "keeps_going", "not_a_command"),
                  "needs": _many(_word(ID)), "written_in": _many(TEXT, 1)})


def _clause_form() -> dict:
    """One line of a recognizer: an entry of the facts file that must be there, with these words in these fields.

    $name inside a word stands for any text, the same one in every clause: "$controller.type" and then "$controller".
    {"like": …} is a pattern for the whole word, {"one_of": […]} a choice. For a list, one of its entries has to fit.
    {"lacks": …} is for a value in `never`: no entry of the list fits this pattern, or nobody knows the list.

    `program` in a fact is the program that the entry stands in, as package/program, `file` a file that says it, `arm` says that its value names the
    joints of an arm, `export` that the flight controller itself says it, and `unnamed` that the name of the topic may be open: see
    library/recognize.py."""
    word = {"anyOf": [TEXT, BOOL, _form({"like": TEXT}), _form({"one_of": _many(TEXT, 1)})]}
    inner = {"depends": ("name", "tag"), "programs": ("name", "files"), "settings": ("name", "value", "file"),
             "renames": ("from", "to")}
    value = {"anyOf": [word, _form({"lacks": TEXT})]}
    nested = {name: _form({}, dict.fromkeys(keys, word) | ({"value": value} if "value" in keys else {})) | {"minProperties": 1}
              for name, keys in inner.items()}
    fields = {"facts": dict.fromkeys(("id", "value", "package", "message_type", "direction", "name", "node", "joint_type",
                                      "parent", "child", "commands", "states", "of", "program", "file"), word)
              | {"value": {"anyOf": [value, NUMBER]}, "kind": _list("package:fact_kind"), "arm": {"type": "boolean"}, "export": {"const": True},
                 "unnamed": {"const": True}},
              "packages": {"name": word, "version": word, "depends": nested["depends"], "programs": nested["programs"]},
              "launch_nodes": dict.fromkeys(("what", "package", "program", "name", "namespace", "arguments", "file"), word)
              | {"settings": nested["settings"], "renames": nested["renames"]}}
    return {"type": "object", "required": ["in"], "properties": {"in": _one_of(*fields)}, "minProperties": 2,
            "allOf": [{"if": {"properties": {"in": {"const": name}}},
                       "then": {"properties": {"in": True} | keys, "additionalProperties": False}}
                      for name, keys in fields.items()]}


APPROVED = {"anyOf": [{"type": "null"}, _form({"by": TEXT, "at": NUMBER, "hash": _word(HASH)})]}


def _brick_form() -> dict:
    clause = _clause_form()
    seen = _form({"repository": TEXT, "commit": _word(COMMIT), "license": TEXT, "file": TEXT,
                  "lines": {"type": "array", "items": {"type": "integer", "minimum": 1}, "minItems": 2, "maxItems": 2}})
    read = _form({"fact": _list("package:fact_kind"), "from": clause, "unit": {"type": ["string", "null"]}},
                 {"name": _word(WORD), "times": {"type": "number", "exclusiveMinimum": 0}, "why": SENTENCE})
    return _form({"id": _word(ID), "role": _word(ID), "bodies": _many(_body(), 1), "what": SENTENCE,
                  "recognizer": _form({"interface": clause, "context": _many(clause, 1), "never": _many(clause)}),
                  "reads": _many(read), "modules": _many(_word(WORD)), "safe_test": SENTENCE, "seen_in": _many(seen, 1),
                  "versions": _form({}, {"ros_distro": _many(TEXT, 1), "firmware": _many(TEXT, 1)}), "approved": APPROVED},
                 {"conversion": TEXT, "release": _form({"package": TEXT, "versions": TEXT}),
                  "endpoint": _form({"kind": _one_of(*ENDPOINTS), "name": TEXT, "source": seen},
                                    {"message_type": TEXT, "direction": TEXT, "takes": TEXT})})


def _module_form() -> dict:
    term = {"$ref": "#/$defs/term"}
    margin = {"type": "number", "exclusiveMinimum": 0}
    terms = {"anyOf": [_word(ID), _form({"margin": margin, "unit": TEXT, "stated_in": TEXT}),
                       _form({"lowest_of": _many(term, 2)}), _form({"highest_of": _many(term, 2)}),
                       _form({"share": margin | {"maximum": 1}, "of": term})]}
    setting = _form({"name": _word(WORD), "unit": TEXT, "value": term},
                    {"fills": _many(_form({"param": _word(WORD), "as": _one_of("minimum", "maximum")},
                                          {"negative": BOOL}), 1)})
    stream = {"kind": _list("package:stream_kind"), "needs": _many(_list("package:fact_kind")), "proof": BOOL}
    seat = {"carried_by": _one_of("arm")}  # where the camera has to sit
    return _form({"id": _word(WORD), "skill": _list("package:skill"), "bodies": _many(_body(), 1),
                  "roles": _many(_form({"role": _word(ID), "min_level": _one_of("L4", "L3", "L2")},
                                       {"or": _many(_word(ID), 1)})),  # any one of them does
                  "streams": _many(_form(stream, seat | {"or": _many(_form(stream, seat), 1)} | {"message": _word(r"^[A-Z][A-Z0-9_]*$")})),
                  "settings": _many(setting), "card": {"type": "object"}, "hazard": _one_of("none", "moving", "contact"),
                  "safe_test": _form({"kind": _list("onboarding:test_kind"), "tier": _one_of(1, 2, 3), "what": SENTENCE,
                                      "checks": _many(_word(ID))}),
                  "limits": _many(_form({"quantity": _list("package:limit_quantity"), "setting": _word(WORD)},
                                         {"as": _one_of("minimum", "maximum")})),
                  "uses": _many(_form({"name": TEXT, "version": TEXT, "license": TEXT, "link": TEXT})),
                  "approved": APPROVED}) | {"$defs": {"term": terms}}


def _matches_form() -> dict:
    tried = _form({"how": _one_of(*HOW.values()), "brick": _word(ID), "fits": BOOL, "why": SENTENCE})
    reads = {"type": "object", "propertyNames": _word(DOTTED), "additionalProperties": _many(_word(ID), 1)}
    # Where the interface passes its commands on: the limits of the programs that come after it.
    behind = _form({"brick": _word(ID), "interface": _many(_word(ID), 1), "reads": reads})
    reader = _form({"model": TEXT, "brick": {"type": ["string", "null"]}, "sources": _many(SOURCE), "quotes_stand": BOOL})
    match = _form({"role": _word(ID), "part": _word(WORD), "level": _one_of(*LEVELS), "why": SENTENCE,
                   "brick": {"type": ["string", "null"]}, "interface": _many(_word(ID)), "evidence": _many(SOURCE),
                   "tried": _many(tried), "reads": reads},
                  {"release": _form({"package": TEXT, "version": TEXT}, {"ros_distro": TEXT}), "endpoint": _form({"kind": _one_of(*ENDPOINTS), "name": TEXT}, {"message_type": TEXT, "direction": TEXT}),
                   "readers": _many(reader), "counter_example": _form({"model": TEXT, "broke_it": BOOL, "why": SENTENCE}),
                   "behind": _many(behind, 1), "confirmed": _form({"by": TEXT, "at": NUMBER}), "gap": _word(DOTTED)})
    return _form({"robot": TEXT, "facts_hash": _word(HASH), "library_hash": _word(HASH), "drafts": BOOL,
                  "matches": _many(match), "unmatched": _many(_form({"fact": _word(ID), "why": SENTENCE}))})


def _body() -> dict:
    return {"enum": ["wheeled_base_with_arm", "wheeled_base", "multirotor", "fixed_arm"]}  # hive.package/v1 `body`


@lru_cache
def _judge(shape: str) -> Draft202012Validator:
    forms = {"facts": _facts_form, "role": _role_form, "brick": _brick_form, "module": _module_form,
             "matches": _matches_form}
    return Draft202012Validator(forms[shape]())


def check(shape: str, message):
    """Returns the message when it fits its shape (facts, role, brick, module or matches), else BadShape, first error."""
    wrong = next(iter(_judge(shape).iter_errors(message)), None)
    if wrong is not None:
        raise BadShape(f"{wrong.json_path}: {wrong.message}")
    if not _finite(message):
        raise BadShape("A number is not finite, and no limit can be compared with it")
    rules = {"facts": _facts_rules, "role": _role_rules, "brick": _brick_rules, "module": _module_rules,
             "matches": _match_rules}
    if problem := next(rules[shape](message), None):
        raise BadShape(problem)
    return message


def _finite(part) -> bool:
    if isinstance(part, dict | list):
        return all(map(_finite, part.values() if isinstance(part, dict) else part))
    return not isinstance(part, float) or math.isfinite(part)


# The rules that a form cannot say. Each is a generator of errors.

def _facts_rules(facts):
    inputs = [one["id"] for one in facts["inputs"]]
    yield from _twice("inputs", inputs)
    for one in facts["inputs"]:
        for origin in one.get("recipe", {}).get("made_from", []):
            if origin not in inputs:
                yield f"inputs {one['id']}: it is made from {origin!r}, which is no input"
    entries = [("facts", one) for one in facts["facts"]] + [("unclear", one) for one in facts["unclear"]]
    ids = [one["id"] for _, one in entries]
    yield from _twice("facts and unclear", ids)
    for where in ("launch_nodes", "gaps"):
        yield from _twice(where, [one.get("id") for one in facts[where]])
    known, kinds = set(ids), {one["id"]: one.get("joint_type") for _, one in entries}
    open_ones = {one["id"] for one in facts["unclear"]}
    for where, one in entries + [("launch_nodes", node) for node in facts["launch_nodes"]]:
        for other in one.get("hangs_on", []):
            if other not in open_ones:
                yield f"{where} {one['id']}: it hangs on {other!r}, which is not unclear"
        if "of" in one and one["of"] not in known:
            yield f"{where} {one['id']}: it names {one['of']!r}, which is in neither list"
    for where, one in entries:
        yield from _entry_rules(where, one, one["id"].rpartition(".")[2], kinds.get(one.get("of")))
    for node in facts["launch_nodes"]:
        needed = {"file"} if node["what"] == "include" else {"package", "program"}
        if not needed <= set(node) and "hangs_on" not in node:
            yield f"launch_nodes {node['id']}: {' or '.join(sorted(needed))} is missing and hangs_on does not say why"
    for where, one in _with_sources(facts):
        yield from _sources(where, one, inputs)
    for gap in facts["gaps"]:
        yield from (f"gaps {gap.get('id')}: {wrong}" for wrong in pages.errors(gap, "hive.gap/v1"))


def _entry_rules(where, one, kind, joint_type):
    here = f"{where} {one['id']}"
    if kind not in pages.values("package:fact_kind") or one.get("kind", kind) != kind:
        yield f"{here}: the last word of the id is not its kind"
        return
    for field in NEEDS.get(kind, ()):
        if field not in one and where == "facts":
            yield f"{here}: a {kind} needs {field}"
    if "direction" in one and one["direction"] not in DIRECTIONS.get(kind, ()):
        yield f"{here}: {one['direction']!r} is no direction of a {kind}"
    if "message_type" in one and kind != "mavlink_message" and not re.fullmatch(ROS_TYPE, one["message_type"]):
        yield f"{here}: {one['message_type']!r} is not written as package/msg/Type"
    if "of" in one and one["of"].rpartition(".")[2] != ("topic" if kind in ABOUT_A_TOPIC else "joint"):
        yield f"{here}: a {kind} is not about {one['of']}"
    if where == "unclear":
        return
    if problem := value_problem(kind, one["value"]):
        yield f"{here}: {problem}, not {one['value']!r}"
    unit = SLIDING.get(kind) if joint_type == "prismatic" else None
    unit = unit or pages.entry("package:fact_kind", kind).get("unit")
    if one.get("unit") != unit and (unit or "unit" in one):
        yield f"{here}: the unit of a {kind} is {unit or 'left out'}, not {one.get('unit')!r}"
    if one["status"] == "confirmed" and not one["sources"]:
        yield f"{here}: no source, no fact"
    if one["status"] == "unconfirmed" and "hint" not in one:
        yield f"{here}: an unconfirmed fact needs the hint it comes from"


def value_problem(kind: str, value) -> str | None:
    """Why this cannot be the value of a fact of this kind, or None."""
    entry = pages.entry("package:fact_kind", kind)
    if kind in ("topic", "service", "action"):
        return None if isinstance(value, str) and re.fullmatch(ROS_NAME, value) else f"the value of a {kind} is a ROS name"
    if kind in ("link", "joint", "frame", "actuator", "encoding", "mavlink_message"):
        return None if isinstance(value, str) and value.strip() else f"the value of a {kind} is a name"
    if kind == "position_limit" or kind == "altitude_limit" and isinstance(value, list):
        pair = isinstance(value, list) and len(value) == 2 and all(map(_is_number, value))
        return None if pair and value[0] <= value[1] else f"a {kind} goes from low to high"
    if kind == "command_timeout":  # zero and less mean that it is off
        return None if _is_number(value) else f"a {kind} is one number"
    if entry["group"] == "limit":
        return None if _is_number(value) and value >= 0 else f"a {kind} is a number and not negative"
    if entry.get("unit") and not all(map(_is_number, value if isinstance(value, list) else [value])):
        return f"a {kind} is in {entry['unit']} and needs numbers"
    return None


def _is_number(value) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _with_sources(facts):
    for where in ("packages", "facts", "launch_nodes", "unclear"):
        for one in facts[where]:
            name = f"{where} {one.get('id') or one['name']}"
            yield name, one.get("sources") or ([one["source"]] if "source" in one else [])
            for inner in ("depends", "programs", "settings", "renames"):
                yield f"{name} {inner}", [entry["source"] for entry in one.get(inner, [])]


def _sources(where, sources, inputs=None):
    for source in sources:
        if wrong := pages.errors(source, "hive.source/v1"):
            yield f"{where}: source {wrong[0]}"
        elif source["kind"] == "person_choice":
            continue  # a person who chose between two readings: it names no file, and hive.source/v1 asks who and when
        elif source["kind"] not in FROM_CODE:
            yield f"{where}: the Composer never writes a source of the kind {source['kind']}"
        elif inputs is not None and source["input"] not in inputs:
            yield f"{where}: its source names {source['input']!r}, which is no input"
        elif not source.get("quote", "x").strip() or (lines := source.get("lines", [1, 1]))[0] > lines[1]:
            yield f"{where}: its source has no text, or its lines go backwards"
        elif re.match(r"[/\\]|[A-Za-z]:|(.*[/\\])?\.\.([/\\]|$)", source.get("file", "")):
            yield f"{where}: the file {source['file']!r} of its source is outside of the copy"


def _role_rules(role):
    yield from _no_battery(role)
    if role["rate_hz"] and not 0 < role["rate_hz"][0] <= role["rate_hz"][1]:
        yield f"{role['id']}: the rate goes from low to high"
    if (role["direction"] == "robot_gives") != (role["on_silence"] == "not_a_command"):
        yield f"{role['id']}: only what the robot gives is not_a_command"


def _brick_rules(brick):
    yield from _no_battery(brick)
    found = brick["recognizer"]
    if not any(_says_something(word) for clause in found["context"] for word in _telling(clause)):
        yield f"{brick['id']}: a message type alone decides nothing, the context needs a name"
    for pattern in _patterns(brick["recognizer"]) + _patterns(brick["reads"]):
        if problem := _pattern_problem(pattern):
            yield f"{brick['id']}: the pattern {pattern!r} {problem}"
    for clause in (found["interface"], *found.get("never", [])):
        if "unnamed" in clause:
            yield f"{brick['id']}: only the context may take a topic without a name"
    for clause in (found["interface"], *found["context"], *(one["from"] for one in brick["reads"])):
        if any(isinstance(word, dict) and "lacks" in word for word in _words(clause)):
            yield f"{brick['id']}: only what is never there may ask for what a list lacks"
    for clause in found["context"]:
        if "unnamed" in clause and (clause.get("kind") != "topic" or not {"message_type", "direction", "program"} <= set(clause)
                                    or _variables({"value": clause.get("value", "")})):
            yield f"{brick['id']}: a topic without a name counts only with its type, its direction and its program"
    bound = _variables(found["interface"]) | set().union(*map(_variables, found["context"]))
    interface = found["interface"]
    shown = interface["in"] == "facts" and interface.get("kind") in ENDPOINTS and interface["kind"] != "parameter"
    if not shown and "endpoint" not in brick:
        yield f"{brick['id']}: its interface is no topic, service or action, so it has to name the endpoint of the release"
    if "endpoint" in brick:
        if "release" not in brick:
            yield f"{brick['id']}: only a released package has an endpoint that the robot's code does not show"
        if "takes" in brick["endpoint"] and interface["in"] != "launch_nodes":
            yield f"{brick['id']}: only a program that a launch file starts takes what another one of its role gives"
        if loose := _variables(brick["endpoint"]) - bound:
            yield f"{brick['id']}: nothing binds {min(loose)} of the endpoint"
    ways = {}
    for read in brick["reads"]:
        unit = pages.entry("package:fact_kind", read["fact"]).get("unit") or None
        if any(_says_something(word) for word in _words(read["from"], "value")):
            yield f"{brick['id']}: it says where to read {read['fact']}, never the value"
        if not _variables(read["from"]) & bound:
            yield f"{brick['id']}: {read['fact']} is read from any program, not from the one that was found"
        if read["unit"] != unit and "times" not in read:
            yield f"{brick['id']}: {read['fact']} is in {unit}; a value in {read['unit']} needs times"
        if "times" in read and "why" not in read:
            yield f"{brick['id']}: {read['fact']} is multiplied and nobody says why"
        way = (read["unit"], read.get("times", 1))
        if ways.setdefault(read_key(read), way) != way:
            yield f"{brick['id']}: {read_key(read)} is read in two units; give one of them a name"


def _telling(clause: dict) -> list:
    """The words of a clause that can tell one robot from another: not its kind, type or direction."""
    return _words({key: word for key, word in clause.items() if key not in ("in", "kind", "message_type", "direction", "what")})


def _words(part, only: str | None = None) -> list:
    """The words of a clause, those of its inner lists too; with `only` just those of that field."""
    found = []
    for key, word in part.items():
        if isinstance(word, dict) and not set(word) & {"like", "one_of", "lacks"}:
            found += _words(word, only)
        elif key != "in" and only in (None, key):
            found.append(word)
    return found


def _says_something(word) -> bool:
    """False for "$package" and for a pattern that fits any text."""
    if isinstance(word, str):
        return bool(re.search(r"\w", re.sub(r"\$[a-z_]+", "", word)))
    if isinstance(word, dict) and "like" in word and not _pattern_problem(word["like"]):
        return not all(re.fullmatch(word["like"], text) for text in ("Zq7_k", "/zq/7k"))
    return True


def _patterns(part) -> list[str]:
    if isinstance(part, dict):
        return list(part.values()) if set(part) in ({"like"}, {"lacks"}) else [one for inner in part.values() for one in _patterns(inner)]
    return [one for inner in part for one in _patterns(inner)] if isinstance(part, list) else []


def _pattern_problem(pattern: str) -> str | None:
    try:
        re.compile(pattern)
    except re.error as wrong:
        return f"is no pattern: {wrong}"
    if re.search(r"\)[*+{]", pattern) or len(re.findall(r"[*+{]", pattern)) > 4:
        return "repeats a group or repeats too often, so it may never end"
    return None


def _module_rules(module):
    yield from _no_battery(module)
    settings = {one["name"]: one for one in module["settings"]}
    yield from _twice(f"{module['id']} settings", [one["name"] for one in module["settings"]])
    for one in module["settings"]:
        try:
            if (unit := unit_of(one["value"])) != one["unit"]:
                yield f"{module['id']}: {one['name']} is in {one['unit']}, but its value is in {unit}"
        except BadShape as wrong:
            yield f"{module['id']}: {one['name']}: {wrong}"
        for fill in one.get("fills", []):
            if fill["param"] not in module["card"].get("params", {}).get("properties", {}):
                yield f"{module['id']}: {one['name']} fills {fill['param']!r}, which is no parameter of the card"
    for limit in module["limits"]:
        yield from (f"{module['id']}: the limit {limit['quantity']} {problem}"
                    for problem in _limit_problems(limit, settings.get(limit["setting"])))
    yield from _unbounded(module)
    for stream in (one for wanted in module["streams"] for one in (wanted, *wanted.get("or", ()))):
        if SHOWN_BY.get(stream["kind"], "") not in ["", *stream["needs"]]:
            yield f"{module['id']}: only the {SHOWN_BY[stream['kind']]} shows that a picture is of a {stream['kind']}"
    later = {"skill", "state", "needs_streams", "proof_streams", "limits"}
    if early := later & set(module["card"]):
        yield f"{module['id']}: configure fills {min(early)} of the card, not the module"
    card = module["card"] | {"skill": module["skill"], "state": "granted_pending_test", "needs_streams": [],
                             "proof_streams": [], "limits": []}
    yield from (f"{module['id']} card {wrong}" for wrong in pages.errors(card, "hive.skill_card/v1"))
    moves = card.get("motion_class") not in ("none", "safety")
    if moves != (module["hazard"] != "none") or card.get("contact") != (module["hazard"] == "contact"):
        yield f"{module['id']}: hazard, motion_class and contact do not fit together"
    if moves and module["safe_test"]["tier"] == 1:
        yield f"{module['id']}: a skill that moves needs a test of tier 2 or 3"
    if moves and not (module["roles"] and module["limits"]):
        yield f"{module['id']}: a skill that moves needs a role and a limit"


def _limit_problems(limit: dict, setting: dict | None):
    quantity = limit["quantity"]
    if setting is None:
        yield "names no setting"
        return
    if setting["unit"] != (unit := pages.entry("package:limit_quantity", quantity)["unit"]):
        yield f"is in {unit}, not in {setting['unit']}"
    lowest = side_of(limit) == "minimum"
    if ("lowest_of" if lowest else "highest_of") in _joins(setting["value"]):
        yield "takes the looser of two numbers"
    own = OWN_LIMIT.get(quantity)
    if own and not lowest and own not in {one.rpartition(".")[2] for one in terms_of(setting["value"])}:
        yield f"needs the {own} of the robot; without it nothing says what the robot can take"


def roles_of(need: dict) -> list[str]:
    """The roles of which a module needs one, the one that it likes best first."""
    return [need["role"], *need.get("or", ())]


def _joins(term) -> set[str]:
    if not isinstance(term, dict):
        return set()
    return set(term) | {word for inner in term.values() for one in (inner if isinstance(inner, list) else [inner])
                        for word in _joins(one)}


def _unbounded(module):
    """Every plain number the agent may choose gets its bounds from the robot. A pose is checked with its path."""
    filled = {(fill["param"], fill["as"]) for one in module["settings"] for fill in one.get("fills", [])}
    for name, form in module["card"].get("params", {}).get("properties", {}).items():
        if not isinstance(form, dict) or form.get("type") not in ("number", "integer"):
            continue
        lowest = form.get("minimum", form.get("exclusiveMinimum", -1))
        if (name, "maximum") not in filled or (lowest < 0 and (name, "minimum") not in filled):
            yield f"{module['id']}: no setting bounds {name} on both sides"


def _match_rules(found):
    yield from _twice("matches", [f"{one['part']} {one['role']}" for one in found["matches"]])
    yield from _twice("unmatched", [one["fact"] for one in found["unmatched"]])
    for ident in sorted({one["fact"] for one in found["unmatched"]} & {i for m in found["matches"] for i in m["interface"]}):
        yield f"unmatched: {ident} is the interface of a match"
    for one in found["matches"]:
        here, level = f"{one['part']} {one['role']}", one["level"]
        yield from _sources(here, one["evidence"])
        for reader in one.get("readers", []):
            yield from _sources(here, reader["sources"])
            if reader["quotes_stand"] and not reader["sources"]:
                yield f"{here}: {reader['model']} quotes nothing, so no quote stands"
        after = [key for place in one.get("behind", []) for key in place["reads"]]
        for key in [*one["reads"], *after]:
            if key.count(".") > 1 or key.rpartition(".")[2] not in pages.values("package:fact_kind"):
                yield f"{here}: {key!r} is no kind of fact"
        if other := next((key for key in after if not is_limit(key)), None):
            yield f"{here}: of the programs behind it only the limits count, not {other}"
        ways = {(t["how"], t["brick"], t["fits"]) for t in one["tried"]}
        if both := next((way for way in sorted(ways) if way[2] and (*way[:2], False) in ways), None):
            yield f"{here}: by {both[0]} the brick {both[1]} fits and does not fit"
        if level in ("L4", "L3", "L2"):
            if not one["brick"] or not one["evidence"] or not (one["interface"] or "endpoint" in one):
                yield f"{here}: {level} needs a brick, an interface and evidence"
            if not any(t["fits"] and t["how"] == HOW[level] and t["brick"] == one["brick"] for t in one["tried"]):
                yield f"{here}: {level} needs a try by {HOW[level]} that fits the brick"
        elif one["reads"] or "behind" in one:
            yield f"{here}: {level} names no brick for sure, so it reads nothing"
        if (level == "L4") != ("release" in one):
            yield f"{here}: L4 names the released package and its version, and only L4 does"
        if level == "L2":
            readers = one.get("readers", [])
            agree = all(r["brick"] == one["brick"] and r["quotes_stand"] for r in readers)
            if len({r["model"] for r in readers}) < 2 or not agree:
                yield f"{here}: L2 needs two different models that name the same brick, with quotes that stand"
            if one.get("counter_example", {"broke_it": True})["broke_it"]:
                yield f"{here}: L2 needs a counter-example question that did not break it"
        elif "confirmed" in one:
            yield f"{here}: a person confirms L2 only"
        if not binds(one) and "gap" not in one:
            yield f"{here}: it does not bind, so it names its gap"


def _twice(where, ids):
    for one in sorted({str(one) for one in ids if ids.count(one) > 1}):
        yield f"{where}: {one} stands there twice"


def about_battery(unclear: dict) -> bool:
    """Whether an open question is about a battery. No program of Hive reads such data (AGENTS.md)."""
    words = f"{unclear['id']} {unclear['question']} {unclear.get('message_type')}"  # an id is in small letters, the name in the question not
    return bool(re.search(r"(?i:batter)|(?<![A-Za-z])(?i:bms)(?![gG])|Bms|BMS(?!G)", words))


def _no_battery(message):
    if "battery" in json.dumps({key: value for key, value in message.items() if key != "seen_in"}).lower():
        yield f"{message['id']}: Hive does not track batteries"


def _variables(part) -> set[str]:
    return set(re.findall(r"\$[a-z_]+", json.dumps(part)))


# What the others need besides the check.

def binds(match: dict) -> bool:
    """L4 and L3 bind. L2 binds once a person has confirmed it. Nothing else does."""
    return match["level"] in ("L4", "L3") or match["level"] == "L2" and "confirmed" in match


def unit_of(term) -> str:
    """The unit of a module's term. Every limit in lowest_of has to have the same one."""
    if isinstance(term, str):
        kind = term.rpartition(".")[2]
        if kind not in pages.values("package:fact_kind") or not (unit := pages.entry("package:fact_kind", kind).get("unit")):
            raise BadShape(f"{term} is no fact with a unit")
        return unit
    if "margin" in term:
        return term["unit"]
    if "share" in term:
        return unit_of(term["of"])
    units = {unit_of(one) for one in term.get("lowest_of") or term["highest_of"]}
    if len(units) > 1:
        raise BadShape(f"one term mixes {' and '.join(sorted(units))}")
    return units.pop()


def terms_of(term) -> list[str]:
    """The facts of the robot that a module's term works with."""
    if isinstance(term, str):
        return [term]
    inner = term.get("lowest_of") or term.get("highest_of") or ([term["of"]] if "share" in term else [])
    return [one for part in inner for one in terms_of(part)]


def is_limit(key: str) -> bool:
    """Whether a value with this name, such as base.speed_limit, is a limit: of two the stricter one counts."""
    return pages.entry("package:fact_kind", key.rpartition(".")[2])["group"] == "limit"


def side_of(limit: dict) -> str:
    """Whether a module's limit is the lowest or the highest allowed value."""
    return limit.get("as") or ("minimum" if limit["quantity"] in FLOORS else "maximum")


def bound(limits: list[dict], part: str, quantity: str, skill: str | None = None, side: str = "max") -> float | None:
    """The strictest bound of the limits table that holds for this skill, or for hand driving when none is named.

    Joint positions have a row for each joint, named in its id, so they are not asked for here."""
    if quantity == "joint_position":
        raise ValueError("Every joint has a range of its own: take the row arm.<joint>.joint_position.")
    found = [row[side] for row in limits if row["quantity"] == quantity and side in row
             and row["applies_to"].partition("/")[2] == part and ("skills" not in row or skill in row["skills"])]
    return (min if side == "max" else max)(found, default=None)


def read_key(read: dict) -> str:
    """The name of a value that a brick reads: speed_limit, or vertical.speed_limit when the read has a name."""
    return f"{read['name']}.{read['fact']}" if "name" in read else read["fact"]


def check_against(found: dict, facts: dict) -> dict:
    """The matches fit exactly these facts: made from them, and every fact and input they name is there."""
    check("matches", found)
    if found["facts_hash"] != content_hash(facts):
        raise BadShape("The matches were made from other facts, perhaps of another robot")
    settled = {one["id"] for one in facts["facts"] if one["status"] == "confirmed" and "hangs_on" not in one}
    known, inputs = {one["id"] for one in facts["facts"]}, [one["id"] for one in facts["inputs"]]
    if strange := next((one["fact"] for one in found["unmatched"] if one["fact"] not in known), None):
        raise BadShape(f"unmatched: {strange!r} is no fact")
    for one in found["matches"]:
        here = f"{one['part']} {one['role']}"
        after = one.get("behind", [])
        for ident in [*one["interface"], *(ident for place in after for ident in place["interface"])]:
            if ident not in (settled if binds(one) else known):
                raise BadShape(f"{here}: the interface {ident!r} is no settled fact")
        for ident in (ident for place in (one, *after) for ids in place["reads"].values() for ident in ids):
            if ident not in known:
                raise BadShape(f"{here}: it reads {ident!r}, which is no fact")
        if wrong := next(_sources(here, one["evidence"], inputs), None):
            raise BadShape(wrong)
    return found


def content_hash(thing) -> str:
    """The hash of a file, brick or module without its approval, as canonical JSON (RFC 8785).

    The order of the lists in a facts file says nothing, so it does not change the hash."""
    content = {k: v for k, v in thing.items() if k != "approved"} if isinstance(thing, dict) else thing
    if isinstance(content, dict) and {"facts", "launch_nodes"} <= set(content):
        content = _in_order(content)
    return "sha256:" + sha256(rfc8785.dumps(content)).hexdigest()


def is_approved(thing: dict) -> bool:
    """A person approved exactly this brick or module. A change afterwards makes it a draft again."""
    return bool(thing["approved"]) and thing["approved"]["hash"] == content_hash(thing)


def fact_id(name: str, kind: str, taken=()) -> str:
    """`/cmd_vel` and topic make cmd_vel.topic. When that id is taken it gets a number: cmd_vel_2.topic."""
    word = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    word = word if re.match(WORD, word) else f"x_{word}".rstrip("_")
    number, found = 1, f"{word}.{kind}"
    while found in taken:
        number += 1
        found = f"{word}_{number}.{kind}"
    return found


def write(facts: dict) -> str:
    """The text of a facts file. The same facts always give the same text."""
    return json.dumps(_in_order(check("facts", facts)), indent=1, ensure_ascii=False, sort_keys=True) + "\n"


def _in_order(facts: dict) -> dict:
    def place(one):
        return one["id"] if "id" in one else (one["name"], one["source"]["input"], one["source"]["file"])
    return {key: sorted(value, key=place) if isinstance(value, list) else value for key, value in facts.items()}


def spots(facts: dict, input_id: str, public: list[str]) -> dict | None:
    """The unclear entries of one input as hive_models.code_readers.read_spots takes them. None when nothing is unclear.

    `public` is the list of repository addresses that a person keeps in the settings. No other code goes to a model."""
    code = next(one for one in facts["inputs"] if one["id"] == input_id)
    set_elsewhere = {(one.get("package"), one["name"]) for one in facts["facts"] if one["kind"] == "parameter"}
    asked = [{key: one[key] for key in ("id", "package", "type", "files", "question")} for one in facts["unclear"]
             if one["source"]["input"] == input_id
             and not (one["why"] == "no_value" and (one["package"], one.get("name")) in set_elsewhere)]
    if not asked:
        return None
    if "commit" not in code or code.get("repository") not in public:
        raise BadShape(f"{input_id}: its repository is not on the list of public code, so no model may read it")
    known = [{"id": one["id"], "value": one["value"]} for one in facts["facts"]
             if one["kind"] in ENDPOINTS + ("frame",) and any(s.get("input") == input_id for s in one["sources"])]
    return {"robot": facts["robot"], "repository": code["repository"], "commit": code["commit"], "known": known,
            "spots": asked}
