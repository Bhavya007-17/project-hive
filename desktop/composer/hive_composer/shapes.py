"""The files that the parts of the Composer hand to each other: facts, role, brick, module and matches.

They stay inside the Composer; what leaves it has its page in contracts/. `check` refuses a file with its first error
and never repairs it. A made-up example of each shape is in tests/shapes/.
"""

import json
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
         "actuator": ("of",), "qos": ("of",), "stream_rate": ("of",), "encoding": ("of",)}
WHY_UNCLEAR = ("variable", "condition", "launch_argument", "prefix", "built_name", "no_value", "other")
LEVELS = ("L4", "L3", "L2", "L1", "L0")
HOW = {"L4": "exact", "L3": "structure", "L2": "meaning"}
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
    about = {"package": TEXT, "message_type": TEXT, "direction": TEXT, "name": TEXT, "node": TEXT, "joint_type": TEXT,
             "parent": TEXT, "child": TEXT, "axis": _many(NUMBER, 3), "commands": _many(TEXT), "states": _many(TEXT),
             "of": _word(ID), "hangs_on": _many(_word(ID), 1)}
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
                  "renames": _many(_form({"from": TEXT, "to": TEXT, "source": SOURCE}))},
                 {"package": TEXT, "program": TEXT, "name": TEXT, "namespace": TEXT, "arguments": _many(TEXT, 1),
                  "file": TEXT,
                  "hangs_on": _many(_word(ID), 1)})
    fact = _form({"id": _word(ID), "kind": kind, "value": value, "status": _one_of("confirmed", "unconfirmed"),
                  "sources": _many(SOURCE)}, about | {"unit": TEXT, "hint": SENTENCE})
    unclear = _form({"id": _word(ID), "package": TEXT, "type": _one_of(*SPOT_TYPES), "files": _many(TEXT, 1),
                     "question": TEXT, "why": _one_of(*WHY_UNCLEAR), "source": SOURCE},
                    {k: v for k, v in about.items() if k != "package"})
    return _form({"robot": TEXT, "inputs": _many(entry, 1), "packages": _many(package), "facts": _many(fact),
                  "launch_nodes": _many(node), "unclear": _many(unclear), "gaps": _many({"type": "object"})})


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
    {"like": …} is a pattern for the whole word, {"one_of": […]} a choice. For a list, one of its entries has to fit."""
    word = {"anyOf": [TEXT, BOOL, _form({"like": TEXT}), _form({"one_of": _many(TEXT, 1)})]}
    inner = {"depends": ("name", "tag"), "programs": ("name", "files"), "settings": ("name", "value", "file"),
             "renames": ("from", "to")}
    nested = {name: _form({}, dict.fromkeys(keys, word)) | {"minProperties": 1} for name, keys in inner.items()}
    fields = {"facts": dict.fromkeys(("id", "value", "package", "message_type", "direction", "name", "node", "joint_type",
                                      "parent", "child", "commands", "states", "of"), word)
              | {"kind": _list("package:fact_kind")},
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
                 {"times": {"type": "number", "exclusiveMinimum": 0}, "why": SENTENCE})
    return _form({"id": _word(ID), "role": _word(ID), "bodies": _many(_body(), 1), "what": SENTENCE,
                  "recognizer": _form({"interface": clause, "context": _many(clause, 1), "never": _many(clause)}),
                  "reads": _many(read), "modules": _many(_word(WORD)), "safe_test": SENTENCE, "seen_in": _many(seen, 1),
                  "versions": _form({}, {"ros_distro": _many(TEXT, 1), "firmware": _many(TEXT, 1)}), "approved": APPROVED},
                 {"conversion": TEXT, "release": _form({"package": TEXT, "versions": TEXT}),
                  "endpoint": _form({"kind": _one_of(*ENDPOINTS), "name": TEXT, "source": seen},
                                    {"message_type": TEXT, "direction": TEXT})})


def _module_form() -> dict:
    term = {"$ref": "#/$defs/term"}
    terms = {"anyOf": [_word(ID), _form({"margin": NUMBER, "unit": TEXT, "stated_in": TEXT}),
                       _form({"lowest_of": _many(term, 2)}), _form({"share": {"type": "number", "exclusiveMinimum": 0, "maximum": 1}, "of": term})]}
    setting = _form({"name": _word(WORD), "unit": TEXT, "value": term},
                    {"fills": _many(_form({"param": _word(WORD), "as": _one_of("minimum", "maximum")},
                                          {"negative": BOOL}), 1)})
    return _form({"id": _word(WORD), "skill": _list("package:skill"), "bodies": _many(_body(), 1),
                  "roles": _many(_form({"role": _word(ID), "min_level": _one_of("L4", "L3", "L2")})),
                  "streams": _many(_form({"kind": _list("package:stream_kind"), "needs": _many(_list("package:fact_kind")),
                                          "proof": BOOL})),
                  "settings": _many(setting), "card": {"type": "object"}, "hazard": _one_of("none", "moving", "contact"),
                  "safe_test": _form({"kind": _list("onboarding:test_kind"), "tier": _one_of(1, 2, 3), "what": SENTENCE,
                                      "checks": _many(_word(ID))}),
                  "limits": _many(_form({"quantity": _list("package:limit_quantity"), "setting": _word(WORD)})),
                  "uses": _many(_form({"name": TEXT, "version": TEXT, "license": TEXT, "link": TEXT})),
                  "approved": APPROVED}) | {"$defs": {"term": terms}}


def _matches_form() -> dict:
    tried = _form({"how": _one_of(*HOW.values()), "brick": _word(ID), "fits": BOOL, "why": SENTENCE})
    reader = _form({"model": TEXT, "brick": {"type": ["string", "null"]}, "sources": _many(SOURCE), "quotes_stand": BOOL})
    match = _form({"role": _word(ID), "part": _word(WORD), "level": _one_of(*LEVELS),
                   "brick": {"type": ["string", "null"]}, "interface": _many(_word(ID)), "evidence": _many(SOURCE),
                   "tried": _many(tried), "reads": {"type": "object", "propertyNames": _list("package:fact_kind"),
                                                    "additionalProperties": _many(_word(ID), 1)}},
                  {"endpoint": _form({"kind": _one_of(*ENDPOINTS), "name": TEXT}, {"message_type": TEXT, "direction": TEXT}),
                   "readers": _many(reader), "counter_example": _form({"model": TEXT, "broke_it": BOOL, "why": SENTENCE}),
                   "confirmed": _form({"by": TEXT, "at": NUMBER}), "gap": _word(DOTTED)})
    return _form({"robot": TEXT, "facts_hash": _word(HASH), "library_hash": _word(HASH), "drafts": BOOL,
                  "matches": _many(match)})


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
    rules = {"facts": _facts_rules, "role": _role_rules, "brick": _brick_rules, "module": _module_rules,
             "matches": _match_rules}
    if problem := next(rules[shape](message), None):
        raise BadShape(problem)
    return message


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
    for where, one in entries + [("launch_nodes", node) for node in facts["launch_nodes"]]:
        for other in one.get("hangs_on", []) + ([one["of"]] if "of" in one else []):
            if other not in known:
                yield f"{where} {one['id']}: it names {other!r}, which is in neither list"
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
        if field not in one:
            yield f"{here}: a {kind} needs {field}"
    if "direction" in one and one["direction"] not in DIRECTIONS.get(kind, ()):
        yield f"{here}: {one['direction']!r} is no direction of a {kind}"
    if where == "unclear":
        return
    unit = SLIDING.get(kind) if joint_type == "prismatic" else None
    unit = unit or pages.entry("package:fact_kind", kind).get("unit")
    if one.get("unit") != unit and (unit or "unit" in one):
        yield f"{here}: the unit of a {kind} is {unit or 'left out'}, not {one.get('unit')!r}"
    if one["status"] == "confirmed" and not one["sources"]:
        yield f"{here}: no source, no fact"
    if one["status"] == "unconfirmed" and "hint" not in one:
        yield f"{here}: an unconfirmed fact needs the hint it comes from"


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
        elif source["kind"] not in FROM_CODE:
            yield f"{where}: the Composer never writes a source of the kind {source['kind']}"
        elif inputs is not None and source["input"] not in inputs:
            yield f"{where}: its source names {source['input']!r}, which is no input"


def _role_rules(role):
    yield from _no_battery(role)
    if role["rate_hz"] and not 0 < role["rate_hz"][0] <= role["rate_hz"][1]:
        yield f"{role['id']}: the rate goes from low to high"
    if (role["direction"] == "robot_gives") != (role["on_silence"] == "not_a_command"):
        yield f"{role['id']}: only what the robot gives is not_a_command"


def _brick_rules(brick):
    yield from _no_battery(brick)
    found = brick["recognizer"]
    for clause in found["context"]:
        if clause["in"] == "facts" and set(clause) <= {"in", "kind", "message_type", "direction"}:
            yield f"{brick['id']}: a message type alone decides nothing, the context needs a name"
    bound = _variables(found["interface"]) | set().union(*map(_variables, found["context"]))
    interface = found["interface"]
    shown = interface["in"] == "facts" and interface.get("kind") in ENDPOINTS and interface["kind"] != "parameter"
    if not shown and "endpoint" not in brick:
        yield f"{brick['id']}: its interface is no topic, service or action, so it has to name the endpoint of the release"
    if "endpoint" in brick:
        if "release" not in brick:
            yield f"{brick['id']}: only a released package has an endpoint that the robot's code does not show"
        if loose := _variables(brick["endpoint"]) - bound:
            yield f"{brick['id']}: nothing binds {min(loose)} of the endpoint"
    for read in brick["reads"]:
        unit = pages.entry("package:fact_kind", read["fact"]).get("unit")
        if "value" in read["from"] and read["from"].get("kind") == "parameter":
            yield f"{brick['id']}: it says where to read {read['fact']}, never the value"
        if read["unit"] != unit and "times" not in read:
            yield f"{brick['id']}: {read['fact']} is in {unit}; a value in {read['unit']} needs times"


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
        if limit["setting"] not in settings:
            yield f"{module['id']}: the limit {limit['quantity']} names no setting"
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


def _match_rules(found):
    yield from _twice("matches", [f"{one['part']} {one['role']}" for one in found["matches"]])
    for one in found["matches"]:
        here, level = f"{one['part']} {one['role']}", one["level"]
        yield from _sources(here, one["evidence"])
        for reader in one.get("readers", []):
            yield from _sources(here, reader["sources"])
        if level in ("L4", "L3", "L2"):
            if not one["brick"] or not one["evidence"] or not (one["interface"] or "endpoint" in one):
                yield f"{here}: {level} needs a brick, an interface and evidence"
            if not any(t["fits"] and t["how"] == HOW[level] and t["brick"] == one["brick"] for t in one["tried"]):
                yield f"{here}: {level} needs a try by {HOW[level]} that fits the brick"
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
    units = {unit_of(one) for one in term["lowest_of"]}
    if len(units) > 1:
        raise BadShape(f"lowest_of mixes {' and '.join(sorted(units))}")
    return units.pop()


def content_hash(thing) -> str:
    """The hash of a file, brick or module without its approval, as canonical JSON (RFC 8785)."""
    content = {k: v for k, v in thing.items() if k != "approved"} if isinstance(thing, dict) else thing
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
    check("facts", facts)
    order = {"inputs": lambda one: one["id"], "packages": lambda one: (one["name"], one["source"]["file"])}
    lists = {k: sorted(v, key=order.get(k, lambda one: one["id"])) for k, v in facts.items() if k != "robot"}
    return json.dumps({"robot": facts["robot"]} | lists, indent=1, ensure_ascii=False, sort_keys=True) + "\n"


def spots(facts: dict, input_id: str) -> dict | None:
    """The unclear entries of one input as hive_models.code_readers.read_spots takes them. None when nothing is unclear."""
    code = next(one for one in facts["inputs"] if one["id"] == input_id)
    set_elsewhere = {(one.get("package"), one["name"]) for one in facts["facts"] if one["kind"] == "parameter"}
    asked = [{key: one[key] for key in ("id", "package", "type", "files", "question")} for one in facts["unclear"]
             if one["source"]["input"] == input_id
             and not (one["why"] == "no_value" and (one["package"], one.get("name")) in set_elsewhere)]
    if not asked:
        return None
    if not {"repository", "commit"} <= set(code):
        raise BadShape(f"{input_id}: without repository and commit it is no public code, and no model may read it")
    known = [{"id": one["id"], "value": one["value"]} for one in facts["facts"]
             if one["kind"] in ENDPOINTS + ("frame",) and any(s.get("input") == input_id for s in one["sources"])]
    return {"robot": facts["robot"], "repository": code["repository"], "commit": code["commit"], "known": known,
            "spots": asked}


def package_fact(fact: dict, ident: str) -> dict:
    """A fact as hive.package/v1 holds it: with its id there (part, dot, kind) and without the Composer's own fields."""
    kept = ("kind", "value", "unit", "status", "sources", "derived_from", "hint")
    return {"id": ident} | {key: fact[key] for key in kept if key in fact}
