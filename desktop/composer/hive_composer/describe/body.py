"""The kind of body, from what the robot's own files show. A speed command says that a robot moves and not on what, and a
trajectory says that joints move and not that they are an arm. So a second sign has to agree: a wheel for a base that
drives, joints for an arm. Signs that do not agree, or that are too few, name no kind.
"""

import re
from collections import Counter

MOVING = ("revolute", "prismatic", "continuous")
ARM_JOINTS = 3  # one after another and not on the way to a wheel: more than a camera that turns and tilts has
MOST_ARMS = 2  # in one file; what has more rows of joints on one body walks on them, or is a hand
LONGEST = 100  # joints on the way from a part to the body. No robot has more, and a made-up file must not take all the time
NO_DRIVE = re.compile(r"(steering|mouse)[_ ]?wheel")
DRIVE = {"radius", "separation", "base", "diameter", "joint", "joints", "names", "omni", "mecanum"}
SAYS_NOTHING = ("base.joystick_input", "arm.joint_state")  # every kind of robot can have these
OTHER_KINDS = {
    "walks": {"leg", "legs", "hip", "knee", "thigh", "calf", "shin", "ankle", "gait"},
    "flies": {"takeoff", "rotor", "rotors", "quadrotor", "multirotor", "copter", "drone", "uav"},
    "swims or flies": {"propeller", "propellers", "thruster", "thrusters"},
    "swims": {"rudder", "hull"},
}
NAMED = ("joint", "link", "topic", "service", "action", "parameter", "controller")
# PX4 v1.18.0: src/modules/control_allocator/module.yaml line 11 and src/modules/mavlink/mavlink_params.yaml line 41.
# The numbers that name a vehicle which is no multirotor. 9 (custom) and a type of 0 (generic) name none.
NO_MULTIROTOR = {"CA_AIRFRAME": {1, 2, 3, 4, 5, 6, 7, 10, 11, 12, 13, 14, 15},
                 "MAV_TYPE": {1, 3, 4, 7, 8, 10, 11, 12, 19, 20, 21, 22, 23}}


def kind(facts: dict, intake: dict, matches: list[dict]) -> tuple[str | None, str | None]:
    """The kind of body, or None and the sentence that says why the files do not show it."""
    sure = [one for one in facts["facts"] if one["status"] == "confirmed"]
    if "firmware" in intake:
        against = _no_multirotor(sure)
        return (None, _unknown(f"a firmware for a drone was named, but {against}")) if against else ("multirotor", None)
    known = [one for one in matches if one["level"] != "L0" and one["role"] not in SAYS_NOTHING]
    base = [one for one in known if one["role"].startswith("base.")]
    arm = [one for one in known if one["role"].startswith("arm.")]
    if not base and not arm:
        return None, "The files show neither a base nor an arm, and no firmware was named: the kind of body is unknown."
    why = (_other_kind(sure, base) or (_against_a_base(sure, base, arm) if base else _against_a_fixed_arm(sure))
           or (_against_an_arm(sure) if arm else None))
    if why:
        return None, _unknown(why)
    if base:
        return "wheeled_base_with_arm" if arm else "wheeled_base", None
    return "fixed_arm", None


def not_seen(facts: dict, body: str) -> list[dict]:
    """The gap of a kind that comes only from what the programs take, while no file shows the body. Another kind of robot
    can take the same commands, so nothing may move until that is settled."""
    sure = [one for one in facts["facts"] if one["status"] == "confirmed"]
    missing = []
    if body.startswith("wheeled") and not _wheels(sure):
        missing.append("wheels")
    if body.endswith("arm") and not _moving(sure):
        missing.append("the joints of an arm")
    if not missing:
        return []
    text = (f"The kind of body is {body}, only because of what the programs take: nothing in the files shows "
            f"{' or '.join(missing)}. The body file (URDF) of this robot settles it when it shows them.")
    if "wheels" in missing:  # hive.intake/v1 has no field in which a person can name the kind
        text += " For a robot without wheels, such as one on tracks, nobody can settle it yet."
    return [{"id": "body.not_seen", "kind": "low_confidence_match", "about": "body", "blocks": "all_motion", "closed_by": "person",
             "text": text}]


def _unknown(why: str) -> str:
    return f"The kind of body is unknown: {why}."


def _against_a_base(sure: list[dict], base: list[dict], arm: list[dict]) -> str | None:
    wheels, moving = _wheels(sure), _moving(sure)
    if not wheels and moving:
        return f"something takes a speed for the whole robot, but none of its joints is a wheel, such as {moving[0]['value']}"
    if not wheels and not any(one["level"] in ("L3", "L4") for one in base):
        return "something may take a speed for the whole robot, but that is not sure and nothing in the files shows wheels"
    row = [] if arm else max(_rows(sure), key=len, default=[])
    if len(row) >= ARM_JOINTS:
        names = ", ".join(one["value"] for one in row[:ARM_JOINTS])
        return f"it drives, and it has joints one after another as an arm has ({names}), but nothing known moves them"
    return None


def _against_a_fixed_arm(sure: list[dict]) -> str | None:
    wheels = _wheels(sure)
    if wheels:
        return f"a program moves the joints of an arm, and {_name(wheels[0])} speaks of wheels, but nothing known drives them"
    return None


def _against_an_arm(sure: list[dict]) -> str | None:
    """Joints that are in the files have to hang together as those of an arm do. Files without any joint say nothing."""
    if not _moving(sure):
        return None
    rows = [row for row in _rows(sure) if len(row) >= ARM_JOINTS]
    if not rows:
        return f"a program moves the joints of an arm, but the files show no {ARM_JOINTS} joints one after another, as an arm has"
    first = {row[0]["id"]: row[0]["sources"][0]["file"] for row in rows}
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


def _other_kind(sure: list[dict], base: list[dict]) -> str | None:
    """A word for a part or a deed that no robot with wheels and no arm has. Once the joints show the wheels or the arm, only
    the robot's own parts count: a topic can be about a drone that it follows, and a setting about the legs of a table."""
    moving = _moving(sure)
    shown = any(map(_is_wheel, moving)) if base else bool(moving)
    for one in sure:
        if one["kind"] in (("joint", "link") if shown else NAMED):
            # The name of a parameter is often a formula (v_knee); what it is set to can be the name of a joint.
            found = _words(one.get("value"))
            for what, words in OTHER_KINDS.items():
                if found & words:
                    return f"{_name(one)} has the word {min(found & words)}, as of a robot that {what}"
    return None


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


def _rows(sure: list[dict]) -> list[list[dict]]:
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
