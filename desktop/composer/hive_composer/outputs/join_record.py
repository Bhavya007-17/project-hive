"""composer.join-record: identity, address, command inputs, stop and other command sources of one robot.

The address comes from the service's settings, never from the code. The code says how the robot is commanded.
Measured fields are added when the robot joins; a part that the code does not settle is left out and gets a gap.
"""

from __future__ import annotations

import re
from pathlib import PurePosixPath

from hive_common import pages

from .. import shapes
from ..describe import startup

NETWORK = ("host_name", "ip", "ros_domain_id")  # what a person decides for every robot
# What the files of the robot say too: (fact kind, name of the variable).
IN_FILES = {
    "ros_domain_id": ("parameter", "ROS_DOMAIN_ID"),
    "ros_distro": ("ros_distro", None),
    "middleware": ("middleware", None),
}
CHANNELS = {"topic": "ros_topic", "action": "ros_action", "service": "ros_service", "mavlink_message": "mavlink"}
MAVLINK_PORT = 14550  # site/notes/software/composer.md, "Join record": drone address udpout://10.42.0.13:14550
HIVE_SYSTEM, HIVE_COMPONENT = 245, 190  # the same notes: Hive ground station id
SETPOINT_RATE_HZ = 20  # the same notes, "Rate Hive sends drone setpoints"
# What Hive needs before it arms a PX4 drone; the same list as contracts/package/examples/join_record--drone.json.
FAILSAFES = (
    ("COM_RC_IN_MODE", 0),
    ("NAV_RCL_ACT", 3),
    ("COM_RC_LOSS_T", 0.5),
    ("COM_RCL_EXCEPT", 0),
    ("COM_OBL_RC_ACT", 4),
    ("COM_OF_LOSS_T", 1),
    ("NAV_DLL_ACT", 3),
    ("COM_DL_LOSS_T", 5),
    ("COM_DLL_EXCEPT", 0),
    ("COM_HOME_EN", 0),
)


# The values the notes on the Composer allow beside the required one (composer.md, "Join record", "When something fails").
def _fits(name: str, value, want) -> bool:
    if name == "COM_OF_LOSS_T":
        return value <= want
    if name == "COM_OBL_RC_ACT":
        return value in (0, want)  # Position or Land
    return value == want


# Each failsafe that can make PX4 1.18.0 return, with the value that does it, from the parameter definitions of that
# release (PX4-Autopilot 935addf1). Return is unsafe indoors. Battery failsafes are not read (AGENTS.md).
# COM_QC_ACT belongs to a VTOL only and a multirotor has no quadchute.
RETURN = {
    "NAV_RCL_ACT": 2,
    "NAV_DLL_ACT": 2,
    "COM_OBL_RC_ACT": 3,
    "GF_ACTION": 3,
    "COM_GNSSLOSS_ACT": 1,
    "COM_ACT_FAIL_ACT": 3,
    "COM_PARACHUTE": 3,
    "COM_ARM_ODID": 3,
    "COM_WIND_MAX_ACT": 3,
    "COM_POS_LOW_ACT": 3,
    "NAV_TRAFF_AVOID": 2,
}
FLIGHT_TIME = "COM_FLT_TIME_MAX"  # seconds; above 0 the drone returns when the time is over
DRONE_STOP = "Hold the present place with position targets, then land"
# Hive's own stop, for a robot that has none: what ends a command of this role (site/notes/software/safety.md, "Gateway
# latches and holds the stop", steps 4 and 6), and the kind of stream that shows it. A gripper keeps its grip in a stop.
OWN_STOP = "Hive's own stop: "
STOPS = {"base.velocity_command": ("zero speed on {}", "odometry"),
         "arm.trajectory_action": ("cancel the goal of {}", "joint_states")}
NO_STOP_NEEDED = ("gripper", "sensor")  # a gripper keeps its grip, and the motor of a LiDAR moves nothing of the robot
# The robot's own stop, by the type of its call. The topic that shows it is true while the robot is stopped.
STOP_ROLES = {"trigger": "base.stop_command", "reset": "base.stop_reset"}
STOP_CALLS = {"std_srvs/srv/Trigger": "{}", "std_msgs/msg/Bool": "true on {}"}
LINKS = ("MAV_0_CONFIG", "MAV_1_CONFIG", "MAV_2_CONFIG")  # the port of each MAVLink link; 0 is off (src/modules/mavlink/module.yaml)
USABLE = ("confirmed", "set_by_rule")
TWISTS = {"geometry_msgs/msg/Twist", "geometry_msgs/msg/TwistStamped"}
MUX = "twist_mux"
# One input of twist_mux, and of the twist_mux_controller of Husarion, which holds them under cmd_vel_inputs. A launch file
# may also give one input, or all of them, as a whole that nobody can read.
MUX_INPUT = re.compile(r"(?:topics|cmd_vel_inputs)(?:\.(?P<input>[^.]+)(?:\.(?P<word>topic|priority))?)?")


class NoRecord(ValueError):
    """The record cannot be made. The text says why."""


def namespace(robot_id: str) -> str:
    return "/" + robot_id.replace("-", "_")


def on_hive(robot_id: str, name: str) -> str:
    """The name on Hive's side: in the namespace of the robot. A robot whose own names stand there already keeps them."""
    space, name = namespace(robot_id), "/" + name.strip("/")
    return name if name.startswith(f"{space}/") else space + name


def build(intake: dict, body: str, network: dict, facts: dict, description: dict, matches: dict, cards: list,
          library) -> tuple:
    """(hive.join_record/v1, gaps). `intake` is the person's hive.intake/v1, `description` is what describe.manifest made
    of these facts and matches, and `cards` what stream_cards made of them. A join field that the person left out is unknown, never "none"."""
    pages.check(intake, "hive.intake/v1")
    robot_id = intake["robot_id"]
    if missing := [key for key in NETWORK if key not in network]:
        raise NoRecord(f"The network settings of {robot_id} do not name {', '.join(missing)}.")
    shapes.check_against(matches, facts)
    described = {one["id"]: one for one in description["facts"]}
    by_id = {one["id"]: one for one in facts["facts"]}
    flies = body == "multirotor"
    gaps: list[dict] = []
    inputs, unknown = [], False
    for match in filter(shapes.binds, matches["matches"]):
        role = library.roles[match["role"]]
        if role["direction"] != "robot_takes" or match["role"] in STOP_ROLES.values():
            continue
        made = _input(robot_id, network, match, role, described, by_id)
        if made is None:
            unknown = True
            gaps.append(
                _gap(
                    f"join.input.{match['part']}.{_word(role)}",
                    "conflict",
                    match["role"],
                    "The code does not settle the name under which this command is taken.",
                    "nothing",
                    "person",
                )
            )
            continue
        if made not in inputs:
            inputs.append(made)
    for ident in sorted({one["id"] for one in inputs if [o["id"] for o in inputs].count(one["id"]) > 1}):
        unknown = True
        inputs = [one for one in inputs if one["id"] != ident]
        gaps.append(
            _gap(
                f"join.two_parts.{ident}",
                "conflict",
                ident,
                "Two parts take this command and the description names only one of their topics.",
                "all_motion",
                "person",
            )
        )
    for one in inputs:
        if "timeout_s" not in one and one["channel"] != "mavlink":
            gaps.append(
                _gap(
                    f"join.timeout.{one['id']}",
                    "calibration_required",
                    one["id"],
                    "The code does not say how long the robot goes on without a new command.",
                    "nothing",
                    "live_test",
                )
            )
    commands = _commands(robot_id, inputs, matches, by_id)
    muxes = _muxes(facts, commands | {intake.get("command_entry", "").removeprefix(namespace(robot_id)).lstrip("/")})
    sources, complete = _sources(intake, facts, commands, _types(inputs), muxes, gaps)
    past = bool(_types(inputs) & TWISTS) and any(all(one["hive"] is False for one in found) for found in muxes)
    if past:
        text = ("The robot has a multiplexer of commands, and none of its inputs is Hive's. Hive would send past it and past the rank of a person. "
                "The owner adds an input for Hive below that of the person.")
        gaps.append(_gap("join.no_mux_input", "missing_role", "command_inputs", text, "all_motion", "robot_owner"))
    secured = _secured(facts)
    security = "unknown" if secured or "security" not in intake else "none"
    if "security" not in intake:
        gaps.append(_unanswered("security", "Nobody said how the robot is secured, so Hive only reads."))
    elif secured:
        text = f"The person says that the robot has no security, and {secured}. Hive only reads."[:300]
        gaps.append(_unanswered("security", text, "conflict"))
    entry = _entry(intake, inputs, robot_id, gaps)
    hovers = flies and _has(matches, "base.position_setpoint")
    calls = {match["role"]: _input(robot_id, network, match, library.roles[match["role"]], described, by_id)
             for match in matches["matches"] if match["role"] in STOP_ROLES.values() and shapes.binds(match)}
    stop = _drone_stop(cards) if hovers else None if flies else _stop(robot_id, matches, described, calls, inputs, cards)
    unstopped: list[str] = []
    if stop is None and not flies:
        stop, unstopped = _own_stop(inputs, cards)
    if not inputs:
        gaps.append(
            _gap(
                "join.no_command_input",
                "missing_role",
                "command_inputs",
                "The code shows no way to command this robot, so Hive only reads.",
                "all_motion",
                "person",
            )
        )
    if stop is None:
        gaps.append(
            _gap(
                "join.no_stop",
                "missing_role",
                "stop",
                "The code shows no stop with a state to read"
                + (f", and Hive's own stop does not reach the {' and the '.join(unstopped)}" if unstopped else "")
                + ", so Hive only reads.",
                "all_motion",
                "robot_owner",
            )
        )
    elif hives_own(stop):
        text = ("The files show no stop of the robot's own that Hive can surely use. Hive's own stop counts once its test has passed. "
                "Until then only cutting the power surely stops it.")
        if beside := [one["target"] for one in inputs if one["id"] not in STOPS and one["id"].partition(".")[0] not in NO_STOP_NEEDED]:
            text += f" It does not end what is sent to {', '.join(beside)}."
        gaps.append(_gap("join.hives_own_stop", "calibration_required", "stop", text[:300], "nothing", "live_test"))
    elif not flies:
        text = "The robot says itself whether its stop holds the base. Nothing in the files shows that the stop reaches the wheels: it counts once it has ended a motion."
        others = [one for one in inputs if one["part"] != f"{robot_id}/base"]
        if arm := _own_stop(others, cards)[0]:
            text += f" It is for the base only. For the rest: {arm['trigger'].removeprefix(OWN_STOP)}."
        gaps.append(_gap("join.robots_stop", "calibration_required", "stop", text[:300], "nothing", "live_test"))
    unsafe = _failsafes(facts) if flies else []
    gaps += _as_one(unsafe, facts)
    gaps += _links_off(facts) if flies else []
    record = {
        "schema": "hive.join_record/v1",
        "robot_id": robot_id,
        "namespace": namespace(robot_id),
        **{key: network[key] for key in (*NETWORK, "mac", "ros_distro", "middleware") if key in network},
        **({"mac": intake["mac"]} if "mac" in intake else {}),
        "security_mode": security,
        "may_command": bool(inputs) and not unknown and complete and not past and entry and security == "none" and stop is not None,
        "command_inputs": inputs,
        "other_command_sources": sources,
        "settings_to_change": sorted(
            {gap["text"] for gap in [*facts["gaps"], *description["gaps"], *unsafe] if gap["kind"] == "unsafe_setting"}
        ),
    }
    for key, (kind, name) in IN_FILES.items():
        said = {
            str(one["value"]): _said(one)
            for one in reversed(facts["facts"])
            if one["kind"] == kind and name in (None, one.get("name")) and one["status"] == "confirmed"
        }
        if key not in record and len(said) == 1:
            record[key] = min(said)
        elif others := [text for value, text in sorted(said.items()) if value != str(record.get(key))]:
            first = f"The network settings say {record[key]}" if key in record else others.pop()
            text = f"{first}, and {others[0]}."[:300]
            gaps.append(_gap(f"join.{key}", "conflict", key, text, "nothing", "person"))
    orders = [_order(inputs) for inputs in muxes]
    if orders and orders[0] and orders.count(orders[0]) == len(orders):
        record["priority"] = orders[0]
    elif orders:
        text = f"The settings in {', '.join(sorted({one['file'] for inputs in muxes for one in inputs}))} do not settle which command source wins."
        gaps.append(_gap("join.priority", "conflict", "priority", text[:300], "nothing", "person"))
    if stop is not None:
        record["stop"] = stop
    if flies:
        record["mavlink"] = {
            "address": f"udpout://{network['ip']}:{MAVLINK_PORT}",
            "hive_system_id": HIVE_SYSTEM,
            "hive_component_id": HIVE_COMPONENT,
            "required_settings": [{"name": name, "want": want} for name, want in FAILSAFES],
        }
    return pages.check(record), gaps


def _failsafes(facts: dict) -> list[dict]:
    """One gap for each PX4 setting of the drone's own export that can make it return, that is not the required one,
    or that the export does not give. A setting that is not there is unknown, never the default of PX4."""
    wanted = dict(FAILSAFES)
    inputs = {one["id"]: one for one in facts["inputs"]}
    gaps = []
    for name in sorted({*wanted, *RETURN, FLIGHT_TIME}):
        said = [
            one
            for one in facts["facts"]
            if one["kind"] == "parameter"
            and one.get("name") == name
            and one["status"] == "confirmed"
            and exported(one, inputs)
        ]
        wrong = (
            None
            if said
            else (
                f"No export of this drone that Hive could read gives {name}, so what the drone does there is unknown.",
                None,
            )
        )
        for one in said:
            value, source = one["value"], one["sources"][0]
            place = f"{name} is {value} in {source['file']} line {source['lines'][0]}"
            if value == RETURN.get(name) or name == FLIGHT_TIME and value > 0:
                wrong = (f"{place}: a failsafe can make the drone return, which is unsafe indoors.", source)
            elif name in wanted and not _fits(name, value, wanted[name]):
                wrong = (f"{place}. Required is {wanted[name]}.", source)
            if wrong:
                break
        if wrong:
            ident = f"unsafe.px4.{name.lower()}"
            gap = _gap(ident, "unsafe_setting", name, wrong[0][:300], "all_motion", "robot_owner")
            gaps.append(gap | ({"source": wrong[1]} if wrong[1] else {}))
    return gaps


def _links_off(facts: dict) -> list[dict]:
    """A gap when the drone's own export switches off every MAVLink link, because Hive commands a drone over MAVLink."""
    inputs = {one["id"]: one for one in facts["inputs"]}
    said = [
        one
        for one in facts["facts"]
        if one["kind"] == "parameter"
        and one.get("name") in LINKS
        and one["status"] == "confirmed"
        and exported(one, inputs)
    ]
    if {one["name"] for one in said} != set(LINKS) or any(one["value"] != 0 for one in said):
        return []
    source = said[0]["sources"][0]
    text = (
        f"{', '.join(LINKS)} are all 0 in {source['file']}, so PX4 opens no MAVLink link on its ports. USB has a setting "
        "of its own, SYS_USB_AUTO. Nothing says how Hive reaches this drone."
    )
    gap = _gap("join.mavlink_off", "conflict", "mavlink", text[:300], "all_motion", "robot_owner")
    return [gap | {"source": source}]


def _as_one(unsafe: list[dict], facts: dict) -> list[dict]:
    """Where Hive read no value of an export at all, every one of these gaps has the same cause, and one gap says it."""
    inputs = {one["id"]: one for one in facts["inputs"]}
    values = (one for one in facts["facts"] if one["kind"] == "parameter" and one["status"] == "confirmed")
    if not unsafe or any(exported(one, inputs) for one in values):
        return unsafe
    given = any(one["kind"] == "param_file" for one in facts["inputs"])
    cause = "Hive could read no value in the parameter file that was given" if given else "No parameter file was given"
    text = f"{cause} for this drone, so none of the {len(unsafe)} PX4 settings that say what it does when something fails is known."
    return [_gap("unsafe.px4.all", "unsafe_setting", "px4_failsafes", text, "all_motion", "robot_owner")]


def exported(fact: dict, inputs: dict) -> bool:
    """Whether the drone itself says this: an export of its parameters that the intake gives, and no ROS parameter of the
    companion computer that happens to have the same name."""
    source = fact["sources"][0]
    name, read = source["file"], inputs[source["input"]]
    return name.lower().endswith((".params", ".parm")) and any(
        one["kind"] == "param_file" and (one["id"] == read["id"] or _lies_in(name, read, one))
        for one in inputs.values()
    )


def _lies_in(name: str, read: dict, given: dict) -> bool:
    """Whether the input `given` holds the file that was read under the input `read`: a file of the code is read once,
    under the first input that has it."""
    if "repository" not in given or (given["repository"], given.get("commit")) != (
        read.get("repository"),
        read.get("commit"),
    ):
        return False
    path = PurePosixPath(given["path"])
    return path == PurePosixPath(".") or PurePosixPath(name).is_relative_to(path)


def _unanswered(field: str, text: str, kind: str = "missing_role") -> dict:
    return _gap(f"join.{field}", kind, field, text, "all_motion", "person")


def _sources(
    intake: dict, facts: dict, commands: set[str], types: set[str], muxes: list, gaps: list
) -> tuple[list[dict], bool]:
    """The senders beside Hive, and whether the person's list holds all that the code shows.

    A sender that the code shows counts as named only when the person wrote its program's name."""
    named = intake.get("other_command_sources")
    words = {word.strip(".,:;()").lower() for one in named or [] for word in one.split()}
    found = [(gap["text"], _gap_names(facts, gap)) for gap in facts["gaps"] if gap["kind"] == "command_source"]
    found += _own_senders(facts, commands) + _unread_senders(facts, types) + _mux_senders(muxes)
    unnamed = list(dict.fromkeys(text for text, called in found if not words & {one.lower() for one in called}))
    sources = [{"what": one, "declared": True} for one in named or []]
    sources += [{"what": text[:200], "declared": False} for text in unnamed]
    if named is None:
        text = "Nobody listed the other senders of commands, so Hive only reads."
        gaps.append(_unanswered("other_command_sources", text, "command_source"))
    for number, text in enumerate(unnamed if named is not None else [], 1):
        text = f"The code shows a sender that the list does not name: {text}"[:300]
        gaps.append(_unanswered(f"undeclared_source{number if number > 1 else ''}", text, "command_source"))
    return sources, named is not None and not unnamed


def _gap_names(facts: dict, gap: dict) -> set[str]:
    """The gap of a sender starts with its name. Where that is the name of its own file, its program has it too."""
    name, file = gap["text"].split()[0], gap.get("source", {}).get("file", "")
    programs = [program for package in facts["packages"] for program in package["programs"] if file in program["files"]]
    return {name, *(one["name"] for one in programs if file.rpartition("/")[2] == name)}


def _commands(robot_id: str, inputs: list[dict], matches: dict, by_id: dict) -> set[str]:
    """Every word under which a command is taken: on Hive's side, in the code, and the MAVLink message."""
    names = {name for one in inputs for name in (one["target"], one["target"].removeprefix(namespace(robot_id)))}
    names |= {one["message_type"] for one in inputs if one["channel"] == "mavlink"}
    for match in filter(shapes.binds, matches["matches"]):
        if match["role"] in {one["id"] for one in inputs}:
            names |= {str(by_id[ident]["value"]) for ident in match["interface"]}
    return {name.lstrip("/") for name in names}


def _own_senders(facts: dict, commands: set[str]) -> list[tuple[str, set[str]]]:
    """(what, the words that name it) for each program of the robot's own that sends what Hive would send.

    A doubtful one counts too: nobody has shown that it does not run."""
    found = []
    for one in facts["facts"]:
        if one.get("direction") not in ("publishes", "calls"):
            continue
        names = {str(one["value"]), *(str(name.value) for name in startup.names_of(facts, one) or [])}
        if not commands & {name.lstrip("/") for name in names}:
            continue
        who, called = _named_as(facts, one.get("package"), one.get("sources", []))
        found.append((f"{who} sends {one['value']}, which is a command of this robot.", called))
    return found


def _types(inputs: list[dict]) -> set[str]:
    """The message types of the commands. A Twist and a TwistStamped drive the same wheels."""
    types = {one["message_type"] for one in inputs}
    return types | TWISTS if types & TWISTS else types


def _unread_senders(facts: dict, types: set[str]) -> list[tuple[str, set[str]]]:
    """Programs that send a command's type on a name that nobody can read: it may be the command."""
    found = []
    for one in facts["unclear"]:
        if one.get("direction") in ("publishes", "calls") and one.get("message_type") in types:
            who, called = _named_as(facts, one.get("package"), [one["source"]])
            found.append((f"{who} sends {one['message_type']} on a name that nobody can read.", called))
    return found


def _muxes(facts: dict, hive: set[str]) -> list[list[dict]]:
    """The inputs of each twist_mux: name, topic, priority, file, and whether it is the one of Hive. What nobody can read is
    None, and nobody can tell which input is the one of Hive when several have its topic.

    A launch file gives a node its settings in order, a parameter file or a single value, and the last one counts."""
    files: dict[tuple, list[dict]] = {}
    for one in facts["facts"]:
        if one["kind"] == "parameter" and MUX_INPUT.fullmatch(one.get("name", "")):
            files.setdefault(_mux_of(one), []).append(one)
    ways, taken = [], set()
    for node in startup.started(facts):
        name = node.get("name", node.get("package"))
        named = {mux: entries for mux, entries in files.items() if mux[1] == name}
        if not named and node.get("package") != MUX and not any(MUX_INPUT.fullmatch(one.get("name", "")) for one in node["settings"]):
            continue
        given = _mux_settings(facts, files, node)
        loaded = {_mux_of(one) for one in given if "sources" in one}
        taken |= loaded or set(named)
        ways += [(node, _mux_inputs(guessed, given)) for guessed in (not loaded and named.values()) or [[]]]
    ways += [(None, _mux_inputs(entries, [])) for mux, entries in files.items() if mux not in taken]
    found = []
    for node, inputs in ways:
        if node and node.get("package") == MUX:
            inputs = inputs or [{"name": MUX, "topic": None, "priority": None, "file": node["source"]["file"]}]
        elif not any(None not in (one["topic"], one["priority"]) for one in inputs):
            continue  # settings that only sound like those of a twist_mux
        for one in inputs:
            topic = str(one["topic"])
            full, renames = startup.renamed(topic, node) if node else (topic, [])
            names = {full} if renames else {topic, full}
            one["hive"] = one["topic"] is not None and bool(hive & {name.lstrip("/") for name in names})
        if [one["hive"] for one in inputs].count(True) > 1:
            inputs = [one | {"hive": None if one["hive"] else False} for one in inputs]
        found.append(inputs)
    return found


def _mux_of(entry: dict) -> tuple[str, str | None]:
    return entry["sources"][0]["file"], entry.get("node")


def _mux_settings(facts: dict, files: dict, node: dict) -> list[dict]:
    """What the node is given for its inputs, in its order: settings of the launch file and entries of the files it loads.

    A file of a twist_mux that nobody read may hold any input."""
    given, parameters = [], [one for one in facts["facts"] if one["kind"] == "parameter"]
    for setting in node["settings"]:
        if "name" in setting:
            given += [setting] if MUX_INPUT.fullmatch(setting["name"]) else []
            continue
        alone = node | {"settings": [setting]}
        given += [one for entries in files.values() for one in entries if startup.set_for(facts, one, alone)]
        if node.get("package") == MUX and not any(startup.set_for(facts, one, alone) for one in parameters):
            given.append({"name": "topics", "source": setting["source"]})
    return given


def _mux_inputs(guessed: list[dict], given: list[dict]) -> list[dict]:
    """The inputs that come out of `given`, in which the last one counts. `guessed` stand in a file that fits by the name of
    the node only: nobody can tell whether they count more or less than another value that is given."""
    inputs: dict[str, dict] = {}
    other = {one["name"]: one["value"] for one in guessed}
    for one in [*guessed, *given]:
        word, value = MUX_INPUT.fullmatch(one["name"]), one.get("value")
        name = word["input"] or MUX
        mine = inputs.setdefault(name, {"name": name, "topic": None, "priority": None})
        mine["file"] = (one["sources"][0] if "sources" in one else one["source"])["file"]
        known = value if other.get(one["name"], value) == value else None
        mine |= {word["word"]: known} if word["word"] else {"topic": None, "priority": None}
    return list(inputs.values())


def _mux_senders(muxes: list[list[dict]]) -> list[tuple[str, set[str]]]:
    """Each input of a twist_mux that is not Hive's: somebody else commands the robot through it."""
    found = {}
    for inputs in muxes:
        own = [one["priority"] for one in inputs if one["hive"] and _ranks(one)]
        for one in inputs:
            above = f", above Hive's {max(own)}," if own and _ranks(one) and one["priority"] > max(own) else ""
            topic = "a topic that nobody can read" if one["topic"] is None else one["topic"]
            rank = "a priority that nobody can read" if one["priority"] is None else f"priority {one['priority']}"
            if not one["hive"] and (above or (one["name"], one["topic"]) not in found):
                found[one["name"], one["topic"]] = f"{one['name']} can command the robot on {topic} with {rank}{above} in {one['file']}."
    return [(text, {name, *(() if topic is None else (str(topic), str(topic).lstrip("/")))}) for (name, topic), text in found.items()]


def _ranks(mux_input: dict) -> bool:
    return isinstance(mux_input["priority"], (int, float)) and not isinstance(mux_input["priority"], bool)


def _order(inputs: list[dict]) -> list[str] | None:
    """Who wins, highest first. Inputs of one priority stand together: nothing says which of them wins."""
    if not all(_ranks(one) and None not in (one["topic"], one["hive"]) for one in inputs):
        return None
    ranks: dict[float, list[str]] = {}
    for one in sorted(inputs, key=lambda one: -one["priority"]):
        ranks.setdefault(one["priority"], []).append(f"{'Hive' if one['hive'] else one['name']} on {one['topic']}")
    return [", ".join(sorted(same)) for same in ranks.values()]


def _named_as(facts: dict, package: str | None, sources: list[dict]) -> tuple[str, set[str]]:
    """What to call the program that stands at these sources, and every word by which a person may name it."""
    programs = sorted(startup.programs_of(facts, {"package": package, "sources": sources}))
    files = [source["file"] for source in sources if "file" in source]
    called = {*programs, *files, *(file.rpartition("/")[2] for file in files)}
    who = programs[0] if programs else files[0] if files else package or "a program of the robot"
    return who, called | ({package} if package else set())


def _entry(intake: dict, inputs: list[dict], robot_id: str, gaps: list) -> bool:
    """Whether the person named a command entry that the code shows too."""
    if "command_entry" not in intake:
        gaps.append(_unanswered("command_entry", "Nobody named the command input, so Hive only reads."))
        return False
    said = intake["command_entry"]
    shown = {one["target"] for one in inputs}
    shown |= {one.removeprefix(namespace(robot_id)) for one in shown}
    if said in shown or f"/{said.lstrip('/')}" in shown:
        return True
    text = f"The person names {said} as the command input, and the code does not show it."[:300]
    gaps.append(_unanswered("command_entry", text, "conflict"))
    return False


def _word(role: dict) -> str:
    return role["id"].partition(".")[2]


def _has(matches: dict, role: str) -> bool:
    return any(match["role"] == role and shapes.binds(match) for match in matches["matches"])


def _secured(facts: dict) -> str:
    """What a file says that secures the robot, or may secure it, or ""."""
    found = [
        _said(one)
        for one in facts["facts"]
        if one["kind"] == "security_mode" and str(one["value"]).lower() not in ("none", "false", "0")
    ]
    found += [_said(one) for one in facts["unclear"] if one.get("name", "").startswith("ROS_SECURITY_")]
    return next(iter(found), "")


def _said(entry: dict) -> str:
    """What a file sets and where. An entry without a value is one that nobody could read."""
    source = (entry.get("sources") or [entry["source"]])[0]
    line = f" line {source['lines'][0]}" if "lines" in source else ""
    value = entry.get("value", "a value that nobody can read")
    return f"{entry.get('name') or entry['kind']} is {value} in {source.get('file', source['input'])}{line}"


def _target(robot_id: str, name: str) -> str | None:
    """The name on Hive's side. A name with a brace in it holds a word that nobody could read."""
    if "{" in name or "}" in name or name.startswith("~"):
        return None
    return on_hive(robot_id, name)


def _input(robot_id: str, network: dict, match: dict, role: dict, described: dict, by_id: dict) -> dict | None:
    """One command input, or None when its name or type is not settled."""
    # The endpoint of a released controller comes first: what the code holds for it is the parameter that loads it.
    interface = match.get("endpoint") or by_id[match["interface"][0]]
    kind, message_type = interface["kind"], interface.get("message_type")
    fact = described.get(f"{match['role']}.{kind}")
    if fact is None or fact["status"] not in USABLE:
        return None
    name = fact["value"]
    if kind not in CHANNELS:
        return None
    if kind == "mavlink_message":
        target, message_type = f"udpout://{network['ip']}:{MAVLINK_PORT}", name
    else:
        target = _target(robot_id, name)
    if target is None or not message_type:
        return None
    made = {
        "id": match["role"],
        "part": f"{robot_id}/{match['part']}",
        "channel": CHANNELS[kind],
        "target": target,
        "message_type": message_type,
    }
    if match["role"] == "base.position_setpoint" and kind == "mavlink_message":
        made["rate_hz"] = SETPOINT_RATE_HZ
    timeout = described.get(f"{match['part']}.command_timeout")
    if timeout and timeout["status"] in USABLE and timeout["value"] > 0:
        made["timeout_s"] = timeout["value"]
    return made


def _drone_stop(cards: list) -> dict | None:
    """The heartbeat shows that it works. Without a card that carries it there is no stop."""
    shows = [card["id"] for card in cards if card.get("mavlink_message") == "HEARTBEAT"]
    return {"trigger": DRONE_STOP, "state_stream": shows[0]} if shows else None


def _stop(robot_id: str, matches: dict, described: dict, calls: dict, inputs: list[dict], cards: list) -> dict | None:
    """The robot's own stop: a call that stops its base, and a stream that says so. The gateway cancels the goals of an arm
    itself (the same notes, step 6), so without a stream that shows the arm there is no stop."""
    words = {key: STOP_CALLS[call["message_type"]].format(call["target"]) for key, role in STOP_ROLES.items()
             if (call := calls.get(role)) and call["message_type"] in STOP_CALLS}
    seen = described.get("base.stop_state.topic")
    if "trigger" not in words or not _has(matches, "base.stop_state") or seen is None or seen["status"] not in USABLE:
        return None
    shows = [card["id"] for card in cards if card["kind"] == "robot_state" and card.get("topic") == _target(robot_id, seen["value"])]
    others = [one for one in inputs if one["part"] != f"{robot_id}/base"]
    return words | {"state_stream": shows[0]} if shows and not _own_stop(others, cards)[1] else None


def _own_stop(inputs: list[dict], cards: list) -> tuple[dict | None, list[str]]:
    """(Hive's own stop, the parts that it does not reach). It has to reach every part that Hive can command, and a stream
    of the same part has to show that; a part that goes on is no stopped robot. What else the same part takes, for example
    a goal to dock, it does not end: the gap about this stop names that."""
    parts: dict[str, tuple[str, str] | None] = {}
    for one in inputs:
        kind = one["id"].partition(".")[0]
        if kind in NO_STOP_NEEDED:
            continue
        words, stream = STOPS.get(one["id"], ("", ""))
        shows = [card["id"] for card in cards if card["kind"] == stream and card.get("part") == one["part"]]
        found = (words.format(one["target"]), shows[0]) if shows else None
        parts[one["part"]] = parts.get(one["part"]) or found
    unstopped = sorted(part.partition("/")[2] for part, found in parts.items() if found is None)
    if unstopped or not parts:
        return None, unstopped
    done = [f"{words}, seen in {shows}" for words, shows in parts.values()]
    return {"trigger": OWN_STOP + "; ".join(done), "state_stream": next(iter(parts.values()))[1]}, []


def hives_own(stop: dict | None) -> bool:
    """Whether this stop of a join record is Hive's own, because the robot has none."""
    return stop is not None and stop["trigger"].startswith(OWN_STOP)


def _gap(ident: str, kind: str, about: str, text: str, blocks: str, closed_by: str) -> dict:
    gap = {"id": ident, "kind": kind, "about": about, "text": text, "blocks": blocks, "closed_by": closed_by}
    return pages.check(gap, "hive.gap/v1")
