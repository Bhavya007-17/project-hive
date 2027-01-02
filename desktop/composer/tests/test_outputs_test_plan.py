"""The plan and the graph of the example robots of contracts/."""

import json
import math
from pathlib import Path

import pytest
from hive_common import pages
from hive_composer import shapes
from hive_composer.outputs import test_plan
from hive_composer.outputs.join_record import OWN_STOP

EXAMPLES = Path(__file__).parents[3] / "contracts/package/examples"
ROBOTS = ("rover-01", "mule-01", "drone-01")
NOTHING = {"facts": [], "packages": [], "launch_nodes": [], "inputs": []}


ELBOW = {
    "id": "arm.elbow.velocity_limit",
    "kind": "velocity_limit",
    "value": 2.0,
    "unit": "rad/s",
    "status": "confirmed",
    "sources": [
        {
            "kind": "urdf_element",
            "input": "code1",
            "file": "arm.urdf",
            "lines": [3, 3],
            "ref": "//joint[@name='elbow']",
            "quote": '<limit velocity="2.0"/>',
        }
    ],
}


def package(robot):
    return json.loads((EXAMPLES / f"package--{robot}.json").read_text("utf-8"))


def moves(plan, test_id=None):
    return [step for test in plan["tests"] if test_id in (None, test["test_id"]) for step in test["steps"] if step["kind"] == "move"]


def drone():
    """The example drone has no height limit, so it may not take off. This one may."""
    given = package("drone-01")
    next(card for card in given["skills"] if card["skill"] == "take_off")["state"] = "granted_pending_test"
    return given


@pytest.mark.parametrize("robot", ROBOTS)
def test_every_pending_skill_and_every_unconfirmed_fact_has_a_test(robot):
    given = drone() if robot == "drone-01" else package(robot)
    plan, graph, _ = test_plan.build("c1", given, NOTHING, skill_cap_s=120)
    tested = {test["test_id"] for test in plan["tests"] if test["kind"] == "skill"}
    assert tested == {card["skill"] for card in given["skills"] if card["state"] == "granted_pending_test"}
    about = {ident for test in plan["tests"] for ident in test["about"]}
    assert {fact["id"] for fact in given["facts"] if fact["status"] != "confirmed"} <= about
    assert pages.errors(plan, "hive.test_plan/v1") == [] == pages.errors(graph, "hive.expected_graph/v1")
    assert plan["plan_hash"] == shapes.content_hash({k: v for k, v in plan.items() if k != "plan_hash"})
    ids = [test["test_id"] for test in plan["tests"]]
    assert all(ids.index(need) < number for number, test in enumerate(plan["tests"]) for need in test["needs"])


def test_the_numbers_of_a_motion_come_from_the_limits_and_the_notes():
    plan, _, _ = test_plan.build("c1", package("rover-01"), NOTHING, skill_cap_s=120)
    (drive,) = [step for step in moves(plan, "base_motion") if step["motion"] == "drive"]
    assert (drive["distance_m"], drive["speed_mps"], drive["max_distance_m"], drive["max_time_s"]) == (0.2, 0.1, 0.3, 2)
    assert all(step.get("angle_rad", 0) <= math.radians(5) + 1e-4 for step in moves(plan))


def test_no_limit_means_no_motion_and_no_time_limit_means_no_skill_test():
    given = package("rover-01")
    given["limits"] = [one for one in given["limits"] if not (one["quantity"] == "speed" and "skills" in one)]
    plan, _, missing = test_plan.build("c1", given, NOTHING)
    assert not moves(plan) and any("speed margin" in one for one, _ in missing)
    assert not [test for test in plan["tests"] if test["kind"] == "skill"]  # no skill is tried before a small motion
    assert any("the small first motion" in one for one, _ in missing)


def test_the_outline_is_taken_before_every_test_that_moves_the_base():
    for robot in ("rover-01", "mule-01"):
        given = package(robot)
        given["facts"] = [one for one in given["facts"] if one["kind"] != "footprint"]
        plan, _, _ = test_plan.build("c1", given, NOTHING, skill_cap_s=120)
        ids = [test["test_id"] for test in plan["tests"]]
        base = {
            card["skill"] for card in given["skills"] if card["motion_class"] == "base" and card["needs_motion_grant"]
        }
        needs = {test["test_id"]: set(test["needs"]) for test in plan["tests"]}
        for test in plan["tests"]:
            if test["kind"] == "ground_motion":
                assert "footprint" in needs[test["test_id"]] and ids.index("footprint") < ids.index(test["test_id"])
            if test["test_id"] in base:
                assert "base_motion" in needs[test["test_id"]]


def test_the_first_hover_is_short_and_low_though_later_ones_may_last_longer():
    plan, _, _ = test_plan.build("c1", drone(), NOTHING, skill_cap_s=120)
    climb, hover, land = moves(plan)
    assert (climb["motion"], climb["height_m"], climb["speed_mps"]) == ("take_off", 0.5, 0.2)
    assert (hover["motion"], hover["hold_s"]) == ("hover", 10) and land["motion"] == "land"
    assert all(step["max_time_s"] == 10 for step in (climb, hover, land))


def test_a_hover_limit_below_the_first_hover_counts():
    given = drone()
    next(one for one in given["limits"] if one["quantity"] == "hover_time")["max"] = 6
    plan, _, _ = test_plan.build("c1", given, NOTHING, skill_cap_s=120)
    assert {step["max_time_s"] for step in moves(plan)} == {6} == {step["hold_s"] for step in moves(plan) if "hold_s" in step}


@pytest.mark.parametrize("quantity", ["hover_time", "vertical_speed"])
def test_no_flight_is_written_without_a_limit_of_the_hover_and_of_the_climb(quantity):
    given = drone()
    given["limits"] = [one for one in given["limits"] if one["quantity"] != quantity]
    plan, _, missing = test_plan.build("c1", given, NOTHING, skill_cap_s=120)
    assert not moves(plan) and any(quantity.replace("_", " ") in said for said, _ in missing)


@pytest.mark.parametrize("robot", ROBOTS)
def test_the_gateway_can_run_every_move_of_a_plan(robot):
    """The onboarding copies the numbers of a move into hive.calibration_step/v1."""
    words = {"motion": "kind", "part": "joint", "speed_radps": "turn_radps"}
    given = without_a_stop(robot) if robot != "drone-01" else drone()
    plan, _, _ = test_plan.build("c1", given, NOTHING, skill_cap_s=120)
    assert moves(plan)
    for step in moves(plan):
        sent = {words.get(key, key): value for key, value in step.items() if key not in ("kind", "says")}
        sent |= {"schema": "hive.calibration_step/v1", "action_id": "a1", "run_id": "c1", "grant_id": "motion-1",
                 "hold_button": True, "watcher": "Tester"}
        assert pages.errors(sent, "hive.calibration_step/v1") == [], step


def test_every_flying_test_has_a_safety_pilot():
    plan, _, _ = test_plan.build("c1", drone(), NOTHING, skill_cap_s=120)
    assert all(test.get("pilot") for test in plan["tests"] if test["tier"] > 1)


def test_the_graph_takes_only_what_the_code_gives():
    given = package("rover-01")
    node = {"what": "node", "package": "unilidar", "source": {"input": "code1", "file": "robot.launch.py"}}
    facts = {
        "facts": [
            {"id": "scan.topic", "kind": "topic", "value": "unilidar/cloud", "sources": []},
            {"id": "scan_qos.qos", "kind": "qos", "value": "best_effort", "of": "scan.topic"},
        ],
        "launch_nodes": [
            node | {"name": "lidar", "namespace": ""},
            node | {"name": "{n}"},
            node | {"name": "odom", "hangs_on": ["x.parameter"]},
        ],
        "packages": [],
        "inputs": [],
    }
    _, graph, missing = test_plan.build("c1", given, facts, skill_cap_s=120)
    assert [(one["name"], one["reliability"]) for one in graph["topics"]] == [("/unilidar/cloud", "best_effort")]
    assert graph["nodes"] == [{"name": "/lidar", "required": True}, {"name": "/odom", "required": False}]
    assert any("delivery setting" in one for one, _ in missing)


def test_the_graph_has_the_names_that_the_robot_itself_shows():
    given = package("rover-01")
    lidar = next(one for one in given["streams"] if one["topic"].endswith("unilidar/cloud"))
    source = {"kind": "code_line", "input": "code1", "file": "src/lidar.py", "lines": [1, 1], "quote": "x"}
    node = {"what": "node", "package": "lidar", "program": "lidar.py", "name": "lidar", "namespace": "rover_01",
            "arguments": [], "renames": [], "settings": [], "source": source}
    facts = {
        "facts": [
            {"id": "scan.topic", "kind": "topic", "value": "unilidar/cloud", "package": "lidar", "sources": [source]},
            {"id": "scan_qos.qos", "kind": "qos", "value": "best_effort", "of": "scan.topic"},
        ],
        "launch_nodes": [node],
        "packages": [{"name": "lidar", "programs": [{"name": "lidar.py", "files": ["src/lidar.py"]}]}],
    }
    _, graph, _ = test_plan.build("c1", given, facts, skill_cap_s=120)
    assert lidar["topic"] == "/rover_01/unilidar/cloud"
    assert [one["name"] for one in graph["topics"]] == ["/rover_01/unilidar/cloud"]
    assert [one["name"] for one in graph["nodes"]] == ["/rover_01/lidar"]


SCAN = {"kind": "code_line", "input": "code1", "file": "src/lidar.py", "lines": [1, 1], "quote": "x"}
LAUNCH = {"kind": "code_line", "input": "code1", "file": "launch/robot.launch.py", "lines": [1, 1], "quote": "x"}
LIDAR = {"id": "launch.1", "what": "node", "package": "lidar", "program": "lidar.py", "name": "lidar",
         "namespace": "rover_01", "arguments": [], "renames": [], "settings": [], "source": LAUNCH}
SENT = {"id": "scan.topic", "kind": "topic", "value": "unilidar/cloud", "package": "lidar", "direction": "publishes",
        "message_type": "sensor_msgs/msg/PointCloud2", "sources": [SCAN]}


def shown(nodes, topics=(SENT,), robot=None):
    """The graph, and what is said about it, for a robot with these launch nodes and these topics in its code."""
    given = robot or package("rover-01")
    given["join"]["command_inputs"][0]["id"] = "base.command_input"
    settings = [{"id": "x.qos", "kind": "qos", "value": "best_effort", "of": one["id"], "sources": []} for one in topics]
    facts = {
        "facts": [*topics, *settings],
        "launch_nodes": nodes,
        "packages": [{"name": "lidar", "programs": [{"name": "lidar.py", "files": ["src/lidar.py"]}],
                      "source": {"input": "code1", "file": "package.xml"}}],
        "inputs": [],
        "unclear": [],
    }
    _, graph, missing = test_plan.build("c1", given, facts, skill_cap_s=120)
    return graph, [one for one, _ in missing if "sends" in one]


def without(node, *names):
    return {key: value for key, value in node.items() if key not in names}


def test_the_graph_names_the_node_that_sends_a_topic_as_the_robot_shows_it():
    graph, said = shown([LIDAR])
    assert [(one["name"], one["senders"]) for one in graph["topics"]] == [("/rover_01/unilidar/cloud", ["/rover_01/lidar"])]
    assert said == []


def test_a_renamed_topic_has_the_sender_that_sends_it_under_the_new_name():
    rename = {"from": "cloud", "to": "unilidar/cloud", "source": LAUNCH}
    graph, said = shown([LIDAR | {"renames": [rename]}], [SENT | {"value": "cloud"}])
    assert [(one["name"], one["senders"]) for one in graph["topics"]] == [("/rover_01/unilidar/cloud", ["/rover_01/lidar"])]
    assert said == []


@pytest.mark.parametrize(
    "nodes, topic",
    [
        ([without(LIDAR, "name")], SENT),
        ([LIDAR | {"name": "{n}"}], SENT),
        ([LIDAR | {"namespace": "{space}", "renames": []}], SENT | {"value": "/rover_01/unilidar/cloud"}),
        ([LIDAR | {"hangs_on": ["lidar_on.parameter"]}], SENT),
        ([], SENT | {"value": "/rover_01/unilidar/cloud"}),
        ([LIDAR], SENT | {"direction": "subscribes"}),
    ],
    ids=["no name", "a name nobody can read", "a namespace nobody can read", "a condition", "no launch", "it only listens"],
)
def test_a_sender_that_the_code_does_not_settle_is_named_by_nobody_and_told(nodes, topic):
    graph, said = shown(nodes, [topic])
    (entry,) = graph["topics"]
    assert entry["name"] == "/rover_01/unilidar/cloud" and entry["senders"] == []
    assert len(said) == 1 and "/rover_01/unilidar/cloud" in said[0]


def test_a_second_sender_that_is_not_settled_is_told_beside_the_sure_one():
    spare = LIDAR | {"id": "launch.2", "name": "spare", "hangs_on": ["spare.parameter"]}
    graph, said = shown([LIDAR, spare])
    assert [one["senders"] for one in graph["topics"]] == [["/rover_01/lidar"]]
    assert len(said) == 1


DRIVE = SENT | {"id": "drive.topic", "value": "autonomous/cmd_vel", "message_type": "geometry_msgs/msg/TwistStamped"}


@pytest.mark.parametrize(
    "sources, senders",
    [
        ([{"what": "lidar.py", "declared": True}], ["/rover_01/lidar"]),
        ([{"what": "lidar.py sends it.", "declared": False}], []),
    ],
    ids=["declared", "declared by nobody"],
)
def test_a_command_topic_names_its_own_sender_only_when_a_person_declared_it(sources, senders):
    given = package("rover-01")
    given["join"]["other_command_sources"] = sources
    graph, said = shown([LIDAR], [DRIVE], given)
    assert [(one["command"], one["senders"]) for one in graph["topics"]] == [(True, senders)]
    assert len(said) == (0 if senders else 1)


@pytest.mark.parametrize("topics", [[DRIVE | {"direction": "subscribes"}], [DRIVE]], ids=["no sender", "one of two"])
def test_a_declared_source_of_commands_that_no_code_shows_is_told(topics):
    """A released gamepad program sends the topic, and its code does not stand in the robot's repository."""
    given = package("rover-01")
    given["join"]["other_command_sources"] = [{"what": "teleop_twist_joy", "declared": True}, {"what": "lidar.py", "declared": True}]
    graph, said = shown([LIDAR], topics, given)
    (entry,) = graph["topics"]
    assert entry["senders"] == (["/rover_01/lidar"] if topics == [DRIVE] else [])
    assert len(said) == 1 and entry["name"] in said[0] and "stops the motion tests" in said[0]


def test_a_command_topic_that_only_hive_sends_has_no_other_sender_and_nothing_to_tell():
    graph, said = shown([LIDAR], [DRIVE | {"direction": "subscribes"}])
    assert [(one["command"], one["senders"]) for one in graph["topics"]] == [(True, [])]
    assert said == []


def test_a_node_of_an_included_file_hangs_on_what_the_include_hangs_on():
    top = LAUNCH | {"file": "launch/top.launch.py"}
    include = {"id": "launch.2", "what": "include", "file": "launch/robot.launch.py", "hangs_on": ["on.parameter"],
               "source": top}
    graph, _ = shown([LIDAR, include, LIDAR | {"id": "launch.3", "name": "base", "source": top}])
    assert graph["nodes"] == [{"name": "/rover_01/base", "required": True}, {"name": "/rover_01/lidar", "required": False}]


def test_a_node_that_starts_in_one_place_surely_is_required_though_another_place_hangs_on_a_choice():
    graph, _ = shown([LIDAR, LIDAR | {"id": "launch.2", "hangs_on": ["x.parameter"]}])
    assert graph["nodes"] == [{"name": "/rover_01/lidar", "required": True}]


@pytest.mark.parametrize(("package_name", "program", "required"), [
    ("controller_manager", "spawner", False), ("controller_manager", "spawner.py", False), ("controller_manager", "unspawner", False),
    ("controller_manager", "hardware_spawner", False), ("controller_manager", "ros2_control_node", True),
    ("ros_gz_sim", "create", False), ("ros_ign_gazebo", "create", False), ("gazebo_ros", "spawn_entity.py", False),
    ("nav2_map_server", "map_saver_cli", False), ("nav2_map_server", "map_saver_server", True), ("own_base", "create", True)])
def test_a_program_that_ends_when_its_work_is_done_is_not_required(package_name, program, required):
    graph, _ = shown([LIDAR, LIDAR | {"package": package_name, "program": program, "name": "helper"}])
    assert graph["nodes"] == [{"name": "/rover_01/helper", "required": required}, {"name": "/rover_01/lidar", "required": True}]


EXPORT = {"id": "params1", "kind": "param_file", "path": "drone.params"}
CODE = {"id": "code1", "kind": "code", "path": "."}
NUMBER = {"id": "mav_sys_id.parameter", "kind": "parameter", "name": "MAV_SYS_ID", "value": 3, "status": "confirmed",
          "sources": [{"kind": "param_file", "input": "params1", "file": "drone.params", "lines": [1, 1], "quote": "x"}]}
ROS_FILE = [{"kind": "param_file", "input": "code1", "file": "config/companion.yaml", "lines": [1, 1], "quote": "x"}]
STATED = NUMBER | {"id": "px4.firmware_version", "kind": "firmware_version", "value": "1.18.0 (abc)"}


def mavlink(facts, firmware):
    given = NOTHING | {"facts": facts, "inputs": [EXPORT, CODE]}
    _, graph, missing = test_plan.build("c1", package("drone-01"), given, skill_cap_s=120, firmware=firmware)
    return graph.get("mavlink"), [one for one, _ in missing if "MAVLink" in one]


@pytest.mark.parametrize("facts", [[NUMBER], [NUMBER, STATED], [NUMBER, NUMBER | {"id": "again.parameter"}]])
def test_the_graph_of_a_drone_has_the_number_of_its_export_and_the_typed_firmware(facts):
    assert mavlink(facts, "1.18.0") == ({"systems": [3, 245], "firmware": "1.18.0"}, [])


@pytest.mark.parametrize(
    "facts, firmware",
    [
        ([], "1.18.0"),
        ([NUMBER], None),
        ([NUMBER | {"sources": ROS_FILE}], "1.18.0"),
        ([NUMBER | {"status": "unconfirmed"}], "1.18.0"),
        ([NUMBER, NUMBER | {"id": "again.parameter", "value": 4}], "1.18.0"),
        ([NUMBER | {"value": 0}], "1.18.0"),
        ([NUMBER | {"value": 245}], "1.18.0"),
        ([NUMBER, STATED | {"value": "1.17.0"}], "1.18.0"),
    ],
    ids=["no export", "no firmware", "a setting of the companion", "not confirmed", "two numbers", "no number of a system",
         "the number of Hive", "another firmware in the export"],
)
def test_a_drone_whose_number_or_firmware_is_not_settled_has_no_mavlink_part_and_it_is_told(facts, firmware):
    part, said = mavlink(facts, firmware)
    assert part is None and len(said) == 1


def test_the_rows_are_found_by_what_they_bound_not_by_their_names():
    given = package("rover-01")
    for number, row in enumerate(given["limits"]):
        row["id"] = f"row{number}.{row['quantity']}"
    plan, _, _ = test_plan.build("c1", given, NOTHING, skill_cap_s=120)
    assert {step["motion"] for step in moves(plan)} == {"drive"}  # the arm skills of this robot are blocked


def test_an_arm_that_may_be_tested_turns_one_joint_slowly_and_closes_the_empty_gripper():
    given = package("rover-01")
    for card in given["skills"]:
        if card["skill"] == "move_arm":
            card["state"] = "granted_pending_test"
    given["facts"].append(ELBOW)
    plan, _, missing = test_plan.build("c1", given, NOTHING, skill_cap_s=120)
    (joint,) = [step for step in moves(plan, "arm_motion") if step["motion"] == "joint"]
    assert (joint["part"], joint["speed_radps"], joint["angle_rad"]) == ("elbow", 0.2, round(math.radians(5), 4)), (
        missing
    )
    assert [step["gap_m"] for step in moves(plan) if step["motion"] == "gripper"] == [0.141, 0.056]  # open, then close


def test_a_wheel_is_never_taken_for_the_joint_of_the_arm():
    given = package("rover-01")
    for card in given["skills"]:
        if card["skill"] == "move_arm":
            card["state"] = "granted_pending_test"
    given["facts"].append(
        {
            "id": "base.left_wheel.velocity_limit",
            "kind": "velocity_limit",
            "value": 20.0,
            "unit": "rad/s",
            "status": "confirmed",
            "sources": [
                {
                    "kind": "urdf_element",
                    "input": "code1",
                    "file": "base.urdf",
                    "lines": [3, 3],
                    "ref": "//joint[@name='left_wheel']",
                    "quote": '<limit velocity="20"/>',
                }
            ],
        }
    )
    plan, _, missing = test_plan.build("c1", given, NOTHING, skill_cap_s=120)
    assert not [step for step in moves(plan) if step["motion"] == "joint"]
    assert "No arm test is written: no joint of the arm has a velocity limit." in dict(missing)


def test_a_robot_with_nothing_granted_and_no_stream_still_has_the_graph_to_compare():
    given = package("rover-01")
    given |= {"skills": [dict(card, state="blocked") for card in given["skills"]], "streams": [], "facts": [], "gaps": []}
    plan, _, _ = test_plan.build("c1", given, NOTHING)
    assert [test["test_id"] for test in plan["tests"]] == ["graph_match"]


def moved(robot):
    """Every skill that the example grants waits for its test, and what keeps the robot safe is not yet seen."""
    given = drone() if robot == "drone-01" else package(robot)
    for card in given["skills"]:
        if card["state"] != "blocked":
            card["state"] = "granted_pending_test"
    for fact in given["facts"]:
        if fact["kind"] in ("stop_interface", "command_timeout", "loss_action", "other_command_source"):
            fact["status"] = "unconfirmed"
    return given


def waits_for(plan):
    """Every test that each test waits for, directly or through another one."""
    found = {}
    for test in plan["tests"]:
        found[test["test_id"]] = set(test["needs"]).union(*(found[need] for need in test["needs"]))
    return found


@pytest.mark.parametrize("robot", ROBOTS)
def test_nothing_moves_before_the_stop_the_time_out_and_the_other_senders_are_looked_at(robot):
    plan, _, _ = test_plan.build("c1", moved(robot), NOTHING, skill_cap_s=60)
    still = {test["test_id"] for test in plan["tests"] if test["tier"] == 1} & {
        "streams_live", "graph_match", "live_parameters"
    }  # fmt: skip
    assert {"graph_match", "live_parameters"} <= still or robot == "drone-01"
    needs = waits_for(plan)
    for test in plan["tests"]:
        if test["tier"] > 1:
            assert still <= needs[test["test_id"]], test["test_id"]


@pytest.mark.parametrize("robot", ROBOTS)
def test_the_stop_is_tried_before_every_other_skill_that_moves_the_same_part(robot):
    given = moved(robot)
    plan, _, _ = test_plan.build("c1", given, NOTHING, skill_cap_s=60)
    needs = waits_for(plan)
    stops = [one for one in ("land", "hold") if one in needs]
    assert "hold" in stops
    if "land" in stops:
        assert "land" in needs["hold"]
    base = [card["skill"] for card in given["skills"]
            if card["skill"] in needs and card["needs_motion_grant"] and card["motion_class"] != "arm"]  # fmt: skip
    for skill in set(base) - set(stops):
        assert set(stops) <= needs[skill], skill


@pytest.mark.parametrize("robot", ROBOTS)
def test_without_a_test_of_the_stop_no_skill_that_moves_the_part_is_tested(robot):
    given = moved(robot)
    for card in given["skills"]:
        card.pop("timeout_s", None)
        if card["skill"] != "hold":
            card["timeout_s"] = 5
    plan, _, missing = test_plan.build("c1", given, NOTHING)
    tested = {test["test_id"] for test in plan["tests"] if test["kind"] == "skill"}
    moving = {card["skill"] for card in given["skills"] if card["needs_motion_grant"] and card["motion_class"] != "arm"}
    assert not tested & (moving - {"land"})
    named = {skill for _, skills in missing for skill in skills}
    pending = {card["skill"] for card in given["skills"] if card["state"] == "granted_pending_test"}
    assert pending - tested <= named


@pytest.mark.parametrize(("robot", "stop"), [("drone-01", "land"), ("rover-01", "hold"), ("mule-01", "hold")])
def test_a_stop_that_the_robot_does_not_have_keeps_every_other_move_back(robot, stop):
    given = moved(robot)
    for card in given["skills"]:
        card["state"] = "blocked" if card["skill"] == stop else "granted_pending_test"
    plan, _, missing = test_plan.build("c1", given, NOTHING, skill_cap_s=60)
    tested = {test["test_id"] for test in plan["tests"] if test["kind"] == "skill"}
    moving = {card["skill"] for card in given["skills"] if card["needs_motion_grant"] and card["motion_class"] != "arm"}
    assert not tested & (moving - {stop})
    named = {skill for _, skills in missing for skill in skills}
    assert moving - {stop} <= named
    assert stop == "hold" or "hold" in tested  # the other stop can still be tried alone


def test_a_stop_that_has_passed_its_test_holds_nothing_back():
    given = moved("rover-01")
    for card in given["skills"]:
        if card["skill"] == "hold":
            card["state"] = "tested"
    plan, _, _ = test_plan.build("c1", given, NOTHING, skill_cap_s=60)
    assert {"navigate_to", "drive_step"} <= {test["test_id"] for test in plan["tests"]}


def without_a_stop(robot):
    """A robot that has no stop of its own, with every skill waiting for its test."""
    given = moved(robot)
    for card in given["skills"]:
        card["state"] = "granted_pending_test"
    given["facts"].append(ELBOW)
    given["join"]["stop"] = {"trigger": OWN_STOP + "zero speed on /rover_01/cmd_vel, seen in odometry", "state_stream": "odometry"}
    return given


def test_hives_own_stop_is_tried_before_anything_else_moves_that_part():
    given = without_a_stop("rover-01")
    given["gaps"] = [gap("stop", id="join.hives_own_stop")]
    plan, _, _ = test_plan.build("c1", given, NOTHING, skill_cap_s=60)
    needs, by_id = waits_for(plan), {test["test_id"]: test for test in plan["tests"]}
    stops = {"base": by_id["hive_stop_base"], "arm": by_id["hive_stop_arm"]}
    for part, test in stops.items():
        assert test["tier"] == 2 and "stop" in test["about"] and "power" in test["steps"][0]["says"]
        assert {card["skill"] for card in given["skills"] if card["needs_motion_grant"]} | {"hold"} <= set(test["skills"])
        moving = {card["skill"] for card in given["skills"]
                  if card["needs_motion_grant"] and (card["motion_class"] == "arm") == (part == "arm")} & set(by_id)  # fmt: skip
        assert moving and all(test["test_id"] in needs[one] for one in moving | {f"{part}_motion"})
    assert "footprint" in needs["hive_stop_base"] or "footprint" not in by_id


def test_hives_own_stop_ends_a_motion_at_half_its_way():
    """A motion that reaches its goal shows no stop."""
    plan, _, _ = test_plan.build("c1", without_a_stop("rover-01"), NOTHING, skill_cap_s=60)
    by_id = {test["test_id"]: test for test in plan["tests"]}
    for part, way, cap in (("base", "distance_m", "max_distance_m"), ("arm", "angle_rad", "max_angle_rad")):
        (move,) = [step for step in by_id[f"hive_stop_{part}"]["steps"] if step["kind"] == "move"]
        first = next(step for step in by_id[f"{part}_motion"]["steps"] if step["kind"] == "move")
        assert move[way] == first[way] and move[cap] == pytest.approx(first[way] / 2, abs=1e-4)
        assert by_id[f"hive_stop_{part}"]["steps"][-1]["kind"] == "observe"


def test_a_person_looks_at_the_part_because_readings_may_only_repeat_the_command():
    """A driver without encoders adds up its commands and sends the sum as odometry: that is zero while the wheels still turn."""
    plan, _, _ = test_plan.build("c1", without_a_stop("rover-01"), NOTHING, skill_cap_s=60)
    for test in (one for one in plan["tests"] if one["test_id"].startswith("hive_stop")):
        move = next(number for number, step in enumerate(test["steps"]) if step["kind"] == "move")
        (looks,) = [step["says"] for step in test["steps"][move + 1:] if step["kind"] == "person"]
        assert "look" in looks.lower() and ("wheels" in looks or "arm" in looks)


@pytest.mark.parametrize("robot", ROBOTS)
def test_a_robot_with_a_stop_gets_no_test_of_hives_own_for_its_base(robot):
    plan, _, _ = test_plan.build("c1", moved(robot), NOTHING, skill_cap_s=60)
    assert "hive_stop_base" not in {test["test_id"] for test in plan["tests"]}


def with_a_moving_arm(robot="rover-01"):
    given = moved(robot)
    for card in given["skills"]:
        card["state"] = "granted_pending_test"
    given["facts"].append(ELBOW)
    return given


def test_the_robots_own_stop_ends_a_motion_of_the_base_before_the_base_does_anything_else():
    """A topic can say that the base is held while nothing holds it. Only a motion that the stop ends shows that it does."""
    given = with_a_moving_arm() | {"gaps": [gap("stop", id="join.robots_stop")]}
    plan, _, _ = test_plan.build("c1", given, NOTHING, skill_cap_s=60)
    needs, by_id = waits_for(plan), {test["test_id"]: test for test in plan["tests"]}
    test, stop = by_id["robot_stop_base"], given["join"]["stop"]
    (move,) = [step for step in test["steps"] if step["kind"] == "move"]
    first = next(step for step in by_id["base_motion"]["steps"] if step["kind"] == "move")
    # Hive's own cap may not end it: then a stop that does nothing would pass too
    assert move["distance_m"] == first["distance_m"] <= move["max_distance_m"] == first["max_distance_m"]
    says = " ".join(step["says"] for step in test["steps"])
    assert stop["trigger"] in says and stop["reset"] in says and "power" in test["steps"][0]["says"] and "goes on sending" in says
    # its limit on the time ends the motion just before the goal, so the plan says where a stop that works leaves the base
    assert f"near {first['distance_m'] / 2:g} m" in test["steps"][3]["says"] and "the limits of Hive" in test["steps"][3]["says"]
    assert "stop" in test["about"] and "live_parameters" in test["needs"]
    assert all("robot_stop_base" in needs[one] for one in ("base_motion", "drive_step", "navigate_to") if one in by_id)


def test_the_stop_of_a_base_says_nothing_about_its_arm_so_hives_own_is_tried_there():
    plan, _, _ = test_plan.build("c1", with_a_moving_arm(), NOTHING, skill_cap_s=60)
    needs, by_id = waits_for(plan), {test["test_id"]: test for test in plan["tests"]}
    test = by_id["hive_stop_arm"]
    assert "for its base" in test["steps"][0]["says"] and "power" in test["steps"][0]["says"]
    assert "hive_stop_arm" in needs["arm_motion"] and "hive_stop_base" not in by_id


@pytest.mark.parametrize("state, flies", [("blocked", False), ("granted_pending_test", True), ("tested", True)])
def test_no_flight_is_written_for_a_drone_that_may_not_take_off(state, flies):
    given = package("drone-01")
    for card in given["skills"]:
        card["state"] = state if card["skill"] == "take_off" else "granted_pending_test"
    plan, _, missing = test_plan.build("c1", given, NOTHING, skill_cap_s=120)
    assert bool(moves(plan)) == flies
    assert flies or any("may not take off" in one for one, _ in missing)


def test_the_first_flight_stays_below_the_height_that_the_drone_may_reach():
    given = drone()
    for one in given["limits"]:
        if one["quantity"] == "altitude":
            one["max"] = 0.4
    plan, _, _ = test_plan.build("c1", given, NOTHING, skill_cap_s=120)
    assert moves(plan)[0]["height_m"] == 0.4 and "0.4 m" in moves(plan)[0]["says"]


def test_a_robot_that_may_not_move_leaves_hives_own_stop_to_a_person():
    given = without_a_stop("rover-01") | {"gaps": [gap("stop", id="join.hives_own_stop")]}
    for card in given["skills"]:
        card["state"] = "blocked"
    plan, _, _ = test_plan.build("c1", given, NOTHING, skill_cap_s=60)
    assert [test["test_id"] for test in plan["tests"] if "stop" in test["about"]] == ["live_parameters"]


def gap(about, **more):
    return {"id": "x.gap", "kind": "calibration_required", "about": about, "text": "Look at it.", "blocks": "nothing",
            "closed_by": "live_test"} | more


def planned(robot="rover-01", gaps=(), **changed):
    given = package(robot) | {"gaps": list(gaps)} | changed
    plan, _, _ = test_plan.build("c1", given, NOTHING, skill_cap_s=120)
    return plan["tests"]


def holding(tests, ident):
    return [test for test in tests if ident in test["about"]]


@pytest.mark.parametrize("robot", ROBOTS)
def test_every_gap_that_a_live_test_closes_stands_in_a_test(robot):
    given = package(robot)
    plan, _, _ = test_plan.build("c1", given, NOTHING, skill_cap_s=120)
    about = [ident for test in plan["tests"] for ident in test["about"]]
    said = " ".join(step["says"] for test in plan["tests"] for step in test["steps"])
    for one in given["gaps"]:
        assert (one["text"] in said) == (one["closed_by"] == "live_test"), one["id"]
        if one["closed_by"] == "live_test":
            assert sum(ident in (one["about"], one["id"]) for ident in about) == 1, one["id"]
    assert len({test["test_id"] for test in plan["tests"]}) == len(plan["tests"])


@pytest.mark.parametrize(
    "about, test",
    [
        ("base.footprint", "footprint"),
        ("lidar.mount_pose", "lidar_mount"),
        ("wrist_camera.mount_pose", "camera_mount"),
        ("base.command_timeout", "live_parameters"),
        ("base.velocity_command", "live_parameters"),
        ("stream.odometry", "streams_live"),
        ("stream.never_seen", "streams_live"),
        ("base.turn_rate_limit", "base_motion"),
        ("speed_limit", "base_motion"),
        ("stop_distance", "base_motion"),
        ("intrinsics", "lens_values"),
    ],
)
def test_a_gap_goes_to_the_test_that_measures_it(about, test):
    assert [one["test_id"] for one in holding(planned(gaps=[gap(about)]), about)] == [test]


def test_a_gap_about_motion_of_a_robot_that_may_not_move_is_checked_by_a_person():
    given = [card | {"state": "blocked"} for card in package("rover-01")["skills"]]
    (test,) = holding(planned(gaps=[gap("base.speed_limit")], skills=given), "base.speed_limit")
    assert test["test_id"] == "live_parameters" and not moves({"tests": [test]})


def test_nothing_is_picked_before_a_person_has_seen_that_the_arm_carries_the_camera():
    given = with_a_moving_arm() | {"gaps": [gap("wrist_camera.mount_pose", id="seat.wrist_camera")]}
    plan, _, _ = test_plan.build("c1", given, NOTHING, skill_cap_s=60)
    needs, uses = waits_for(plan), {card["skill"]: card["needs_streams"] for card in given["skills"]}
    assert "wrist_camera" in uses["pick"] and "wrist_camera" not in uses["drive_step"]
    assert "camera_mount" in needs["pick"] and "camera_mount" not in needs["drive_step"]
    (test,) = holding(plan["tests"], "wrist_camera.mount_pose")
    assert test["test_id"] == "camera_mount" and [step for step in test["steps"] if step["kind"] == "person"]


def test_a_test_of_the_arm_says_nothing_about_the_stop_of_the_base():
    given = with_a_moving_arm()
    given["skills"] = [card for card in given["skills"] if card["motion_class"] == "arm"]
    given["gaps"] = [gap("stop", id="join.robots_stop")]
    plan, _, _ = test_plan.build("c1", given, NOTHING, skill_cap_s=60)
    assert "hive_stop_arm" in {test["test_id"] for test in plan["tests"]}
    assert [test["test_id"] for test in holding(plan["tests"], "stop")] == ["live_parameters"]


def test_a_gap_that_a_person_closes_makes_no_test():
    assert not holding(planned(gaps=[gap("base.footprint", closed_by="person")], facts=[]), "base.footprint")


def test_the_words_of_a_document_stand_on_the_card_of_the_person():
    hint = gap("mount_pose", id="hint1", text="manual.pdf page 3 says something.", hint="The LiDAR sits 31 cm high.")
    (test,) = holding(planned(gaps=[hint]), "mount_pose")
    (card,) = [step for step in test["steps"] if step["kind"] == "person"]
    assert "manual.pdf page 3 says something." in card["says"] and "The LiDAR sits 31 cm high." in card["says"]


def test_a_gap_about_no_single_thing_is_named_by_its_own_id():
    tests = planned(gaps=[gap("size of the retry bins", id="retry_bins")])
    assert [test["test_id"] for test in holding(tests, "retry_bins")] == ["live_parameters"]


@pytest.mark.parametrize("status, tested", [("unconfirmed", True), (None, True), ("confirmed", False)])
def test_a_camera_whose_lens_topic_is_open_gets_the_lens_test_too(status, tested):
    given = package("rover-01")
    camera = next(one for one in given["streams"] if one["kind"] in test_plan.CAMERAS)
    camera["field_status"] = [{"fields": ["intrinsics_topic"], "status": status, "source": SCAN}] if status else []
    about = f"stream.{camera['id']}"
    tests = planned(gaps=[gap(about)], streams=given["streams"], facts=[])
    assert [one["test_id"] for one in holding(tests, about)] == ["streams_live"] + ["lens_values"] * tested


def test_many_hints_still_make_a_plan_that_fits_the_format():
    hints = [gap("mass", id=f"hint{number}", hint=f"It weighs {number} kg.") for number in range(60)]
    (test,) = holding(planned(gaps=hints), "mass")
    assert all(f"It weighs {number} kg." in str(test["steps"]) for number in range(60))


def test_the_first_motion_also_tries_the_turn_rate_that_hive_guessed():
    """Only a person can name the limit of the robot, and whether it turns at all still has to be seen."""
    for kind, turns in (("calibration_required", 1), ("missing_role", 0)):
        given = package("rover-01") | {"gaps": [gap("base.turn_rate_limit", closed_by="person", kind=kind)]}
        plan, _, _ = test_plan.build("c1", given, NOTHING, skill_cap_s=120)
        assert len([step for step in moves(plan) if step["motion"] == "turn"]) == turns


@pytest.mark.parametrize(("about", "turns"), [("base.turn_rate_limit", True), ("base.speed_limit", False)])
def test_the_first_motion_turns_once_when_the_turn_rate_is_still_to_be_measured(about, turns):
    tests = planned(gaps=[gap(about)])
    (test,) = holding(tests, about)
    found = [step for step in test["steps"] if step.get("motion") == "turn"]
    assert test["test_id"] == "base_motion" and bool(found) == turns
    for step in found:  # the smallest turn rate of the limits, and no further than the time of one step allows
        assert step["speed_radps"] == 0.3 and step["max_angle_rad"] == pytest.approx(math.pi / 4, abs=1e-3)
        assert step["angle_rad"] <= min(step["max_angle_rad"], step["speed_radps"] * step["max_time_s"])


@pytest.mark.parametrize(("joint", "joint_type", "turns"), [
    ("front_left_steering_joint", "revolute", False), ("back_right_corner_joint", "revolute", False), ("steering_column_joint", "fixed", True), ("front_left_wheel_joint", "continuous", True)])
def test_a_base_that_steers_its_wheels_is_never_asked_to_turn_on_the_spot(joint, joint_type, turns):
    given = package("rover-01") | {"gaps": [gap("base.turn_rate_limit")]}
    read = {"id": "a.joint", "kind": "joint", "value": joint, "joint_type": joint_type, "sources": [SCAN]}
    plan, _, _ = test_plan.build("c1", given, NOTHING | {"facts": [read]}, skill_cap_s=120)
    assert bool([step for step in moves(plan) if step["motion"] == "turn"]) == turns
    assert [step for step in moves(plan) if step["motion"] == "drive"]


@pytest.mark.parametrize(("name", "value", "turns"), [
    ("steering_joints_names", ["virtual_front_wheel_joint"], False), ("steering_joint_name", "front_joint", False),
    ("front_wheels_names", ["front_left_joint", "front_right_joint"], False),  # the older name, which ros2_controllers still takes
    ("steering_joints_names", [], True), ("traction_joints_names", ["virtual_rear_wheel_joint"], True)])
def test_a_controller_that_steers_says_so_too(name, value, turns):
    """As the car of ros2_control_demos: no name of a joint says that it steers, only the setting that lists it."""
    given = package("rover-01") | {"gaps": [gap("base.turn_rate_limit")]}
    read = {"id": "a.parameter", "kind": "parameter", "name": name, "value": value, "node": "car", "sources": [SCAN]}
    plan, _, _ = test_plan.build("c1", given, NOTHING | {"facts": [read]}, skill_cap_s=120)
    assert bool([step for step in moves(plan) if step["motion"] == "turn"]) == turns


def sends(message_type, direction="publishes"):
    return {"facts": [{"id": "a.topic", "kind": "topic", "value": "to_wheels", "direction": direction, "message_type": message_type, "sources": [SCAN]}]}


def setting(name, value):
    return {"facts": [{"id": "a.parameter", "kind": "parameter", "name": name, "value": value, "sources": [SCAN]}]}


def needs(package_name):
    return {"packages": [{"name": "car_base", "depends": [{"name": package_name, "tag": "depend"}], "programs": []}]}


@pytest.mark.parametrize(("shown", "turns"), [
    (sends("ackermann_msgs/msg/AckermannDriveStamped"), False), (sends("osr_interfaces/msg/CommandCorner"), False), (needs("hunter_msgs"), False),
    (needs("ackermann_msgs"), False), (setting("max_steer_vel", 8.0), False), (setting("car.steering_servo_pin", 4), False),
    (sends("ackermann_msgs/msg/AckermannDriveStamped", "subscribes"), True), (setting("use_steering", False), True), (setting("steer_pin", 0), False),
    (setting("wheelbase", 0.5), True), (setting("wheel_base", 0.387), True),  # robots that turn on the spot have one too
    (setting("FollowPath.AckermannConstraints.min_turning_r", 0.2), True),  # Nav2 names it for every robot
    (needs("geometry_msgs"), True)])
def test_a_car_shows_by_its_messages_and_settings_that_it_steers(shown, turns):
    """As Hunter, the JPL rover and ros2_rover, whose drivers take a plain speed."""
    given = package("rover-01") | {"gaps": [gap("base.turn_rate_limit")]}
    plan, _, _ = test_plan.build("c1", given, NOTHING | shown, skill_cap_s=120)
    assert bool([step for step in moves(plan) if step["motion"] == "turn"]) == turns


def test_without_a_limit_of_the_turn_rate_the_first_motion_does_not_turn():
    rows = [row for row in package("rover-01")["limits"] if row["quantity"] != "turn_rate"]
    given = package("rover-01")
    for card in given["skills"]:
        card["limits"] = [one for one in card["limits"] if one in {row["id"] for row in rows}]
    tests = planned(gaps=[gap("base.turn_rate_limit")], limits=rows, skills=given["skills"])
    (test,) = holding(tests, "base.turn_rate_limit")
    assert not [step for step in test["steps"] if step.get("motion") == "turn"]


@pytest.mark.parametrize("state, flies", [("blocked", False), ("granted_pending_test", True), ("tested", True)])
def test_no_flight_is_written_for_a_drone_whose_landing_is_blocked(state, flies):
    given = drone()
    for card in given["skills"]:
        card["state"] = state if card["skill"] == "land" else "granted_pending_test"
    plan, _, missing = test_plan.build("c1", given, NOTHING, skill_cap_s=120)
    assert bool(moves(plan)) == flies
    assert flies or any("lack a landing" in one for one, _ in missing)


@pytest.mark.parametrize("quantity, robot, limit, motion, way, speed", [
    ("speed", "rover-01", 0.03, "drive", "distance_m", "speed_mps"),
    ("joint_speed_share", "rover-01", 0.02, "joint", "angle_rad", "speed_radps")])
def test_a_slow_robot_gets_a_first_step_that_it_can_finish_in_time(quantity, robot, limit, motion, way, speed):
    given = package(robot)
    given["facts"].append(ELBOW)
    for card in given["skills"]:
        card["state"] = "granted_pending_test"
    for one in given["limits"]:
        if one["quantity"] == quantity:
            one["max"] = limit
    plan, _, _ = test_plan.build("c1", given, NOTHING, skill_cap_s=120)
    [step] = [step for step in moves(plan, "base_motion" if motion == "drive" else "arm_motion") if step["motion"] == motion]
    assert 0 < step[way] <= step[speed] * step["max_time_s"] + 1e-9 and str(step[way]) in step["says"]


def test_the_stop_of_the_robot_itself_is_tried_while_nothing_moves():
    plan, _, _ = test_plan.build("c1", package("rover-01"), NOTHING, skill_cap_s=120)
    tests = {test["test_id"]: test for test in plan["tests"]}
    says = " ".join(step["says"] for step in tests["live_parameters"]["steps"])
    stop = package("rover-01")["join"]["stop"]
    assert stop["trigger"] in says and stop["reset"] in says and stop["state_stream"] in says
    assert all("live_parameters" in test["needs"] for test in tests.values() if test["kind"] in ("ground_motion", "arm_motion"))


@pytest.mark.parametrize("robot, trigger", [("drone-01", None), ("rover-01", OWN_STOP + "zero speed on /x, seen in odometry")])
def test_a_stop_that_is_hives_has_no_such_step(robot, trigger):
    given = package(robot)
    given["join"]["stop"] |= {"trigger": trigger} if trigger else {}
    plan, _, _ = test_plan.build("c1", given, NOTHING, skill_cap_s=120)
    assert not [step for test in plan["tests"] for step in test["steps"] if "own stop while nothing moves" in step["says"]]
