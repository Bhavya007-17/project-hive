"""The join record of the made-up tiny robot: what the code settles goes in, what it does not stays out with a gap."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from hive_common import pages

from hive_composer import shapes
from hive_composer.outputs import join_record

SHAPES = Path(__file__).parent / "shapes"
NETWORK = {"host_name": "rover-07.hive.lan", "ip": "10.42.0.17", "ros_domain_id": 17}
DIRECTIONS = {"base.velocity_command": "robot_takes", "base.odometry": "robot_gives", "base.stop_state": "robot_gives",
              "base.stop_command": "robot_takes", "base.stop_reset": "robot_takes",
              "base.position_setpoint": "robot_takes", "arm.trajectory_action": "robot_takes",
              "arm.trajectory_topic": "robot_takes", "arm.joint_state": "robot_gives", "gripper.command": "robot_takes",
              "base.dock_command": "robot_takes", "sensor.lidar_motor": "robot_takes"}
LIBRARY = SimpleNamespace(roles={name: {"id": name, "part": name.partition(".")[0], "direction": way}
                                 for name, way in DIRECTIONS.items()})
ODOMETRY = {"id": "odometry", "kind": "odometry", "topic": "/rover_07/odom", "part": "rover-07/base"}
E_STOP = {"id": "e_stop", "kind": "robot_state", "topic": "/rover_07/hardware/e_stop", "part": "rover-07/base"}
TRIGGER, TRUTH = "std_srvs/srv/Trigger", "std_msgs/msg/Bool"
JOINTS = {"id": "joints", "kind": "joint_states", "topic": "/rover_07/joint_states", "part": "rover-07/arm"}


def made():
    facts = json.loads((SHAPES / "facts.json").read_text(encoding="utf-8"))
    matches = json.loads((SHAPES / "matches.json").read_text(encoding="utf-8"))
    matches["facts_hash"] = shapes.content_hash(facts)
    described = {
        "gaps": [],
        "facts": [
            {
                "id": "base.velocity_command.topic",
                "kind": "topic",
                "value": "cmd_vel",
                "status": "confirmed",
                "sources": [],
            },
            {
                "id": "base.command_timeout",
                "kind": "command_timeout",
                "value": 0.5,
                "status": "confirmed",
                "sources": [],
            },
        ],
    }
    return facts, described, matches


def intake(**changed):
    """A person who answered all three join fields; None takes one away."""
    message = {
        "schema": "hive.intake/v1",
        "robot_id": "rover-07",
        "not_provided": [],
        "by": "Tester",
        "inputs": [{"kind": "code", "path": ".", "repo": "https://example.org/x", "commit": "7" * 40}],
        "command_entry": "/cmd_vel",
        "security": "none",
        "other_command_sources": [],
    } | changed
    return {key: value for key, value in message.items() if value is not None}


def build(facts, described, matches, network=NETWORK, body="wheeled_base", message=None, cards=(E_STOP,)):
    return join_record.build(message or intake(), body, network, facts, described, matches, cards, LIBRARY)


def with_role(facts, described, matches, role, kind="topic", value="", message_type="x/y/Z"):
    """A match of this role on the name `value`, as the match step writes it."""
    part, ident = role.partition(".")[0], f"{value.strip('/').replace('/', '_')}_x.{kind}"
    if value:
        facts["facts"].append(facts["facts"][0] | {"id": ident, "kind": kind, "value": value, "message_type": message_type})
        described["facts"].append({"id": f"{role}.{kind}", "kind": kind, "value": value, "status": "confirmed", "sources": []})
    matches["matches"] = [one for one in matches["matches"] if one["role"] != role]
    matches["matches"].append(matches["matches"][0] | {"role": role, "part": part, "brick": "x.y",
                                                       "tried": [{"how": "structure", "brick": "x.y", "fits": True, "why": "It fits."}]}
                              | ({"interface": [ident]} if value else {}))
    matches["facts_hash"] = shapes.content_hash(facts)


def with_stop(facts, described, matches, kind="service", message_type=TRIGGER, reset=True):
    with_role(facts, described, matches, "base.stop_state", value="hardware/e_stop", message_type=TRUTH)
    with_role(facts, described, matches, "base.stop_command", kind, "hardware/e_stop_trigger", message_type)
    if reset:
        with_role(facts, described, matches, "base.stop_reset", kind, "hardware/e_stop_reset", message_type)


def complete(message=None, facts_change=None):
    facts, described, matches = made()
    with_stop(facts, described, matches)
    if facts_change:
        facts_change(facts)
        matches["facts_hash"] = shapes.content_hash(facts)
    return build(facts, described, matches, message=message)


def joystick(facts):
    facts["gaps"].append(
        {
            "id": "commander1",
            "kind": "command_source",
            "about": "other_command_source",
            "text": "teleop_twist_joy can command the robot beside Hive.",
            "blocks": "nothing",
            "closed_by": "person",
        }
    )


def test_with_all_three_answers_hive_may_command():
    record, gaps = complete()
    assert record["may_command"] is True and record["security_mode"] == "none"


@pytest.mark.parametrize(
    "unanswered, gap",
    [
        ("security", "join.security"),
        ("other_command_sources", "join.other_command_sources"),
        ("command_entry", "join.command_entry"),
    ],
)
def test_silence_is_no_answer(unanswered, gap):
    record, gaps = complete(intake(**{unanswered: None}))
    assert record["may_command"] is False and gap in {one["id"] for one in gaps}
    assert record["security_mode"] == ("unknown" if unanswered == "security" else "none")


def sets(name, value, kind="parameter", line=4):
    """A change of the facts: a compose file sets this variable."""
    source = {"kind": "deploy_config", "input": "code1", "file": "compose.yaml", "lines": [line, line], "quote": "x"}

    def change(facts):
        ident = f"{name.lower()}{len(facts['facts'])}.{kind}"
        facts["facts"].append(
            {"id": ident, "kind": kind, "name": name, "value": value, "status": "confirmed", "sources": [source]}
        )

    return change


def asks(name):
    """A change of the facts: a compose file sets this variable to something that nobody can read."""
    source = {"kind": "deploy_config", "input": "code1", "file": "compose.yaml", "lines": [4, 4], "quote": "x"}
    entry = {"id": "open.parameter", "package": "no_package", "type": "text", "files": ["compose.yaml"], "why": "other"}
    return lambda facts: facts["unclear"].append(entry | {"question": "What is it?", "source": source, "name": name})


@pytest.mark.parametrize(
    "change, secured",
    [
        (sets("ROS_SECURITY_ENABLE", "true", "security_mode"), True),
        (sets("ROS_SECURITY_STRATEGY", "Enforce", "security_mode"), True),
        (asks("ROS_SECURITY_ENABLE"), True),
        (sets("ROS_SECURITY_ENABLE", "false", "security_mode"), False),
        (asks("ROS_DOMAIN_ID"), False),
    ],
)
def test_a_file_that_secures_the_robot_is_never_outvoted_by_the_person(change, secured):
    record, gaps = complete(facts_change=change)
    assert (record["security_mode"], record["may_command"]) == (("unknown", False) if secured else ("none", True))
    found = [one for one in gaps if one["id"] == "join.security"]
    assert [(one["kind"], one["blocks"]) for one in found] == [("conflict", "all_motion")] * secured
    assert all("compose.yaml line 4" in one["text"] for one in found)


ONE, OTHER = (sets("RMW_IMPLEMENTATION", value, "middleware", line) for value, line in (("rmw_x", 4), ("rmw_y", 9)))


@pytest.mark.parametrize(
    "changes, network, conflict, middleware",
    [
        ([sets("ROS_DOMAIN_ID", 42)], {}, ["join.ros_domain_id"], None),
        ([sets("ROS_DOMAIN_ID", 17)], {}, [], None),
        ([sets("OTHER", 42)], {}, [], None),
        ([ONE], {"middleware": "rmw_y"}, ["join.middleware"], "rmw_y"),
        ([ONE], {}, [], "rmw_x"),
        ([ONE, OTHER], {}, ["join.middleware"], None),
    ],
)
def test_a_file_that_disagrees_with_the_network_settings_or_another_file(changes, network, conflict, middleware):
    facts, described, matches = made()
    for change in changes:
        change(facts)
    matches["facts_hash"] = shapes.content_hash(facts)
    record, gaps = build(facts, described, matches, NETWORK | network)
    found = [one for one in gaps if one["kind"] == "conflict"]
    assert [one["id"] for one in found] == conflict and all("compose.yaml line" in one["text"] for one in found)
    assert (record["ros_domain_id"], record.get("middleware")) == (17, middleware)


def test_a_command_entry_that_the_code_does_not_show_is_a_conflict():
    record, gaps = complete(intake(command_entry="/other/cmd_vel"))
    assert record["may_command"] is False
    assert ("join.command_entry", "conflict") in {(one["id"], one["kind"]) for one in gaps}


def test_what_the_person_names_is_declared_and_what_only_the_code_shows_stops_commanding():
    record, _ = complete(intake(other_command_sources=["radio of the safety pilot"]), joystick)
    assert {(one["what"].split()[0], one["declared"]) for one in record["other_command_sources"]} == {
        ("radio", True),
        ("teleop_twist_joy", False),
    }
    assert record["may_command"] is False
    record, _ = complete(intake(other_command_sources=["teleop_twist_joy on the desk"]), joystick)
    assert record["other_command_sources"] == [{"what": "teleop_twist_joy on the desk", "declared": True}]
    assert record["may_command"] is True


@pytest.mark.parametrize("named, known", [("gcs.py", True), ("ground_node", True), ("robot.launch.py", False)])
def test_a_script_that_acts_as_a_ground_station_is_named_by_its_file_or_program(named, known):
    def change(facts):
        joystick(facts)
        file = facts["packages"][0]["programs"][0]["files"][0]
        where = {"kind": "code_line", "input": "code1", "file": file, "lines": [1, 1], "quote": "x"}
        facts["packages"][0]["programs"][0]["name"] = "ground_node"
        facts["packages"][0]["programs"][0]["files"] = ["scripts/gcs.py"]
        facts["gaps"][-1] |= {"text": "gcs.py sends heartbeats.", "source": where | {"file": "scripts/gcs.py"}}

    record, _ = complete(intake(other_command_sources=[f"{named} on the desk"]), change)
    assert record["may_command"] is known


def mux(inputs, file="twist_mux.yaml", group="topics"):
    """A change of the facts: a parameter file with these inputs, {name: (topic, priority)}, of a twist_mux."""

    def change(facts):
        for name, pair in inputs.items():
            for word, value in zip(("topic", "priority"), pair, strict=False):
                source = {"kind": "param_file", "input": "code1", "file": file, "lines": [4, 4], "quote": "x"}
                facts["facts"].append(
                    {"id": f"mux{len(facts['facts'])}.parameter", "kind": "parameter", "name": f"{group}.{name}.{word}",
                     "node": "twist_mux", "value": value, "status": "confirmed", "sources": [source]}
                )  # fmt: skip

    return change


JOY, NAV = {"joystick": ("/cmd_vel_joy", 100)}, {"navigation": ("cmd_vel", 10)}


@pytest.mark.parametrize("group", ["topics", "cmd_vel_inputs"])
def test_an_input_of_a_twist_mux_beside_hives_is_a_command_source_and_its_rank_is_told(group):
    record, gaps = complete(facts_change=mux(NAV | JOY | {"marker": ("marker_vel", 5)}, group=group))
    assert record["priority"] == ["joystick on /cmd_vel_joy", "Hive on cmd_vel", "marker on marker_vel"]
    above, below = record["other_command_sources"]
    assert above["what"].startswith("joystick ") and "above Hive" in above["what"] and above["declared"] is False
    assert below["what"].startswith("marker ") and "above Hive" not in below["what"]
    told = [one["text"] for one in gaps if one["kind"] == "command_source"]
    assert len(told) == 2 and "joystick" in told[0] and "marker" in told[1] and record["may_command"] is False


def test_an_input_of_a_twist_mux_that_the_person_names_is_declared():
    for named in ("the joystick of the safety pilot", "remote on /cmd_vel_joy"):
        record, _ = complete(intake(other_command_sources=[named]), mux(NAV | JOY))
        assert record["may_command"] is True and len(record["other_command_sources"]) == 1


def test_hive_never_sends_past_a_twist_mux_that_has_no_input_for_it():
    """The person names every sender and the topic behind the mux: Hive would send there without the rank of the joystick."""
    said = intake(other_command_sources=["joystick", "remote"])
    record, gaps = complete(said, mux(JOY | {"remote": ("remote_vel", 50)}))
    told = [one for one in gaps if one["id"] == "join.no_mux_input"]
    assert record["may_command"] is False and [one["blocks"] for one in told] == ["all_motion"]
    assert "none of its inputs is Hive's" in told[0]["text"]
    record, gaps = complete(said, mux(NAV | JOY | {"remote": ("remote_vel", 50)}))
    assert record["may_command"] is True and "join.no_mux_input" not in {one["id"] for one in gaps}


def test_settings_that_are_no_inputs_of_a_twist_mux_name_no_command_source():
    for change in (mux(JOY, group="locks"), mux({"scan": ("scan_raw",)}), mux(NAV)):
        record, _ = complete(facts_change=change)
        assert record["other_command_sources"] == [] and record["may_command"] is True


@pytest.mark.parametrize(
    "changes, priority",
    [
        ([mux(NAV | JOY), mux(NAV | JOY, "other.yaml")], ["joystick on /cmd_vel_joy", "Hive on cmd_vel"]),
        ([mux(NAV | JOY), mux(NAV | {"joystick": ("/cmd_vel_joy", 1)}, "other.yaml")], None),
        ([mux(NAV | {"joystick": ("/cmd_vel_joy", "<high>")})], None),
        ([mux(NAV | JOY | {"key": ("key_vel", 100)})], ["joystick on /cmd_vel_joy, key on key_vel", "Hive on cmd_vel"]),
        ([], None),
    ],
)
def test_the_order_of_the_command_sources_is_told_only_when_the_files_settle_it(changes, priority):
    record, gaps = complete(facts_change=lambda facts: [change(facts) for change in changes])
    assert record.get("priority") == priority
    assert ("join.priority" in {one["id"] for one in gaps}) is (bool(changes) and priority is None)


def started(*settings, package="twist_mux", number=""):
    """A change of the facts: a launch file starts the twist_mux with these settings, a file or (name, value), in their order.
    A value of None is one that nobody can read."""

    def change(facts):
        source = {"kind": "code_line", "input": "code1", "file": "launch/mux.launch.py", "lines": [1, 1], "quote": "x"}
        given = [{"name": one[0], "value": one[1]} if isinstance(one, tuple) else {"file": one} for one in settings]
        given = [{key: value for key, value in one.items() if value is not None} | {"source": source} for one in given]
        facts["launch_nodes"].append(
            {"id": f"mux.twist_mux{number}", "what": "node", "package": package, "program": package, "name": package,
             "renames": [], "source": source, "settings": given}
        )  # fmt: skip

    return change


WEB = (("topics.web.topic", "web_vel"), ("topics.web.priority", 200))
FILE = "twist_mux.yaml"


@pytest.mark.parametrize(
    "changes, priority, sources",
    [
        ([mux(NAV), started(FILE, *WEB)], ["web on web_vel", "Hive on cmd_vel"], ["web_vel"]),
        ([started(*WEB, ("topics.nav.topic", "cmd_vel"), ("topics.nav.priority", 10))],
         ["web on web_vel", "Hive on cmd_vel"], ["web_vel"]),
        ([mux(NAV | JOY), started(FILE, ("topics.navigation.priority", 255))],
         ["Hive on cmd_vel", "joystick on /cmd_vel_joy"], ["/cmd_vel_joy"]),
        ([mux(NAV | JOY), started(("topics.navigation.priority", 255), FILE)],
         ["joystick on /cmd_vel_joy", "Hive on cmd_vel"], ["/cmd_vel_joy"]),
        ([mux(NAV | JOY), started(FILE, ("topics.joystick.topic", "pad_vel"))],
         ["joystick on pad_vel", "Hive on cmd_vel"], ["pad_vel"]),
        ([mux(NAV | JOY), started(FILE)], ["joystick on /cmd_vel_joy", "Hive on cmd_vel"], ["/cmd_vel_joy"]),
    ],
)  # fmt: skip
def test_the_inputs_that_a_launch_file_gives_a_twist_mux_lie_over_those_of_its_file(changes, priority, sources):
    record, gaps = complete(facts_change=lambda facts: [change(facts) for change in changes])
    assert record["priority"] == priority and record["may_command"] is False
    assert [one["what"].split(" on ")[1].split()[0] for one in record["other_command_sources"]] == sources


@pytest.mark.parametrize(
    "changes, source",
    [
        ([mux(NAV), started(FILE, ("topics.web.topic", None), ("topics.web.priority", 200))], "web "),
        ([mux(NAV), started(FILE, ("topics.web.topic", "web_vel"), ("topics.web.priority", None))], "web "),
        ([mux(NAV), started(FILE, ("topics.web.topic", "web_vel"))], "web "),
        ([mux(NAV | JOY), started(FILE, ("topics.navigation.priority", None))], "joystick "),
        ([mux(NAV | {"joystick": ("/cmd_vel_joy",)})], "joystick "),
        ([mux(NAV), started(FILE, ("topics", None))], "twist_mux "),
        ([mux(NAV), started(FILE, ("topics.web", None))], "web "),
        ([started(None)], "twist_mux "),
        ([mux(NAV), started(FILE, "extra.yaml")], "twist_mux "),
        ([mux(NAV), started("extra.yaml", FILE)], "twist_mux "),
    ],
)
def test_an_input_of_a_twist_mux_that_nobody_can_read_is_a_source_without_an_order(changes, source):
    record, gaps = complete(facts_change=lambda facts: [change(facts) for change in changes])
    (told,) = record["other_command_sources"]
    assert told["what"].startswith(source) and record["may_command"] is False and "None" not in told["what"]
    assert "priority" not in record and "join.priority" in {one["id"] for one in gaps}


def test_a_file_that_only_fits_by_its_name_settles_no_order():
    changes = [mux(NAV | JOY), started(None, ("topics.navigation.priority", 255))]
    record, gaps = complete(facts_change=lambda facts: [change(facts) for change in changes])
    assert [one["what"].split()[0] for one in record["other_command_sources"]] == ["joystick", "twist_mux"]
    assert "priority" not in record and "join.priority" in {one["id"] for one in gaps}


def test_a_second_input_on_the_topic_of_hive_leaves_open_who_sends_there():
    changes = [mux(NAV | JOY), started(FILE, ("topics.joystick.topic", "cmd_vel"))]
    record, gaps = complete(facts_change=lambda facts: [change(facts) for change in changes])
    assert [one["what"].split()[0] for one in record["other_command_sources"]] == ["navigation", "joystick"]
    assert record["may_command"] is False and "priority" not in record
    assert "join.priority" in {one["id"] for one in gaps}


def test_an_input_that_the_launch_file_renames_is_no_longer_the_one_of_hive():
    def change(facts):
        mux(NAV)(facts)
        started(FILE)(facts)
        node = facts["launch_nodes"][-1]
        node["renames"] = [{"from": "cmd_vel", "to": "/nav_vel", "source": node["source"]}]

    record, _ = complete(facts_change=change)
    assert record["priority"] == ["navigation on cmd_vel"] and record["may_command"] is False


def test_a_file_of_locks_beside_that_of_the_inputs_leaves_the_order_clear():
    changes = [mux(NAV | JOY), mux({"pause": ("pause_navigation", 50)}, "locks.yaml", "locks"), started("locks.yaml", FILE)]
    record, _ = complete(facts_change=lambda facts: [change(facts) for change in changes])
    assert record["priority"] == ["joystick on /cmd_vel_joy", "Hive on cmd_vel"]


def test_two_ways_to_start_the_twist_mux_with_another_order_settle_none():
    changes = [mux(NAV | JOY), started(FILE), started(FILE, ("topics.navigation.priority", 255), number=2)]
    record, gaps = complete(facts_change=lambda facts: [change(facts) for change in changes])
    assert "priority" not in record and "join.priority" in {one["id"] for one in gaps}


def test_a_setting_of_another_program_that_sounds_like_an_input_of_a_twist_mux_is_none():
    changes = [mux(NAV), started(("topics.web.topic", "web_vel"), ("topics", None), package="web_bridge")]
    record, _ = complete(facts_change=lambda facts: [change(facts) for change in changes])
    assert record["other_command_sources"] == [] and record["may_command"] is True


def test_two_parts_with_one_role_get_no_command_input():
    facts, described, matches = made()
    with_stop(facts, described, matches)
    matches["matches"].append(matches["matches"][0] | {"part": "base2"})
    record, gaps = build(facts, described, matches)
    assert record["command_inputs"] == [] and record["may_command"] is False
    assert "join.two_parts.base.velocity_command" in {one["id"] for one in gaps}


def test_the_command_goes_under_the_robots_namespace_with_the_codes_timeout():
    record, gaps = build(*made())
    pages.check(record)
    [wheels] = record["command_inputs"]
    assert (wheels["target"], wheels["channel"], wheels["timeout_s"]) == ("/rover_07/cmd_vel", "ros_topic", 0.5)
    assert wheels["message_type"] == "geometry_msgs/msg/Twist" and wheels["part"] == "rover-07/base"
    assert record["ip"] == "10.42.0.17" and record["namespace"] == "/rover_07"


def test_a_command_that_already_stands_in_the_robots_namespace_gets_no_second_one():
    facts, described, matches = made()
    with_stop(facts, described, matches)
    for row in (*facts["facts"], described["facts"][0]):
        if row["value"] in ("cmd_vel", "/cmd_vel"):
            row["value"] = "/rover_07/cmd_vel"
    matches["facts_hash"] = shapes.content_hash(facts)
    record, _ = build(facts, described, matches, message=intake(command_entry="/rover_07/cmd_vel"))
    assert [one["target"] for one in record["command_inputs"] if one["id"] == "base.velocity_command"] == ["/rover_07/cmd_vel"]
    assert record["may_command"] is True


def test_without_a_stop_hive_only_reads():
    record, gaps = build(*made())
    assert record["may_command"] is False and "stop" not in record
    assert "join.no_stop" in {gap["id"] for gap in gaps}


def test_hives_own_stop_counts_where_a_base_has_none_and_shows_its_speed():
    facts, described, matches = made()
    with_role(facts, described, matches, "base.odometry")
    record, gaps = build(facts, described, matches, cards=[JOINTS, ODOMETRY])
    assert record["stop"]["state_stream"] == "odometry" and record["may_command"] is True
    assert join_record.hives_own(record["stop"]) and "zero speed on /rover_07/cmd_vel" in record["stop"]["trigger"]
    assert "join.no_stop" not in {gap["id"] for gap in gaps}
    (told,) = [gap for gap in gaps if gap["id"] == "join.hives_own_stop"]
    assert (told["about"], told["blocks"], told["closed_by"]) == ("stop", "nothing", "live_test")


@pytest.mark.parametrize("cards", [[], [JOINTS], [{key: ODOMETRY[key] for key in ("id", "kind", "topic")}],
                                   [ODOMETRY | {"part": "rover-07/arm"}]])  # fmt: skip
def test_hives_own_stop_needs_the_state_of_the_part_that_it_stops(cards):
    """A card names its part only when a brick knows its sender."""
    facts, described, matches = made()
    with_role(facts, described, matches, "base.odometry")
    record, gaps = build(facts, described, matches, cards=cards)
    assert "stop" not in record and record["may_command"] is False
    (told,) = [gap for gap in gaps if gap["id"] == "join.no_stop"]
    assert "base" in told["text"]


@pytest.mark.parametrize("kind, message_type, words", [("service", TRIGGER, "{}"), ("topic", TRUTH, "true on {}")])
def test_the_stop_of_the_robot_comes_before_that_of_hive(kind, message_type, words):
    facts, described, matches = made()
    with_stop(facts, described, matches, kind, message_type)
    with_role(facts, described, matches, "base.odometry")
    record, gaps = build(facts, described, matches, cards=[ODOMETRY, E_STOP])
    assert record["stop"] == {"trigger": words.format("/rover_07/hardware/e_stop_trigger"),
                              "reset": words.format("/rover_07/hardware/e_stop_reset"), "state_stream": "e_stop"}
    assert not join_record.hives_own(record["stop"]) and "join.hives_own_stop" not in {gap["id"] for gap in gaps}
    assert [one["id"] for one in record["command_inputs"]] == ["base.velocity_command"]  # a stop is no command that moves
    assert record["may_command"] is True


def test_a_stop_without_a_reset_is_one():
    facts, described, matches = made()
    with_stop(facts, described, matches, reset=False)
    record, _ = build(facts, described, matches)
    assert record["stop"] == {"trigger": "/rover_07/hardware/e_stop_trigger", "state_stream": "e_stop"}


@pytest.mark.parametrize("cards, message_type", [([ODOMETRY], TRIGGER), ([ODOMETRY, E_STOP], "std_msgs/msg/Empty")])
def test_a_stop_that_nobody_can_see_or_call_leaves_it_to_hives_own(cards, message_type):
    facts, described, matches = made()
    with_stop(facts, described, matches, message_type=message_type)
    with_role(facts, described, matches, "base.odometry")
    record, gaps = build(facts, described, matches, cards=cards)
    assert join_record.hives_own(record["stop"]) and record["stop"]["state_stream"] == "odometry"
    (told,) = [gap for gap in gaps if gap["id"] == "join.hives_own_stop"]
    assert "no stop of the robot's own that Hive can surely use" in told["text"], "the robot shows one, and it is not said that it has none"


@pytest.mark.parametrize("cards, stops", [([E_STOP, JOINTS], True), ([E_STOP], False)])
def test_the_stop_of_the_base_counts_only_if_hive_can_end_what_the_arm_does(cards, stops):
    """The gateway calls the stop of the base and cancels the goals of the arm (site/notes/software/safety.md)."""
    facts, described, matches = made()
    with_stop(facts, described, matches)
    with_role(facts, described, matches, "arm.trajectory_action", "action", "/arm/follow")
    with_role(facts, described, matches, "arm.joint_state")
    record, gaps = build(facts, described, matches, cards=cards)
    assert record["may_command"] is stops and ("stop" in record) is stops
    assert stops or "arm" in next(gap["text"] for gap in gaps if gap["id"] == "join.no_stop")


@pytest.mark.parametrize(("arm", "cards", "stops"), [
    ("arm.trajectory_action", [ODOMETRY, JOINTS], True), ("arm.trajectory_action", [ODOMETRY], False),
    ("arm.trajectory_topic", [ODOMETRY, JOINTS], False)])  # fmt: skip
def test_hives_own_stop_has_to_reach_every_part_that_hive_can_move(arm, cards, stops):
    """A base that stops is not enough when the arm goes on."""
    facts, described, matches = made()
    with_role(facts, described, matches, "base.odometry")
    with_role(facts, described, matches, arm, "action" if arm.endswith("action") else "topic", "/arm/follow")
    with_role(facts, described, matches, "arm.joint_state")
    record, _ = build(facts, described, matches, cards=cards)
    assert record["may_command"] is stops and ("stop" in record) is stops
    if stops:
        assert "zero speed on /rover_07/cmd_vel" in record["stop"]["trigger"]
        assert "cancel the goal of /rover_07/arm/follow" in record["stop"]["trigger"] and "joints" in record["stop"]["trigger"]


def test_a_gripper_needs_no_stop_of_its_own_because_it_keeps_its_grip():
    facts, described, matches = made()
    with_role(facts, described, matches, "base.odometry")
    with_role(facts, described, matches, "gripper.command", "action", "/gripper/command")
    record, _ = build(facts, described, matches, cards=[ODOMETRY])
    assert record["may_command"] is True


def test_the_motor_of_a_lidar_needs_no_stop_because_it_moves_nothing_of_the_robot():
    facts, described, matches = made()
    with_role(facts, described, matches, "base.odometry")
    with_role(facts, described, matches, "sensor.lidar_motor", "service", "/start_motor")
    record, _ = build(facts, described, matches, cards=[ODOMETRY])
    assert record["may_command"] is True and "start_motor" not in record["stop"]["trigger"]


def test_what_hives_own_stop_does_not_end_is_named():
    """A base can take goals beside its speed, for example to drive into its dock. Zero speed ends none of them."""
    facts, described, matches = made()
    with_role(facts, described, matches, "base.odometry")
    with_role(facts, described, matches, "base.dock_command", "action", "/dock")
    _, gaps = build(facts, described, matches, cards=[ODOMETRY])
    (told,) = [gap for gap in gaps if gap["id"] == "join.hives_own_stop"]
    assert "/rover_07/dock" in told["text"]


@pytest.mark.parametrize("arm", [False, True])
def test_the_robots_own_stop_is_a_gap_until_it_has_ended_a_motion(arm):
    """Its topic says that it holds the base. Nothing in the files shows that it reaches the wheels."""
    facts, described, matches = made()
    with_stop(facts, described, matches)
    if arm:
        with_role(facts, described, matches, "arm.trajectory_action", "action", "/arm/follow")
        with_role(facts, described, matches, "arm.joint_state")
    record, gaps = build(facts, described, matches, cards=[E_STOP, JOINTS])
    (told,) = [gap for gap in gaps if gap["id"] == "join.robots_stop"]
    assert (told["about"], told["blocks"], told["closed_by"]) == ("stop", "nothing", "live_test") and "wheels" in told["text"]
    assert ("cancel the goal of /rover_07/arm/follow" in told["text"]) is arm and record["may_command"] is True


@pytest.mark.parametrize("name", ["{ns}/cmd_vel", "~/cmd_vel"])
def test_a_name_that_nobody_could_read_is_no_command_input(name):
    facts, described, matches = made()
    described["facts"][0]["value"] = name
    record, gaps = build(facts, described, matches)
    assert record["command_inputs"] == [] and record["may_command"] is False
    assert {"join.input.base.velocity_command", "join.no_command_input"} <= {gap["id"] for gap in gaps}


def test_an_unsettled_name_and_a_missing_timeout_are_gaps():
    facts, described, matches = made()
    described["facts"][0]["status"] = "conflict"
    record, gaps = build(facts, described, matches)
    assert record["command_inputs"] == []
    facts, described, matches = made()
    del described["facts"][1]
    record, gaps = build(facts, described, matches)
    assert "timeout_s" not in record["command_inputs"][0]
    assert any(gap["id"].startswith("join.timeout") for gap in gaps)


def test_no_address_is_ever_made_up():
    with pytest.raises(join_record.NoRecord, match="ip"):
        build(*made(), network={"host_name": "x", "ros_domain_id": 1})


def test_a_sender_of_the_robots_own_counts_as_declared_by_its_package():
    def second(facts):
        command = next(one for one in facts["facts"] if one["kind"] == "topic" and one["direction"] == "subscribes")
        facts["facts"].append(command | {"id": "teleop.topic", "direction": "publishes", "package": "tiny_teleop"})

    record, _ = complete(intake(other_command_sources=["tiny_teleop on the desk"]), second)
    assert record["may_command"] is True
    assert record["other_command_sources"] == [{"what": "tiny_teleop on the desk", "declared": True}]


def test_a_time_out_that_the_description_calls_unsafe_is_to_be_changed():
    facts, described, matches = made()
    described["gaps"].append(
        {"id": "base.command_timeout", "kind": "unsafe_setting", "about": "base", "text": "The base has no time-out.",
         "blocks": "all_motion", "closed_by": "robot_owner"}
    )  # fmt: skip
    record, _ = build(facts, described, matches)
    assert "The base has no time-out." in record["settings_to_change"]


def test_the_action_of_a_released_arm_controller_is_a_command_input():
    """Its match holds the parameter that loads the controller, and the action stands only in the released package."""
    facts, described, matches = made()
    loaded = facts["facts"][0] | {"id": "arm_controller.type", "kind": "parameter", "value": "arm_controller/type"}
    facts["facts"].append(loaded)
    matches["facts_hash"] = shapes.content_hash(facts)
    action = {
        "kind": "action",
        "name": "/arm_controller/follow_joint_trajectory",
        "direction": "serves",
        "message_type": "control_msgs/action/FollowJointTrajectory",
    }
    matches["matches"] = [
        matches["matches"][0]
        | {"role": "arm.trajectory_action", "part": "arm", "interface": ["arm_controller.type"], "endpoint": action}
    ]
    described["facts"] = [
        {
            "id": "arm.trajectory_action.action",
            "kind": "action",
            "value": action["name"],
            "status": "set_by_rule",
            "sources": [],
        }
    ]
    library = SimpleNamespace(
        roles={"arm.trajectory_action": {"id": "arm.trajectory_action", "direction": "robot_takes"}}
    )
    record, _ = join_record.build(intake(), "fixed_arm", NETWORK, facts, described, matches, [], library)
    [arm] = record["command_inputs"]
    assert (arm["channel"], arm["target"]) == ("ros_action", "/rover_07/arm_controller/follow_joint_trajectory")
    assert arm["message_type"] == action["message_type"]


PARAMS = Path(__file__).parent / "drone/made_up_px4_1.18.0.params"
RIGHT = {
    line.split("\t")[2]: float(line.split("\t")[3])
    for line in PARAMS.read_text(encoding="utf-8").splitlines()
    if not line.startswith("#")
}
# The value of each setting that makes PX4 1.18.0 return, from the parameter definitions of that release.
RETURNS = {"NAV_RCL_ACT": 2, "NAV_DLL_ACT": 2, "COM_OBL_RC_ACT": 3, "GF_ACTION": 3, "COM_GNSSLOSS_ACT": 1,
           "COM_ACT_FAIL_ACT": 3, "COM_PARACHUTE": 3, "COM_ARM_ODID": 3, "COM_FLT_TIME_MAX": 600,
           "COM_WIND_MAX_ACT": 3, "COM_POS_LOW_ACT": 3, "NAV_TRAFF_AVOID": 2}  # fmt: skip


def drone(settings):
    """The join record of a drone whose parameter file holds these settings, and its gaps about them."""
    facts, described, matches = made()
    for number, (name, value) in enumerate(settings.items(), 5):
        facts["facts"].append(
            {
                "id": f"{name.lower()}.parameter",
                "kind": "parameter",
                "status": "confirmed",
                "name": name,
                "value": value,
                "sources": [{"input": "param_file1", "file": "drone.params", "lines": [number, number]}],
            }
        )
    export = {"id": "param_file1", "kind": "param_file", "path": "drone.params", "content_hash": "sha256:" + "0" * 64}
    facts["inputs"].append(export)
    matches["facts_hash"] = shapes.content_hash(facts)
    record, gaps = build(facts, described, matches, body="multirotor")
    return record, {gap["about"]: gap for gap in gaps if gap["id"].startswith("unsafe.px4.")}


def test_a_parameter_file_that_is_right_has_no_gap_about_its_failsafes():
    record, gaps = drone(RIGHT)
    assert gaps == {} and record["settings_to_change"] == []
    assert {one["name"] for one in record["mavlink"]["required_settings"]} <= set(RIGHT)


@pytest.mark.parametrize("name", RETURNS)
def test_a_failsafe_that_can_return_stops_all_motion_and_names_setting_file_and_line(name):
    record, gaps = drone(RIGHT | {name: RETURNS[name]})
    (gap,) = gaps.values()
    line = list(RIGHT).index(name) + 5
    assert (gap["about"], gap["kind"], gap["blocks"], gap["closed_by"]) == (
        name,
        "unsafe_setting",
        "all_motion",
        "robot_owner",
    )
    assert all(word in gap["text"] for word in (name, "drone.params", f"line {line}", "return"))
    assert gap["source"]["lines"] == [line, line] and gap["text"] in record["settings_to_change"]


@pytest.mark.parametrize("name", sorted(set(RETURNS) | {name for name, _ in join_record.FAILSAFES}))
def test_a_setting_that_the_file_does_not_name_is_unknown_and_never_the_default_of_px4(name):
    _, gaps = drone({key: value for key, value in RIGHT.items() if key != name})
    assert list(gaps) == [name] and gaps[name]["blocks"] == "all_motion" and name in gaps[name]["text"]


@pytest.mark.parametrize("given", [True, False])
def test_a_drone_without_any_value_of_an_export_has_one_gap_and_still_every_setting_to_change(given):
    facts, described, matches = made()
    if given:
        facts["inputs"].append({"id": "param_file1", "kind": "param_file", "path": "d.params", "content_hash": "sha256:" + "0" * 64})
        matches["facts_hash"] = shapes.content_hash(facts)
    record, gaps = build(facts, described, matches, body="multirotor")
    (gap,) = [gap for gap in gaps if gap["id"].startswith("unsafe.px4.")]
    names = set(RETURNS) | {name for name, _ in join_record.FAILSAFES}
    assert (gap["kind"], gap["blocks"], gap["closed_by"]) == ("unsafe_setting", "all_motion", "robot_owner")
    assert str(len(names)) in gap["text"] and ("no value in the parameter file" in gap["text"]) == given
    assert len(record["settings_to_change"]) == len(names) and gap["text"] not in record["settings_to_change"]
    assert all(any(name in text for text in record["settings_to_change"]) for name in names)


def test_an_export_that_holds_none_of_these_settings_keeps_one_gap_for_each():
    _, gaps = drone({"SYS_AUTOSTART": 4001})
    assert set(gaps) == set(RETURNS) | {name for name, _ in join_record.FAILSAFES}


@pytest.mark.parametrize(("name", "value", "fits"), [
    ("COM_OF_LOSS_T", 0.5, True), ("COM_OF_LOSS_T", 1.5, False), ("COM_OBL_RC_ACT", 0, True),
    ("COM_OBL_RC_ACT", 5, False), ("NAV_RCL_ACT", 1, False), ("COM_RC_IN_MODE", 1, False),
])  # fmt: skip
def test_the_file_is_compared_with_the_required_settings(name, value, fits):
    _, gaps = drone(RIGHT | {name: value})
    assert list(gaps) == ([] if fits else [name])


@pytest.mark.parametrize("ports", [(0, 0, 0), (0, 0, 102), (0, 0), ()])
def test_a_drone_that_switches_off_every_mavlink_link_has_to_say_how_it_hears_hive(ports):
    """Only an export that names all three and has 0 in each says it. A setting that is not there is unknown."""
    facts, described, matches = made()
    facts["inputs"].append({"id": "param_file1", "kind": "param_file", "path": "drone.params", "content_hash": "sha256:" + "0" * 64})
    for number, value in enumerate(ports):
        source = {"input": "param_file1", "file": "drone.params", "lines": [number + 7, number + 7]}
        facts["facts"].append({"id": f"mav_{number}_config.parameter", "kind": "parameter", "status": "confirmed",
                               "name": f"MAV_{number}_CONFIG", "value": value, "sources": [source]})
    matches["facts_hash"] = shapes.content_hash(facts)
    gaps = [gap for gap in build(facts, described, matches, body="multirotor")[1] if gap["id"] == "join.mavlink_off"]
    assert len(gaps) == (ports == (0, 0, 0))
    for gap in gaps:
        assert (gap["blocks"], gap["closed_by"], gap["source"]["lines"]) == ("all_motion", "robot_owner", [7, 7])
        assert "drone.params" in gap["text"] and "USB" in gap["text"]


@pytest.mark.parametrize(("cards", "shows"), [
    ([{"id": "heartbeat", "topic": "/rover_07/heartbeat"}, {"id": "heartbeat_2", "mavlink_message": "HEARTBEAT"}], "heartbeat_2"),
    ([{"id": "heartbeat", "topic": "/rover_07/heartbeat"}], None), ([], None)])  # fmt: skip
def test_the_stop_of_a_drone_names_the_stream_that_carries_the_heartbeat(cards, shows):
    """A ROS topic can be called heartbeat too, and then the card of the MAVLink message has another name."""
    facts, described, matches = made()
    matches["matches"].append(matches["matches"][0] | {"role": "base.position_setpoint"})
    record, gaps = build(facts, described, matches, body="multirotor", cards=cards)
    assert record.get("stop", {}).get("state_stream") == shows
    assert ("join.no_stop" in {gap["id"] for gap in gaps}) == (shows is None)


def test_a_ground_robot_has_no_px4_settings():
    facts, described, matches = made()
    assert not [gap for gap in build(facts, described, matches)[1] if gap["id"].startswith("unsafe.px4.")]
