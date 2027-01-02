"""composer.configure: sets up the modules of this body and grants or blocks each skill. No AI model.

A skill is granted when every role is bound, every value it works with has a source, every setting works out to a number
with a unit, and every stream is there. "Granted" still means pending its test. What is missing is a gap that names the
skill, and a skill is blocked exactly when a gap stops it, so no skill is blocked or granted without a reason. Only for a
speed or turn rate of a ground robot does Hive set a cap of its own, its creep speed: when it found no limit, and nothing
at the driver that may be one.
"""

import copy
import math
import re
import sys
import textwrap
from dataclasses import dataclass
from functools import cached_property

from hive_common import pages

from . import shapes
from .describe import body, startup
from .outputs.gap_report import stops
from .outputs.join_record import namespace, on_hive
from .outputs.remote_list import CREEP_SPEED, CREEP_TURN, NOTES
from .outputs.test_plan import steering
from .read.facts import NO_PACKAGE
from .service import review

WORD = re.compile(r"\{([a-z_]+)\}")  # a check of a card names a part or an argument of the call in this way
GRANTED, BLOCKED = "granted_pending_test", "blocked"
# Measured on the robot before it drives. Hive's own example packages grant driving while the outline is still open.
MEASURED = ("footprint",)
# A margin of several skills is called creep.speed if it is one of these, and otherwise shared.clearance, for example.
CREEPS = ("speed", "vertical_speed", "turn_rate", "joint_speed")
# What Hive keeps a ground robot to while nothing at its driver names a limit.
CREEP, WHEELED = {"base.speed_limit": CREEP_SPEED, "base.turn_rate_limit": CREEP_TURN}, ("wheeled_base", "wheeled_base_with_arm")
# Any number that the driver gets may hold the robot back: no list of names for a limit is ever complete. So these words
# name what is no limit of a speed. One that is missing here costs a number, and never makes a wrong one.
CAMEL = re.compile(r"(?<=[a-z])(?=[A-Z])")
SAYS_ELSE = re.compile("(?<![a-z])(acc(el|(?![a-z]))|decel|jerk|time_?out|topic|tolerance)")
# These do not either, unless the name also speaks of a limit or of a motion, as max_ticks_per_rev and turn_rate do.
SAYS_BUILD = re.compile(r"(?<![a-z])(freq|period|frame|odom|radius|diameter|tread|separation|wheel_?base|width|length|height|"
                        r"(wheels|ticks|pulses|counts)_per_(rev|met|rad|side)|device|serial|baud|model|simulat|debug|"
                        r"covariance|(rate|hz|time|port|sim|log|imu|id|pin|can|[kf]?[pid])(?![a-z]))")
SAYS_MOTION = re.compile("max|lim|vel|speed|(?<![a-z])(cap|yaw|turn|ang|rot|spin)")
BY_JOINT = ("position_limit", "velocity_limit", "effort_limit")
FIELDS = {"stream_rate": ("rate_hz",), "frame": ("frame",), "encoding": ("encoding",),
          "intrinsics": ("intrinsics_topic",), "resolution": ("width_px", "height_px"),
          "range_limits": ("range_min_m", "range_max_m"),
          "field_of_view": ("fov_h_rad", "fov_v_rad")}  # what a module needs of a stream, in the words of its card


@dataclass(frozen=True)
class Value:
    """What a setting works out to, and the source and status of the number that is in force."""

    number: float | list
    source: dict
    status: str


class _Gaps:
    """All gaps so far. One that stops a skill names it; there is no second gap beside it for the same thing."""

    def __init__(self, gaps: list[dict]):
        self.by_id = {}
        for gap in copy.deepcopy(list(gaps)):
            if self.by_id.setdefault(gap["id"], gap) != gap:
                raise ValueError(f"Two different gaps are called {gap['id']}.")

    def note(self, ident: str, kind: str, about: str, text: str, closed_by: str) -> dict:
        new = {"id": ident, "kind": kind, "about": about, "text": text[:300], "blocks": "nothing",
               "closed_by": closed_by}
        return self.by_id.setdefault(ident, new)

    def guessed(self, about: str, text: str) -> None:
        """Hive works with a number of its own. That takes the place of the gap that says that the code lacks it."""
        self.by_id.pop(f"missing.{about}", None)
        self.note(f"missing.{about}", "calibration_required", about, text, "person")

    def stop(self, skill: str, about: str, text: str, kind: str = "missing_role", closed_by: str = "person",
             ident: str | None = None) -> None:
        known = (gap for gap in self.by_id.values() if gap["about"] == about and gap["blocks"] != "all_motion"
                 and gap["kind"] in ("missing_role", "low_confidence_match", "conflict"))
        gap = None if ident else next(known, None)
        gap = gap or self.note(ident or f"missing.{about}", kind, about, text, closed_by)
        gap |= {"blocks": "skills", "skills": sorted({*gap.get("skills", []), skill})}


def configure(facts: dict, matches: dict, description: dict, library, cards: list[dict], join: dict, gaps: list[dict],
              margins: tuple = ()) -> dict:
    """{"parts", "skills", "limits", "cannot", "gaps"} of hive.package/v1. `cards` are the stream cards, `join` the join
    record, `gaps` those of the description and of the join record, `margins` what a person made stricter."""
    robot = _Robot(facts, matches, description, library, cards, join, _Gaps(gaps))
    modules = [one for one in library.modules.values() if description["body"] in one["bodies"]]
    skills = [one["skill"] for one in modules]
    if double := next((one for one in skills if skills.count(one) > 1), None):
        raise ValueError(f"Two modules set up {double} for a {description['body']}.")
    values = {one["skill"]: robot.set_up(one) for one in modules}
    rows = _rows(robot, modules, values)
    _stricter(robot, rows, margins)
    for one in modules:
        _room(robot, one, rows)
    made = [robot.card(one, values[one["skill"]], rows) for one in modules]
    found = list(robot.gaps.by_id.values())
    for card in made:
        stopped = any(stops(gap, card) for gap in found)
        card["state"] = BLOCKED if stopped else GRANTED
        pages.check(card, "hive.skill_card/v1")
    for name, items in (("hive.limit/v1", rows.values()), ("hive.gap/v1", found)):
        for one in items:
            pages.check(one, name)
    return {"parts": list(robot.parts.values()), "skills": made, "limits": list(rows.values()),
            "cannot": _cannot(robot), "gaps": found}


class _Robot:
    """What is known about this robot, and the checks of one module against it."""

    def __init__(self, facts, matches, description, library, cards, join, gaps):
        self.id, self.body, self.library, self.cards, self.gaps = (
            description["robot_id"], description["body"], library, cards, gaps)
        self.code, self.may_command = facts, join["may_command"]
        self.facts = {one["id"]: one for one in description["facts"]}
        self.read = {one["id"]: one for one in facts["facts"]}  # what the code says, before any rule
        self.unclear = facts["unclear"]
        parts = {}
        for one in filter(shapes.binds, matches["matches"]):
            parts.setdefault(one["role"], []).append(one["part"])
        for role, several in parts.items():
            if len(several) > 1:
                gaps.note(f"match.{role}", "conflict", role,
                          f"Several parts fill it: {', '.join(several)}. A person has to say which one Hive uses.",
                          "person")
        self.bound = {one["role"]: one for one in matches["matches"]
                      if shapes.binds(one) and len(parts[one["role"]]) == 1}
        types = {}
        for one in (one for one in facts["facts"] if one["kind"] == "joint"):
            types.setdefault(one["value"], set()).add(one["joint_type"])
        self.endless = {joint for joint, said in types.items() if said == {"continuous"}}  # every robot model says so
        self.parts = _parts(self, facts)

    def set_up(self, module: dict) -> dict:
        """The value of each setting that works out. Everything else becomes a gap that stops the skill."""
        skill, takes = module["skill"], False
        for need in module["roles"]:
            name = next((one for one in shapes.roles_of(need) if one in self.bound), need["role"])
            role, match = self.library.roles[name], self.bound.get(name)
            takes |= role["direction"] == "robot_takes"
            if match is None:
                what = " Or this: ".join(self.library.roles[one]["what"] for one in shapes.roles_of(need))
                self.gaps.stop(skill, name, f"Nothing in the code is surely this: {what}", ident=self._gap_of(name))
            elif need["min_level"] == "L4" and match["level"] != "L4":
                self.gaps.stop(skill, name,
                               f"The skill asks for a proven released part. This is {match['level']}.")
            elif role["part"] != "sensor" and match["part"] not in self.parts:
                self.gaps.stop(skill, f"{match['part']}.frame",
                               f"The robot model does not say in which frame the {match['part']} stands.")
            for ident, fact in self.facts.items():
                if match is None or ident.rpartition(".")[0] != name:
                    continue
                if fact["status"] == "conflict":
                    self.gaps.stop(skill, ident, "Its name is not settled.")
                elif fact["status"] == "unconfirmed" and ident not in module["safe_test"]["checks"]:
                    self.gaps.stop(skill, ident, "Its name is not sure, and no test of the skill checks it.",
                                   "low_confidence_match", ident=f"unsure.{ident}")
        if takes and not self.may_command:
            self.gaps.stop(skill, "may_command", "Hive may only read this robot: no skill may send a command.",
                           ident="configure.may_command")
        for stream in map(self.chosen, module["streams"]):
            self._stream(skill, stream)
        for action in ("before", "during", "after"):
            for word in _words(module["card"][action]):
                if word in pages.values("package:part_kind") and self._meant(word, module["card"]) is None:
                    self.gaps.stop(skill, word, f"The files show no {word}, and the skill is checked with it.")
        return {one["name"]: value for one in module["settings"] if (value := self._setting(module, one)) is not None}

    def _gap_of(self, role: str) -> str | None:
        """The gap that the match step named for this role, when nothing else is known about it."""
        return None if any(gap["about"] == role for gap in self.gaps.by_id.values()) else f"match.{role}"

    def names(self, term: str) -> list[str]:
        """The facts that a module's word stands for: arm.velocity_limit is one fact for each joint of the arm."""
        part, _, kind = term.rpartition(".")
        joints = [one for one in self.facts.values() if one["kind"] == "joint" and one["id"].split(".")[0] == part]
        if term in self.facts or kind not in BY_JOINT or not joints:
            return [term]
        names = [(f"{one['id'].rpartition('.')[0]}.{kind}", one["value"]) for one in joints]
        return [name for name, joint in names
                if name in self.facts or kind != "position_limit" or joint not in self.endless]

    def _setting(self, module: dict, setting: dict) -> Value | None:
        return self.work_out(module, setting["value"]) if self.has_facts(module, setting) else None

    def has_facts(self, module: dict, setting: dict) -> bool:
        """Whether every fact that this setting works with is usable. Each one that is not gets its gap."""
        return all([self._usable(module, term, name) for term in shapes.terms_of(setting["value"])
                    for name in self.names(term)])

    def _usable(self, module: dict, term: str, name: str) -> bool:
        """Whether a module may count with this fact. An unconfirmed one only when the skill's own test checks it."""
        skill, fact, kind = module["skill"], self.facts.get(name), term.rpartition(".")[2]
        unit = shapes.unit_of(term)
        if fact is None and kind in MEASURED:
            self.gaps.note(f"missing.{name}", "calibration_required", name,
                           "The code does not say it. It is measured on the robot before it drives.", "live_test")
            return False
        if fact is None and self.creep(name):
            self.gaps.guessed(name, "Hive found no limit that it can read, so it keeps to its own creep speed, "
                                    f"{CREEP[name]} {unit}. The test of the first motion never goes faster and cannot raise it: a "
                                    "person has to name the limit of the robot in its code, in a setting that a brick reads.")
            return True
        if self._unlimited(name):
            text = (f"{sign} says that wheels of the base steer, so Hive does not ask it to turn on the spot and sets no turn rate of "
                    "its own. The code names no limit that Hive can read." if (sign := self._steers(name)) else
                    "Hive found no limit that it can read, and sets no number while one of these may be a limit. A person has "
                    f"to look: {', '.join(self.unread)}")
            self.gaps.stop(skill, name, textwrap.shorten(text, 300, placeholder=" ..."), ident=f"unread.{name}")
        elif fact is None:
            self.gaps.stop(skill, name, "Nothing in the code says it, and the skill works with it.")
        elif fact["status"] == "conflict":
            self.gaps.stop(skill, name, "The code does not settle it.")
        elif fact["status"] == "unconfirmed" and term not in module["safe_test"]["checks"]:
            self.gaps.stop(skill, name, "It is not sure, and no test of the skill checks it.", "low_confidence_match",
                           ident=f"unsure.{name}")
        elif fact.get("unit") != unit:
            self.gaps.stop(skill, name, f"It is in {fact.get('unit', 'no unit')}, and the skill counts in {unit}.",
                           "glue_required", "glue", f"unit.{name}")
        elif shapes.value_problem(kind, fact["value"]) or not _is_bound(fact["value"]):
            self.gaps.stop(skill, name, f"{fact['value']} {unit} is no value that a skill can keep to.",
                           ident=f"zero.{name}")
        else:
            return True
        return False

    def _unlimited(self, name: str) -> bool:
        """Whether this is a speed that the known driver of a ground robot does not limit."""
        return (name in CREEP and name not in self.facts and self.body in WHEELED
                and "base.velocity_command" in self.bound)

    def creep(self, name: str) -> Value | None:
        """Hive's own cap on a speed that the robot's driver does not limit. It is no value of the robot."""
        if not self._unlimited(name) or self._steers(name) or self.unread:
            return None
        reason = f"Hive's creep speed, a guess, while it can read no {name}. It is no value of the robot."
        source = {"kind": "safety_margin", "stated_by": NOTES, "stated_at": 0, "reason": reason}
        return Value(CREEP[name], source, "unconfirmed")

    def _steers(self, name: str) -> str | None:
        return steering(self.code) if name == "base.turn_rate_limit" else None

    @cached_property
    def unread(self) -> list[str]:
        """What may hold a ground robot back and was not read, with its place: a number in the package of its driver or that
        a launch file gives to the driver, and the limit of a wheel."""
        match, code = self.bound["base.velocity_command"], self.code
        home = {self.read[ident].get("package", NO_PACKAGE) for ident in match["interface"] if ident in self.read}
        nodes = [one for one in startup.started(code) if not home or one.get("package", NO_PACKAGE) in home]
        given = [one for one in self.read.values() if one["kind"] == "parameter"]
        elsewhere = {(one.get("package", NO_PACKAGE), one["name"]) for one in given}
        open_ones = [one for one in self.unclear if "name" in one and one["type"] != "yes_no" and not (
            one["why"] == "no_value" and (one["package"], one["name"]) in elsewhere)]
        known = {self.read[ident].get("name") for one in (match, *match.get("behind", ()))
                 for key, ids in one.get("reads", {}).items() if f"base.{key}" in self.facts for ident in ids}
        files = _files_for(code, nodes, given)
        found = [(one["name"], one.get("value"), one.get("source") or one["sources"][0]) for one in (*given, *open_ones)
                 if not home or one.get("package", NO_PACKAGE) in home or "sources" in one and _is_for(one, files)]
        for node in nodes:
            found += [(one["name"], one.get("value"), one["source"]) for one in node["settings"] if "name" in one]
            found += [(word, None, node["source"]) for word in _own_words(node.get("arguments", []))]
        found = [(name, source) for name, value, source in found if name not in known and _may_limit(name, value)]
        found += [("a parameter file that Hive has not read", one["source"]) for node in nodes for one in node["settings"]
                  if "name" not in one and not startup._is_known(code, one)]
        found += [(f"the velocity limit of {joint['value']}", one["sources"][0]) for one in self.read.values()
                  if one["kind"] == "velocity_limit" and (joint := self.read.get(one.get("of")))
                  and (body._is_wheel(joint) or joint["value"] in self.endless)]
        found.sort(key=lambda one: not SAYS_MOTION.search(one[0].lower()))  # the likely ones first: a gap holds a few only
        places = {what: source for what, source in reversed(found)}  # each once, with its first place
        return [f"{what} ({places[what].get('file', 'no file')}, line {places[what].get('lines', '?')[0]})"
                for what in dict.fromkeys(what for what, _ in found)]

    def work_out(self, module: dict, term) -> Value | None:
        """The number of a term whose facts are all usable. None for a range of every joint: there is no single one."""
        if isinstance(term, str) and (creep := self.creep(term)):
            return creep
        if isinstance(term, str):
            facts = [self.facts[name] for name in self.names(term)]
            if len(facts) != 1 and any(isinstance(one["value"], list) for one in facts) or not facts:
                return None
            return min((_said(one) for one in facts), key=lambda one: one.number) if len(facts) > 1 else _said(facts[0])
        if "margin" in term:
            return Value(term["margin"], _margin(module, term["stated_in"]), "unconfirmed")
        if "share" in term:
            whole = self.work_out(module, term["of"])
            reason = f"{term['share']:.0%} of the lowest {term['of']}, {whole.number} {shapes.unit_of(term)}"
            return Value(round(term["share"] * whole.number, 9), _margin(module, reason), "unconfirmed")
        inner = [self.work_out(module, one) for one in term.get("lowest_of") or term["highest_of"]]
        return (min if "lowest_of" in term else max)(inner, key=lambda one: one.number)

    def chosen(self, wanted: dict) -> dict:
        """The stream of this or that which the robot has. Only one that a role is bound to counts as the other one: a cloud of
        points that no brick knows may come from a depth camera. A camera that the arm surely carries goes first."""
        ways = [one for one in (wanted, *wanted.get("or", ())) if any("part" in card for card in self.streams(one))] or [wanted]
        return next((one for one in ways if "carried_by" in one and any(map(self.on_the_arm, self.streams(one)))), ways[0])

    def streams(self, wanted: dict) -> list[dict]:
        """The streams that a module asks for, by kind and by MAVLink message if it names one: those that a role is bound to,
        otherwise all of them. Where the arm has to carry the camera, one that it does not carry is none."""
        found = [one for one in self.cards if one["kind"] == wanted["kind"]
                 and wanted.get("message", one.get("mavlink_message")) == one.get("mavlink_message")]
        found = [one for one in found if "part" in one] or found
        if wanted.get("carried_by") != "arm":
            return found
        return [one for one in found if self.on_the_arm(one)] or [one for one in found if self.on_the_arm(one) is None]

    def on_the_arm(self, card: dict) -> bool | None:
        """Whether the arm carries this stream: every joint of the arm stands between its frame and the foot of the robot model.
        With some of them it may sit on a body, a head or a second arm that moves with the arm, so None: the files do not show it."""
        sure = any("frame" in one["fields"] and one["status"] in ("confirmed", "set_by_rule") for one in card["field_status"])
        link = (card.get("frame") or "").removeprefix(f"{namespace(self.id)[1:]}/") if sure else ""
        joints = [one for one in self.code["facts"] if one["kind"] == "joint"]
        moving = self._joints_above(joints, link)
        if moving is None or link not in {one.get(end) for one in joints for end in ("parent", "child")}:
            return None
        # A program that only reports joints also names those of a head. Those of the facts are the ones that a command moves.
        arm = {one["value"] for ident, one in self.facts.items() if ident.startswith("arm.") and one["kind"] == "joint"} | {
            joint for role, match in self.bound.items() if role.startswith("arm.") and role != "arm.joint_state"
            for joint in startup.joints_of(self.code, match)}
        if not moving & arm:
            return False if arm or not moving else None
        return True if {one["value"] for one in joints} & arm <= moving else None

    @staticmethod
    def _joints_above(joints: list[dict], link: str | None) -> set[str] | None:
        """The joints that move between this link and the foot of the robot model. None: the files do not settle them."""
        above, moving = {}, set()
        for one in joints:
            above.setdefault(one.get("child"), {})[one.get("parent"), one["value"]] = one["joint_type"]
        while link in above:
            hung = above.pop(link)
            if len(hung) > 1:
                return None  # two robot models, or two setups of one
            ((link, joint), joint_type), = hung.items()
            if startup.UNREAD in joint or "$" in joint:
                return None
            moving |= {joint} if joint_type != "fixed" else set()
        return None if not link or startup.UNREAD in link or "$" in link else moving

    def _stream(self, skill: str, wanted: dict) -> None:
        kind, found = wanted["kind"], self.streams(wanted)
        if not found and "message" in wanted:
            self.gaps.stop(skill, f"stream.{wanted['message'].lower()}",
                           f"The files show no {kind} stream with {wanted['message']}, and the skill needs one.")
        elif not found and "carried_by" in wanted:
            self.gaps.stop(skill, f"stream.{kind}", f"The files show no {kind} that the arm carries, and the skill needs one.",
                           ident=f"missing.stream.{kind}_on_arm")
        elif not found:
            self.gaps.stop(skill, f"stream.{kind}", f"The files show no {kind} stream, and the skill needs one.")
        for card in found:
            if "carried_by" in wanted and not self.on_the_arm(card):
                self.gaps.note(f"seat.{card['id']}", "calibration_required", f"{card['id']}.mount_pose",
                               "The files do not show that the arm carries this camera. If it does not, nothing may be picked or "
                               "placed with it.", "live_test")
            status = {field: one["status"] for one in card["field_status"] for field in one["fields"]}
            fields = [field for need in wanted["needs"] for field in FIELDS[need]]
            if unsettled := [field for field in fields if status.get(field) == "conflict"]:
                self.gaps.stop(skill, f"stream.{card['id']}", f"The code does not settle {', '.join(unsettled)}.",
                               "conflict", ident=f"conflict.stream.{card['id']}")
            if unsure := [field for field in fields if status.get(field, "unconfirmed") == "unconfirmed"]:
                self.gaps.note(f"live.stream.{card['id']}", "calibration_required", f"stream.{card['id']}",
                               f"The code does not say {', '.join(unsure)}. It is read on the running robot.",
                               "live_test")

    def _meant(self, word: str, card: dict) -> str | None:
        """What a word in curly brackets stands for. An argument of the call stays as it is. None is left to the
        Executive, such as {old_spot}, where the object stood before."""
        if word in card["params"].get("properties", {}):
            return f"{{{word}}}"
        if word == "robot":
            return self.id
        return next((one["id"] for one in self.parts.values() if one["kind"] == word), None)

    def card(self, module: dict, values: dict, rows: dict) -> dict:
        """The skill card, with the robot's own numbers as the bounds of what the agent may choose."""
        skill, card = module["skill"], copy.deepcopy(module["card"])
        for action in ("before", "during", "after"):
            for check in card[action]:
                check["args"] = [WORD.sub(lambda found: self._meant(found[1], card) or found[0], one)
                                 if isinstance(one, str) else one for one in check["args"]]
        for setting in (one for one in module["settings"] if one["name"] in values and "fills" in one):
            number = values[setting["name"]].number
            for limit in (one for one in module["limits"] if one["setting"] == setting["name"]):
                side, strictest = ("min", max) if shapes.side_of(limit) == "minimum" else ("max", min)
                number = strictest([number, *(one[side] for one in _of(rows, module, limit) if side in one)])
            for fill in setting["fills"]:
                asked = card["params"]["properties"][fill["param"]]
                asked[fill["as"]] = -number if fill.get("negative") else number
                if asked.get("minimum", -math.inf) > asked.get("maximum", math.inf):
                    self.gaps.stop(skill, f"{skill}.{fill['param']}", f"The skill asks for {asked['minimum']} at least, and the limit "
                                   f"of this robot is {asked['maximum']}.", "conflict", ident=f"no_room.{skill}.{fill['param']}")
        if self.body == "wheeled_base":  # it has no arm that it could fold
            card["body_conditions"] = [one for one in card["body_conditions"] if one != "arm_folded"]
        needs = {one["id"]: wanted["proof"] for wanted in map(self.chosen, module["streams"]) for one in self.streams(wanted)}
        limits = [one["id"] for limit in module["limits"] for one in _of(rows, module, limit)]
        return {"skill": skill, "state": BLOCKED, **card, "needs_streams": list(needs),
                "proof_streams": [ident for ident, proof in needs.items() if proof],
                "limits": list(dict.fromkeys(limits))}


def _words(thing) -> list[str]:
    """The words in curly brackets, wherever they stand."""
    return WORD.findall(str(thing))


def _is_bound(value) -> bool:
    """A number above zero, or a range that is not empty. Zero as a limit often means that there is none."""
    numbers = value if isinstance(value, list) else [value]
    if any(isinstance(one, bool) or not isinstance(one, (int, float)) or not abs(one) <= sys.float_info.max for one in numbers):
        return False
    return len(value) == 2 and value[0] < value[1] if isinstance(value, list) else value > 0


def _may_limit(name: str, value) -> bool:
    """Whether a setting of the driver may be a limit of its speed. What nobody can read has the value None."""
    said = CAMEL.sub("_", name).lower()
    if SAYS_ELSE.search(said) or isinstance(value, bool):
        return False
    return bool(SAYS_MOTION.search(said)) or not SAYS_BUILD.search(said) and (value is None or bool(re.search(r"\d", str(value))))


def _own_words(words: list[str]) -> list[str]:
    """The words of a command line that ROS leaves to the program itself."""
    own, for_ros = [], False
    for word in words:
        for_ros = word == "--ros-args" or for_ros and word != "--"
        if not for_ros and word != "--":
            own.append(word)
    return own


def _files_for(code: dict, nodes: list[dict], given: list[dict]) -> dict[tuple, list[dict]]:
    """Each parameter file with those of the nodes that get it."""
    files = {startup._place(one["sources"][0]): one["sources"][0] for one in given if one["sources"][0]["kind"] == "param_file"}
    return {place: [node for node in nodes if any(startup._loads(code, one, source) for one in node["settings"])]
            for place, source in files.items()}


def _is_for(entry: dict, files: dict[tuple, list[dict]]) -> bool:
    """Whether one of these nodes gets this entry of a parameter file, as far as anybody can tell."""
    return any(startup._meant_for(entry, node, node.get("name", startup.UNREAD)) is not False
               for node in files.get(startup._place(entry["sources"][0]), []))


def _said(fact: dict) -> Value:
    return Value(fact["value"], fact["sources"][0], fact["status"])


def _margin(module: dict, reason: str) -> dict:
    """Whoever approved the module stated its margins. In a draft nobody has."""
    approved = module["approved"] or {"by": f"nobody yet: {module['id']} is a draft", "at": 0}
    return {"kind": "safety_margin", "stated_by": approved["by"], "stated_at": approved["at"],
            "reason": f"{reason} (module {module['id']})"}


# The limits table

def _part(module: dict, setting: dict, roles: dict) -> str:
    """The part that a limit holds for: the one whose own limit is in it, otherwise the one that the skill commands."""
    terms = shapes.terms_of(setting["value"])
    return terms[0].split(".")[0] if terms else next(
        one["role"].split(".")[0] for one in module["roles"] if roles[one["role"]]["direction"] == "robot_takes")


def _rows(robot: _Robot, modules: list[dict], values: dict) -> dict[str, dict]:
    """What the robot itself can take holds for every command. A margin of the modules holds for their skills only."""
    rows, margins = {}, {}
    for module in modules:
        settings = {one["name"]: one for one in module["settings"]}
        for limit in module["limits"]:
            setting = settings[limit["setting"]]
            part, quantity = _part(module, setting, robot.library.roles), limit["quantity"]
            side = "min" if shapes.side_of(limit) == "minimum" else "max"
            base = {"quantity": quantity, "unit": setting["unit"], "applies_to": f"{robot.id}/{part}",
                    "calibrated": False}
            if part not in robot.parts or not robot.has_facts(module, setting):
                continue
            for term in shapes.terms_of(setting["value"]):
                if term.rpartition(".")[2] == shapes.OWN_LIMIT.get(quantity):
                    for ident, row in _own(robot, module, term, part, base, side).items():
                        if rows.setdefault(ident, row) != row:
                            raise ValueError(f"Two limits are called {ident}.")
            if not isinstance(setting["value"], str):
                value = values[module["skill"]][setting["name"]]
                margins.setdefault((part, quantity, side, value.number), []).append((module["skill"], value, base))
    counted = [key[:3] for key, users in margins.items() if len(users) > 1]
    for (part, quantity, side, number), users in margins.items():
        skills = sorted(skill for skill, _, _ in users)
        shared = len(skills) > 1 and counted.count((part, quantity, side)) == 1
        ident = f"{('creep' if quantity in CREEPS else 'shared') if shared else skills[0]}.{quantity}"
        _, value, base = min(users, key=lambda one: one[0])
        if ident in rows:
            raise ValueError(f"Two limits are called {ident}.")
        rows[ident] = base | {"id": ident, side: number, "skills": skills, "status": value.status,
                              "source": value.source}
    return rows


def _own(robot: _Robot, module: dict, term: str, part: str, base: dict, side: str) -> dict[str, dict]:
    """The rows of the robot's own limit, and a note when several places in the code disagree about it."""
    creep = robot.creep(term)
    facts, rows = [] if creep else [robot.facts[name] for name in robot.names(term)], {}
    for fact in facts:
        if fact.get("derived_from", {}).get("rule") == "min_of_sources":
            said = [robot.read[ident] for ident in fact["derived_from"]["facts"] if ident in robot.read]
            each = ", ".join(dict.fromkeys(f"{one['value']} {one.get('unit', '')}".strip() for one in said))
            robot.gaps.note(f"lower.{fact['id']}", "conflict", fact["id"],
                            f"Several places in the code limit it differently: {each}. Hive uses the strictest: "
                            f"{fact['value']} {fact['unit']}.", "person")
    for fact in facts:
        if isinstance(fact["value"], list):
            joint = fact["id"].split(".")[1:-1] if fact["kind"] in BY_JOINT else []
            ident = ".".join([part, *joint, base["quantity"]])
            low, high = fact["value"]
            rows[ident] = base | {"id": ident, "min": low, "max": high, "status": fact["status"],
                                  "source": fact["sources"][0]}
    if value := creep or (facts and not rows and robot.work_out(module, term)):
        ident = f"{part}.{base['quantity']}"
        rows[ident] = base | {"id": ident, side: value.number, "status": value.status, "source": value.source}
    return rows


def _of(rows: dict, module: dict, limit: dict) -> list[dict]:
    """The rows that hold for this limit of this skill."""
    return [one for one in rows.values() if one["quantity"] == limit["quantity"]
            and module["skill"] in one.get("skills", [module["skill"]])]


def _room(robot: _Robot, module: dict, rows: dict) -> None:
    """Stops a skill that no value is left for, such as a flight above half a metre of a drone that may not fly that high."""
    limits = {one["quantity"]: one for one in module["limits"] if one["quantity"] != "joint_position"}
    for quantity, limit in limits.items():
        found = _of(rows, module, limit)
        for part in dict.fromkeys(one["applies_to"].partition("/")[2] for one in found):
            low, high = (shapes.bound(found, part, quantity, module["skill"], side) for side in ("min", "max"))
            if low is not None and high is not None and low > high:
                text = f"The {quantity.replace('_', ' ')} has to be {low} {found[0]['unit']} at least and {high} at most: nothing is left."
                robot.gaps.stop(module["skill"], f"{part}.{quantity}", text, "conflict", ident=f"no_room.{part}.{quantity}")


def _stricter(robot: _Robot, rows: dict, margins: tuple) -> None:
    """The margins that a person stated. One that no longer fits is said out loud; the stricter limit stays."""
    for margin in margins:
        row, wish = rows.get(margin["limit_id"]), f"{margin['value']} {margin['unit']}"
        try:
            if row is None:
                raise review.Refused("unknown_id", "the table has no such limit now.")
            row |= review.stricter(row, margin) | {"status": "unconfirmed", "source": {
                "kind": "safety_margin", "stated_by": margin["by"], "stated_at": margin["at"],
                "reason": margin["says"]}}
        except review.Refused as why:
            robot.gaps.note(f"margin.{margin['limit_id']}", "conflict", margin["limit_id"],
                            f"The margin {wish} that {margin['by']} stated is not used: {why}", "person")


# The parts and what the body can never do

def _parts(robot: _Robot, facts: dict) -> dict[str, dict]:
    """The body, and each part that a match or a stream names and whose frame is known. No frame is made up."""
    space = namespace(robot.id)[1:]
    main = "arm" if robot.body == "fixed_arm" else "base"
    frames = {main: (main, f"{space}/base_link")}  # docs/formats.md: each robot has it
    joints = {}
    for match in robot.bound.values():
        role = robot.library.roles[match["role"]]
        kind = role["part"]
        if named := startup.joints_of(facts, match) if role["direction"] == "robot_takes" else []:
            joints.setdefault(match["part"], named)
            if link := _first_link(facts, named):
                frames.setdefault(match["part"], (kind, on_hive(robot.id, link)[1:]))
    sends = {}
    for card in robot.cards:
        part = card.get("part", "").partition("/")[2]
        if part and part not in frames and part not in {one["part"] for one in robot.bound.values()} - _sensors(robot):
            sends.setdefault(part, []).append(card)
    for part, cards in sends.items():
        found = {one.get("frame") for one in cards}
        if len(found) == 1 and None not in found:
            frames[part] = ("sensor", found.pop())
        else:
            robot.gaps.note(f"frame.{part}", "calibration_required", f"{part}.frame",
                            "The code does not say in which frame its data stands. It is read on the running robot.",
                            "live_test")
    says = {"base": "Flies." if robot.body == "multirotor" else "Drives and turns.", "gripper": "Opens and closes."}
    return {part: {"id": f"{robot.id}/{part}", "kind": kind, "frame": frame, "what": (
        f"Sends {', '.join(sorted({one['kind'] for one in sends[part]}))}." if part in sends
        else f"Moves {len(joints[part])} joints: {', '.join(joints[part])}." if kind == "arm" and part in joints
        else says.get(kind, f"The {kind} of the robot."))[:200]} for part, (kind, frame) in frames.items()}


def _sensors(robot: _Robot) -> set[str]:
    return {one["part"] for one in robot.bound.values() if robot.library.roles[one["role"]]["part"] == "sensor"}


def _first_link(facts: dict, joints: list[str]) -> str | None:
    """The link that the first of these joints hangs on. None when the robot model does not show exactly one."""
    own = [one for one in facts["facts"] if one["kind"] == "joint" and one["value"] in joints]
    first = {one.get("parent") for one in own} - {one.get("child") for one in own}
    link = first.pop() if len(first) == 1 else None
    return link if link and "{" not in link and "$" not in link else None


def _cannot(robot: _Robot) -> list[str]:
    """What the body can never do. A skill that is only blocked today is no such thing: its card says so."""
    body, streams = robot.body, {one["kind"] for one in robot.cards}
    kinds = {robot.library.roles[role]["part"] for role in robot.bound}
    said = [] if body == "multirotor" else ["Fly."]
    if body == "fixed_arm":
        said.append("Drive. It stays where it stands.")
    if body == "wheeled_base_with_arm":
        said.append("Move the arm while the base drives.")
    if "gripper" not in kinds:
        said.append("Pick up, hold or put down anything. Nothing in the files is surely a gripper.")
    if not streams & {"color_camera", "mono_camera", "depth_camera"}:
        said.append("See a picture or a colour. The files show no camera.")
    elif "color_camera" not in streams:
        said.append("See a colour. The files show no colour camera.")
    return said
