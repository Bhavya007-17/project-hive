"""The kind of body, from what the robot's own files show. A speed command says that a robot moves and not on what, and a
trajectory says that joints move and not that they are an arm. So a second sign has to agree: a wheel for a base that
drives, joints for an arm. Signs that do not agree, or that are too few, name no kind.
"""

import re
from collections import Counter

from ..match import released
from ..outputs import join_record
from . import startup

MOVING = ("revolute", "prismatic", "continuous")
ARM_JOINTS = 3  # one after another and not on the way to a wheel: more than a camera that turns and tilts has
MOST_ARMS = 2  # in one file; what has more rows of joints on one body walks on them, or is a hand
LONGEST = 100  # joints on the way from a part to the body. No robot has more, and a made-up file must not take all the time
NO_DRIVE = re.compile(r"(steering|mouse|reaction|momentum|paddle|landing|nose|tail|fly|filter|colou?r|encoder|gripper)[_ ]?wheel|"
                      r"landing[_ ]?gear\w*wheel|wheel[_ ]?reaction")
DRIVE = {"radius", "separation", "base", "diameter", "joint", "joints", "names", "omni", "mecanum"}
# Every kind of robot can have these: a force sensor is sold alone, and a tool or a camera tells where it is without an arm.
SAYS_NOTHING = ("base.joystick_input", "arm.joint_state", "arm.wrench_state", "arm.tool_pose", "arm.tool_io_command")
TELLS = ("base.odometry", "base.flight_odometry", "base.wheel_state", "base.bumper_state", "base.dock_state")  # and takes nothing
OTHER_KINDS = {
    "walks": {"leg", "legs", "hip", "knee", "thigh", "calf", "shin", "ankle", "gait"},
    "flies": {"takeoff", "rotor", "rotors", "quadrotor", "multirotor", "copter", "drone", "uav", "aileron", "ailerons",
              "elevon", "elevons", "flap", "flaps"},
    "swims or flies": {"propeller", "propellers", "prop", "props", "thruster", "thrusters"},
    "swims": {"rudder", "hull"},
}
NAMED = ("joint", "link", "topic", "service", "action", "parameter", "controller")
# PX4 v1.18.0: src/modules/control_allocator/module.yaml line 11 and src/modules/mavlink/mavlink_params.yaml line 41.
# The numbers that name a vehicle which is no multirotor. 9 (custom) and a type of 0 (generic) name none.
# SYS_AUTOSTART: the scripts in ROMFS/px4fmu_common/init.d/airframes and init.d-posix/airframes, by the rc.*_defaults that
# each one starts (mc is a multirotor). 4020 and 5001 are a multirotor in one folder only, so they name none.
RELEASE = re.compile(r"\s*v?1\.18(\.0)?(?![.\d])", re.I)  # people write v1.18.0, 1.18 or 1.18.0-rc1
NO_MULTIROTOR = {
    "CA_AIRFRAME": {1, 2, 3, 4, 5, 6, 7, 10, 11, 12, 13, 14, 15},
    "MAV_TYPE": {1, 3, 4, 7, 8, 10, 11, 12, 19, 20, 21, 22, 23},
    "SYS_AUTOSTART": {
        1002, 1021, 1022, *range(1030, 1046), 1062, 1070, 1101, 1102, 1103, 1104, 2100, 2106, 2500, 2507, 3000, 4003, 4004,
        4008, 4009, 4011, 4018, 5002, 5020, 5021, 10041, 10042, 10043, 10045, 13000, 13030, 13100, 13200, 16001, 17001, 17002,
        17003, 18001, 50000, 50001, 50002, 51000, 51001, 51002, 51003, 52000, 52001, 60000, 60001, 60002, 70000, 70001}}
MULTIROTOR = {
    "CA_AIRFRAME": {0, 8},
    "MAV_TYPE": {2, 13, 14, 15},
    "SYS_AUTOSTART": {
        1001, 1010, 1011, 1012, 1013, 1015, 1016, 1017, 1019, 1100, 1105, 3010, 3011, 4001, 4002, 4005, 4006, 4010, 4013, 4014,
        4015, 4016, 4017, 4019, 4021, 4041, 4050, 4052, 4053, 4061, 4071, 4073, 4500, 4601, 4901, 5010, 6001, 6002, 6011, 7001,
        8001, 8011, 9001, 10015, 10016, 10017, 10018, 10019, 10030, 10040, 10044, 11001, 12001, 14001, 24001}}
CUSTOM = ("CA_AIRFRAME", 9)
# A start that nobody read, in the words of read/parse_setup.py. An event and the removal of a file start no program.
NOT_READ = re.compile(r"could not be expanded|cannot be read|was not read: (?!EmitEvent$|the program rm [^;&|]*$)")
OTHER_VEHICLE = re.compile(
    r"vtol|tail[ _-]?sitter|tilt[ _-]?rotor|(?<!x)(?<!x-)plane|(?:(?<![a-z])|fixed|flying|delta)wing|glider|autogyro|"
    r"gyrocopter|helicopter|airship|balloon|rover|ackermann|mecanum|boat|uuv|submarine|under[ _-]?water|spacecraft|"
    r"(_fw|(?<![a-z])(car|heli|ship))(?![a-z])", re.I)


def kind(facts: dict, intake: dict, matches: list[dict]) -> tuple[str | None, str | None]:
    """The kind of body, or None and the sentence that says why the files do not show it. A person can name the kind in the
    intake. That settles what the files leave open, and it never overrules what they show."""
    sure = [one for one in facts["facts"] if one["status"] == "confirmed"]
    said = intake.get("body")
    if "firmware" in intake:
        if said not in (None, "multirotor"):
            return None, _unknown(f"a person said {said}, but a firmware for a drone was named")
        against = _no_multirotor(sure) or _typed_other(facts, intake["firmware"])
        return (None, _unknown(f"a firmware for a drone was named, but {against}")) if against else ("multirotor", None)
    if said == "multirotor":
        return None, _unknown("a person said multirotor, but no firmware was named")
    known = [one for one in matches if one["level"] != "L0" and one["role"] not in SAYS_NOTHING]
    base = [one for one in known if one["role"].startswith("base.")]
    arm = [one for one in known if one["role"].startswith("arm.")]
    if "picked" in facts and (base or arm):
        sure, base, arm = _of_the_picked(facts, sure, base, arm)
    if not base and not arm and not said:
        return None, "The files show no base and no arm that Hive knows how to command, and no firmware was named: the kind of body is unknown."
    named = said or ("wheeled_base_with_arm" if base and arm else "wheeled_base" if base else "fixed_arm")
    drives, reaches = named.startswith("wheeled"), named.endswith("arm")
    why = None
    if base and not drives:
        why = "something takes a speed for the whole robot"
    elif arm and not reaches:
        why = "a program moves the joints of an arm"
    why = (why or _other_kind(sure, drives, bool(said))
           or (_against_a_base(sure, base, reaches, bool(said)) if drives else _against_a_fixed_arm(sure, bool(said)))
           or (_against_an_arm(sure, bool(said)) if reaches else None))
    if why:
        return None, _unknown(f"a person said {said}, but {why}" if said else why)
    return named, None


def _of_the_picked(facts: dict, sure: list[dict], base: list[dict], arm: list[dict]) -> tuple[list[dict], list[dict], list[dict]]:
    """The signs without those of another robot in the same code, such as the arm on wheels beside the arm alone: when the
    picked setup loads the settings of one of the two and not those of the other. The arm alone can be one that Hive does not know.
    Where nothing drives, the settings of wheels go only when the model that the setup starts shows that it has none, and when
    nothing that it starts may read them."""
    settings = {one["id"]: one["sources"][0] for one in sure
                if one["kind"] == "parameter" and one["sources"][0].get("kind") == "param_file"}
    files = {(one["input"], one["file"]): one for one in settings.values()}
    left = {place for place, source in files.items() if not startup.loading(facts, source, maybe=True)}
    if not base:
        model = [one for one in sure if one["kind"] == "joint"]
        whole = model and {one["sources"][0].get("input") for one in model} <= startup.expanded(facts)
        if not whole or any(map(_is_wheel, model)):
            return sure, base, arm
        left = {place for place in left if not _may_be_read(facts, files[place])}
    others = {ident for ident, source in settings.items() if (source["input"], source["file"]) in left}
    own = [one for one in sure if one["id"] not in others]
    if not base:
        return own, base, arm

    def runs(found: list[dict]) -> bool:  # a broadcaster tells of any joint, so it is no sign of wheels
        named = [set(one.get("interface", ())) for one in found if one["role"] != "base.wheel_state"]
        return any(not one or one - others for one in named)  # a match can name one controller in several files

    if not arm:
        return sure, base if runs(base) or not _row(sure) else [], arm
    if runs(base) == runs(arm):
        return sure, base, arm
    return (own, base, []) if runs(base) else (own, [], arm)


def _may_be_read(facts: dict, source: dict) -> bool:
    """Whether something that the picked setup starts may read this settings file without that a launch file shows it: a start
    that nobody read, a program of the package that holds the file or of one that needs that package, or a program that gets
    the name of the file or of a folder above it. In no package: any program that is not released."""
    if any(one["id"].startswith("setup") and NOT_READ.search(one["text"]) for one in facts.get("gaps", ())):
        return True
    holds = max((one for one in facts["packages"] if one["source"].get("input") == source["input"]
                 and source["file"].startswith(startup._folder(one))), key=lambda one: len(startup._folder(one)), default=None)
    near = holds and {holds["name"]} | {one["name"] for one in facts["packages"]
                                        if any(other["name"] == holds["name"] for other in one.get("depends", ()))}
    for node in startup.started(facts):
        package = node.get("package", "")
        if not package or (package in near if near else released.version_of(package) is None):
            return True
        words = [*node.get("arguments", ()), *(one.get("file", one.get("value")) for one in node["settings"])]
        if any(isinstance(word, str) and _names(word, source["file"]) and _may_mean(facts, node | {"file": word}, source) for word in words):
            return True
    return False


def _may_mean(facts: dict, entry: dict, source: dict) -> bool:
    """Whether a word that ends like this file may be it: it is, or nobody knows which file it is."""
    return startup._loads(facts, entry, source) or not startup._is_known(facts, entry)


def _names(word: str, file: str) -> bool:
    """Whether a word of a launch file, such as --config=x/wheels.yaml or x/config/, ends in this file or a folder above it."""
    *folders, name = file.split("/")
    last = re.split("[/=]", word.rstrip("/"))[-1]
    return last == name or "/" in word.lstrip("/") and last in folders  # /base is the name of a topic or a frame


def _not_shown(facts: dict, body: str) -> str:
    """What this kind of body has and no file shows."""
    sure = [one for one in facts["facts"] if one["status"] == "confirmed"]
    missing = []
    if body.startswith("wheeled") and not _wheels(sure):
        missing.append("wheels")
    if body.endswith("arm") and not _moving(sure):
        missing.append("the joints of an arm")
    return " or ".join(missing)


def on_a_word(facts: dict, intake: dict, body: str) -> dict[str, str]:
    """What the review says when the word of a person names a kind of body that no file shows, or one that a name in the files
    speaks against."""
    if "body" not in intake or body == "multirotor":
        return {}
    missing = _not_shown(facts, body)
    against = _other_kind([one for one in facts["facts"] if one["status"] == "confirmed"], body.startswith("wheeled"), False)
    said = [f"Nothing in the files shows {missing}."] * bool(missing) + [f"But {against}."] * bool(against)
    return {"compose.body": " ".join([f"The kind of body, {body}, is the word of a person ({intake['by']}) in the intake.", *said])} if said else {}


def not_seen(facts: dict, body: str) -> list[dict]:
    """The gap of a kind that comes only from what the programs take, while no file shows the body. Another kind of robot
    can take the same commands, so nothing may move until that is settled."""
    missing = _not_shown(facts, body)
    if not missing:
        return []
    text = (f"The kind of body is {body}, only because of what the programs take: nothing in the files shows {missing}. The body "
            "file (URDF) of this robot settles it when it shows them. So does a person who names the kind in the intake (body), "
            "for example for a robot on tracks.")
    return [{"id": "body.not_seen", "kind": "low_confidence_match", "about": "body", "blocks": "all_motion", "closed_by": "person",
             "text": text}]


def airframe(facts: dict, intake: dict) -> list[dict]:
    """The gap of a drone whose own export does not name a multirotor, or names another airframe than the person. What is typed
    never settles the kind of body: it is shown to the person who does."""
    if "firmware" not in intake:
        return []
    typed = intake["firmware"]
    said = _export_says(facts)
    gap = {"id": "body.airframe", "about": "body", "blocks": "all_motion", "closed_by": "person"}
    if said is None:
        return [gap | {"kind": "low_confidence_match", "text":
                       f"No export of this drone that Hive could read shows a multirotor. A person typed {_typed(typed)}. Only an "
                       "export settles it, when CA_AIRFRAME, MAV_TYPE or SYS_AUTOSTART in it names one."}]
    numbers, own = _numbers(typed), {one["value"] for one in _exported(facts, "SYS_AUTOSTART")}
    # The numbers of another release are compared as well: a false alarm is for a person to see, a wrong vehicle would fly.
    if _names_other(typed) or numbers & NO_MULTIROTOR["SYS_AUTOSTART"] or numbers and own and not numbers & own:
        named = next((one for one in _exported(facts, "SYS_AUTOSTART") if numbers), said)
        return [gap | {"kind": "conflict", "source": named["sources"][0], "text":
                       f"{named['name']} is {named['value']:g} in the export of this drone, which shows a multirotor. A person typed "
                       f"{_typed(typed)}. The two do not agree."}]
    return []


def _typed(firmware: dict) -> str:
    airframe, build_target = (text if len(text) <= 40 else f"{text[:37]}..." for text in
                              (firmware["airframe"], firmware["build_target"]))
    return f'the airframe "{airframe}" and the build target "{build_target}"'


def _typed_other(facts: dict, firmware: dict) -> str | None:
    """The typed words that name another vehicle, when the export does not speak for a multirotor."""
    if _names_other(firmware) and _export_says(facts) is None:
        return f"a person typed {_typed(firmware)}, and that is no multirotor"
    return None


def _names_other(firmware: dict) -> bool:
    words = f"{firmware['airframe']} | {firmware['build_target']}"
    known = RELEASE.match(firmware["version"])  # another release can give a number to another vehicle
    return bool(OTHER_VEHICLE.search(words) or known and _numbers(firmware) & NO_MULTIROTOR["SYS_AUTOSTART"])


def _numbers(firmware: dict) -> set[int]:
    """The numbers of airframe scripts in the typed airframe."""
    return {int(number) for number in re.findall(r"(?<!\d)\d{4,5}(?!\d)", firmware["airframe"])}


def _export_says(facts: dict) -> dict | None:
    """The setting in the drone's own export that names a multirotor."""
    if any(one["value"] == CUSTOM[1] for one in _exported(facts, CUSTOM[0])):
        return None
    return next((one for name, numbers in MULTIROTOR.items() for one in _exported(facts, name) if one["value"] in numbers), None)


def _exported(facts: dict, name: str) -> list[dict]:
    inputs = {one["id"]: one for one in facts.get("inputs", ())}
    return [one for one in facts["facts"] if one["kind"] == "parameter" and one.get("name") == name and one["status"] == "confirmed"
            and type(one["value"]) in (int, float) and join_record.exported(one, inputs)]


def _unknown(why: str) -> str:
    return f"The kind of body is unknown: {why}."


def _against_a_base(sure: list[dict], base: list[dict], reaches: bool, told: bool) -> str | None:
    """A person who names a base says with it that it drives without the wheels, such as on tracks."""
    wheels, moving = _wheels(sure), _moving(sure)
    if not told and not wheels and moving:
        return f"something takes a speed for the whole robot, but none of its joints is a wheel, such as {moving[0]['value']}"
    if not told and not wheels and not any(one["level"] in ("L3", "L4") and one["role"] not in TELLS for one in base):
        return "nothing takes a speed for the whole robot for sure, and nothing in the files shows wheels"
    if not reaches and (row := _row(sure)):
        names = ", ".join(one["value"] for one in row[:ARM_JOINTS])
        return f"it drives, and it has joints one after another as an arm has ({names}), but nothing known moves them"
    return None


def _against_a_fixed_arm(sure: list[dict], told: bool) -> str | None:
    wheels = _wheels(sure)
    if wheels:
        moves = "" if told else "a program moves the joints of an arm, and "
        return f"{moves}{_name(wheels[0])} speaks of wheels, but nothing known drives them"
    return None


def _against_an_arm(sure: list[dict], told: bool) -> str | None:
    """Joints that are in the files have to hang together as those of an arm do. Files without any joint say nothing."""
    if not _moving(sure):
        return None
    arms = [row for row in rows(sure) if len(row) >= ARM_JOINTS]
    if not arms:
        moves = "" if told else "a program moves the joints of an arm, but "
        return f"{moves}the files show no {ARM_JOINTS} joints one after another, as an arm has"
    first = {row[0]["id"]: row[0]["sources"][0]["file"] for row in arms}
    file, count = Counter(first.values()).most_common(1)[0]
    if count > MOST_ARMS:
        return f"{file} shows {count} rows of joints on one body, more than the arms of a robot"
    return None


def _no_multirotor(sure: list[dict]) -> str | None:
    for one in sure:
        number = one.get("value")
        if one["kind"] == "parameter" and type(number) in (int, float) and number in NO_MULTIROTOR.get(one.get("name"), ()):
            return f"{one['name']} is {number:g}, and that is no multirotor"
    wheel = next((one for one in _moving(sure) if _is_wheel(one)), None)
    return f"the joint {wheel['value']} is a wheel" if wheel else None


def _other_kind(sure: list[dict], base: bool, told: bool) -> str | None:
    """A word for a part or a deed that no robot with wheels and no arm has. Once the joints show the wheels or the arm, or a
    person names the kind, only the robot's own parts count: a topic can be about a drone that it follows, and a setting about the legs of a table.

    Legs that stand still are those of a table. With wheels no other part that stands still counts either: many robots on
    tracks have a hull."""
    moving = _moving(sure)
    shown = told or (any(map(_is_wheel, moving)) if base else bool(moving))
    for one in sure:
        if one["kind"] in (("joint", "link") if shown else NAMED):
            # The name of a parameter is often a formula (v_knee); what it is set to can be the name of a joint.
            found = _words(one.get("value"))
            for what, words in OTHER_KINDS.items():
                if found & words and not (shown and (base or what == "walks") and _stands_still(one, sure)):
                    return f"{_name(one)} has the word {min(found & words)}, as of a robot that {what}"
    return None


def _stands_still(part: dict, sure: list[dict]) -> bool:
    """A part that a fixed joint holds, or the one that carries all others. Of a link without a joint nobody can tell."""
    joints = [one for one in sure if one["kind"] == "joint"]
    held = [part] if part["kind"] == "joint" else [one for one in joints if one.get("child") == part["value"]]
    return all(one.get("joint_type") == "fixed" for one in held) if held else any(
        one.get("parent") == part["value"] for one in joints)


def _wheels(sure: list[dict]) -> list[dict]:
    """What shows that the robot itself has wheels: a joint that turns, a setting of a drive, a message about its wheels."""
    return [one for one in sure if _is_wheel(one) and one.get("joint_type") != "fixed" or _sets_wheels(one)
            or one["kind"] == "topic" and one.get("message_type", "").rpartition("/")[2].startswith("Wheel")]


def _is_wheel(one: dict) -> bool:
    return one["kind"] == "joint" and "wheel" in NO_DRIVE.sub("", one["value"].lower())


def _sets_wheels(one: dict) -> bool:
    text = NO_DRIVE.sub("", f"{one.get('name')} {one['value']}".lower())
    return one["kind"] == "parameter" and "wheel" in text and bool(_words(text.replace("wheelbase", "base")) & DRIVE)


def _moving(sure: list[dict]) -> list[dict]:
    return [one for one in sure if one["kind"] == "joint" and one.get("joint_type") in MOVING]


def _row(sure: list[dict]) -> list[dict]:
    """The longest row of joints when it is as long as that of an arm."""
    row = max(rows(sure), key=len, default=[])
    return row if len(row) >= ARM_JOINTS else []


def rows(sure: list[dict]) -> list[list[dict]]:
    """The joints that move one after another, from the body outwards to each part, without the ones that carry a wheel."""
    above = {one["child"]: one for one in sure if one["kind"] == "joint" and one.get("child")}
    ways = [_way(child, above) for child in above]
    carries = {one["id"] for way in ways if _is_wheel(way[0]) for one in way}
    return [[one for one in reversed(way) if one.get("joint_type") in MOVING and one["id"] not in carries] for way in ways]


def _way(child: str, above: dict[str, dict]) -> list[dict]:
    """The joints from this part back to the body. A ring of joints, which no body has, ends the way."""
    way, seen = [], set()
    while child in above and child not in seen and len(way) < LONGEST:
        seen.add(child)
        way.append(above[child])
        child = above[child].get("parent")
    return way


def _name(one: dict) -> str:
    return f"the {one['kind']} {one.get('name') or one.get('value')}"


def _words(value) -> set[str]:
    """The words of a name or of a list of names: FL_hip, LHipYaw and take_off give hip, hip and takeoff."""
    text = re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", str(value)).lower()
    return set(re.findall("[a-z]+", text.replace("take_off", "takeoff").replace("take off", "takeoff")))
