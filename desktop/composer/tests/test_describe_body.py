"""The kind of body is named only when the signs in the files agree. Every robot here is made up."""

import json
import time
from pathlib import Path

import pytest
from hive_common import pages

import hive_models.clean_copy
from hive_composer import compose
from hive_composer.describe import body

from .test_break_full_names import FILES
from .test_break_held_out import BODY, LEGS
from .test_compose import order, settings
from .test_read_parse_setup import RESULT, job, run

DRONE = {"firmware": {"autopilot": "px4", "version": "1.18.0", "build_target": "x", "airframe": "own"}}


def fact(kind: str, value, **more) -> dict:
    return {"id": f"{more.get('name') or value}.{kind}", "kind": kind, "value": value, "status": "confirmed",
            "sources": [{"file": "own.urdf"}]} | more


def joints(*rows: str, turns: str = "revolute") -> list[dict]:
    """Rows of joints that hang on the body one after another: "a b c" is the joint a, on it b, on it c."""
    made = []
    for row in rows:
        parent = "body"
        for name in row.split():
            how = "fixed" if name.startswith("fixed") else "continuous" if "wheel" in name else turns
            made.append(fact("joint", name, joint_type=how, parent=parent, child=f"{name}_part"))
            parent = f"{name}_part"
    return made


def match(role: str, level: str = "L3") -> dict:
    return {"role": role, "level": level, "brick": role}


def kind(facts: list[dict], *roles, intake=None) -> tuple:
    return body.kind({"facts": facts}, intake or {}, [match(*one) if isinstance(one, tuple) else match(one) for one in roles])


DRIVES, MOVES = "base.velocity_command", "arm.trajectory_action"
WHEELS = ("left_wheel", "right_wheel")
ARM = "shoulder fixed_plate elbow wrist"


@pytest.mark.parametrize("facts, roles, expected", [
    (joints(*WHEELS), [DRIVES], "wheeled_base"),
    (joints(*WHEELS), [(DRIVES, "L1")], "wheeled_base"),
    ([fact("parameter", 0.1, name="wheel_radius")], [DRIVES], "wheeled_base"),
    (joints(*WHEELS, ARM), [DRIVES, MOVES], "wheeled_base_with_arm"),
    (joints(ARM), [MOVES], "fixed_arm"),
    (joints("rocker bogie steer front_wheel", "pan tilt"), [DRIVES], "wheeled_base"),
    (joints(*WHEELS), [DRIVES, "arm.joint_state"], "wheeled_base"),
    (joints(ARM, ARM.replace(" ", "_2 ") + "_2"), [MOVES], "fixed_arm"),
    (joints(ARM) + [fact("topic", "/drone/pose")], [MOVES], "fixed_arm"),
    ([fact("topic", "wheels", message_type="own_msgs/msg/WheelStatus")], [(DRIVES, "L1")], "wheeled_base"),
    ([], [DRIVES], "wheeled_base"),
    ([], [MOVES], "fixed_arm"),
], ids=["wheels", "wheels and a weak match", "a setting of the wheels", "wheels and an arm", "an arm", "wheels on a rocker",
        "joint states are no arm", "two arms", "an arm that looks at a drone", "a message about the wheels",
        "nothing of the body is shown", "nothing of the arm is shown"])
def test_signs_that_agree_name_the_kind(facts, roles, expected):
    assert kind(facts, *roles) == (expected, None)


@pytest.mark.parametrize("facts, roles, why", [
    (joints("a1 a2", "b1 b2", "c1 c2", "d1 d2"), [DRIVES], "none of its joints is a wheel, such as a1"),
    (joints("a1 a2", "b1 b2"), [DRIVES, MOVES], "none of its joints is a wheel"),
    ([], [(DRIVES, "L1")], "nothing in the files shows wheels"),
    ([fact("topic", "LHipYaw/state")], [MOVES], "the word hip, as of a robot that walks"),
    ([fact("parameter", ["FL_calf_joint"], name="joints")], [MOVES], "the parameter joints has the word calf"),
    ([fact("service", "take_off")], [DRIVES], "the service take_off has the word takeoff, as of a robot that flies"),
    ([fact("topic", "left_thruster")], [DRIVES], "as of a robot that swims or flies"),
    (joints(*WHEELS) + [fact("link", "knee")], [DRIVES], "the word knee"),
    (joints(*WHEELS), [MOVES], "speaks of wheels, but nothing known drives them"),
    (joints(*WHEELS), [DRIVES, MOVES], "the files show no 3 joints one after another"),
    (joints("pan tilt"), [MOVES], "the files show no 3 joints one after another"),
    (joints("a1 a2 a3", "b1 b2 b3", "c1 c2 c3", "d1 d2 d3"), [MOVES], "own.urdf shows 4 rows of joints on one body"),
    (joints(*WHEELS, "a1 a2 a3", "b1 b2 b3", "c1 c2 c3"), [DRIVES, MOVES], "own.urdf shows 3 rows of joints on one body"),
    (joints("a1 a2 steering_wheel"), [(DRIVES, "L1")], "none of its joints is a wheel"),
    ([fact("parameter", 0.2, name="steering_wheel_radius")], [(DRIVES, "L1")], "nothing in the files shows wheels"),
    (joints("fixed_wheel_laser"), [(DRIVES, "L1")], "nothing in the files shows wheels"),
    (joints(*WHEELS, ARM), [DRIVES], "(shoulder, elbow, wrist), but nothing known moves them"),
    (joints(*WHEELS), ["arm.joint_state"], "no base and no arm that Hive knows how to command"),
    ([], ["base.joystick_input"], "no base and no arm that Hive knows how to command"),
    (joints(*WHEELS, ARM), [(DRIVES, "L0"), (MOVES, "L0")], "no base and no arm that Hive knows how to command"),
    ([], ["arm.wrench_state"], "no base and no arm that Hive knows how to command"),
    ([], ["arm.tool_pose", "arm.tool_io_command"], "no base and no arm that Hive knows how to command"),
    ([], ["base.odometry"], "nothing in the files shows wheels"),
    (joints("left_paddle_wheel", "right_paddle_wheel"), [DRIVES], "none of its joints is a wheel"),
    (joints("reaction_wheel_x", "reaction_wheel_y"), [DRIVES], "none of its joints is a wheel"),
    (joints("nose_wheel", *WHEELS) + joints("aileron_left", "aileron_right"), [DRIVES], "the word aileron, as of a robot that flies"),
], ids=["legs without a telling name", "legs that follow a trajectory", "a weak match alone", "a humanoid",
        "legs in a list of joints", "a drone with a speed command", "a boat", "wheels on legs",
        "an arm on a base that nobody reads", "wheels that are called an arm", "a camera that turns and tilts", "four legs that follow a trajectory",
        "wheels and three legs", "a wheel to steer by hand",
        "the size of a wheel to steer by hand", "a laser that measures a wheel",
        "an arm that nobody reads", "only joint states", "only a joystick", "no match", "a force sensor",
        "a tool without an arm", "a camera that tells where it is", "a paddle boat", "a body that turns itself in space",
        "a plane on its landing wheels"])
def test_signs_that_do_not_agree_or_are_too_few_name_no_kind(facts, roles, why):
    named, said = kind(facts, *roles)
    assert named is None
    assert why in said and "kind of body is unknown" in said and len(said) <= 300


@pytest.mark.parametrize("facts, why", [
    ([fact("parameter", 6, name="CA_AIRFRAME")], "CA_AIRFRAME is 6"),
    ([fact("parameter", 1.0, name="MAV_TYPE")], "MAV_TYPE is 1"),
    (joints(*WHEELS), "left_wheel is a wheel"),
], ids=["a rover with an autopilot", "a plane", "wheels"])
def test_a_firmware_alone_does_not_make_a_multirotor(facts, why):
    named, said = kind(facts, intake=DRONE)
    assert named is None and why in said


@pytest.mark.parametrize("facts", [
    [],
    [fact("parameter", 0, name="CA_AIRFRAME"), fact("parameter", 2, name="MAV_TYPE")],
    [fact("parameter", [6], name="CA_AIRFRAME")],
    [fact("parameter", 0.1, name="odometry.wheel_radius")],
    joints("gimbal_yaw gimbal_pitch gimbal_roll"),
    [fact("topic", "rotor_speeds")],
])
def test_a_firmware_that_nothing_speaks_against_is_a_multirotor(facts):
    assert kind(facts, DRIVES, intake=DRONE) == ("multirotor", None)


def drone(airframe: str, *settings: tuple, build_target="px4_fmu-v6x_default", file="own.params") -> tuple[dict, dict]:
    """(facts, intake) of a drone: what its export says and what a person typed."""
    source = {"input": "i1", "file": file, "lines": [3, 3], "quote": "1\t1", "kind": "param_file"}
    facts = [fact("parameter", value, name=name, sources=[source]) for name, value in settings]
    typed = DRONE["firmware"] | {"airframe": airframe, "build_target": build_target}
    return {"facts": facts, "inputs": [{"id": "i1", "kind": "param_file", "path": file}]}, {"firmware": typed}


@pytest.mark.parametrize("airframe, build_target, settings", [
    ("own", "px4_fmu-v6x_default", []),
    ("4001", "px4_sitl_default", []),
    ("quadrotor", "px4_sitl_default", [("MAV_TYPE", 0), ("CA_ROTOR_COUNT", 4)]),
    ("own", "px4_fmu-v6x_default", [("SYS_AUTOSTART", 22001)]),
    ("4020", "px4_fmu-v6x_default", [("SYS_AUTOSTART", 4020)]),
    ("own", "px4_fmu-v6x_default", [("CA_AIRFRAME", 9), ("MAV_TYPE", 2)]),
], ids=["no export", "a number that only a person typed", "the number of rotors alone", "a script of its own",
        "a number of two vehicles", "a custom mixer"])
def test_an_airframe_that_no_export_names_stops_all_motion_and_is_shown(airframe, build_target, settings):
    facts, intake = drone(airframe, *settings, build_target=build_target)
    gap, = body.airframe(facts, intake)
    assert (gap["kind"], gap["blocks"], gap["closed_by"]) == ("low_confidence_match", "all_motion", "person")
    assert f'"{airframe}"' in gap["text"] and f'"{build_target}"' in gap["text"]
    assert pages.errors(gap, "hive.gap/v1") == []


@pytest.mark.parametrize("airframe, build_target, settings", [
    ("VTOL tailsitter", "x", [("CA_AIRFRAME", 0)]),
    ("Tail-Sitter", "x", [("MAV_TYPE", 2)]),
    ("own", "px4_fmu-v5_rover", [("CA_AIRFRAME", 0)]),
    ("13200", "x", [("CA_AIRFRAME", 0)]),
    ("4001_quad_x", "x", [("SYS_AUTOSTART", 4015)]),
])
def test_typed_words_that_do_not_agree_with_the_export_stop_all_motion(airframe, build_target, settings):
    facts, intake = drone(airframe, *settings, build_target=build_target)
    assert body.kind(facts, intake, []) == ("multirotor", None)
    gap, = body.airframe(facts, intake)
    assert (gap["kind"], gap["blocks"], gap["closed_by"]) == ("conflict", "all_motion", "person")
    assert f'"{airframe}"' in gap["text"] and settings[0][0] in gap["text"] and gap["source"]["file"] == "own.params"
    assert pages.errors(gap, "hive.gap/v1") == []


@pytest.mark.parametrize("airframe, settings", [
    ("own", [("CA_AIRFRAME", 0)]),
    ("quad", [("CA_AIRFRAME", 0), ("SYS_AUTOSTART", 22001)]),
    ("hexa", [("MAV_TYPE", 13)]),
    ("4001", [("SYS_AUTOSTART", 4001)]),
    ("4500_clover4", [("SYS_AUTOSTART", 4500)]),
    ("4017_nxp_hovergames", [("SYS_AUTOSTART", 4017)]),
    ("5010_xplane_ehang184", [("SYS_AUTOSTART", 5010)]),
    ("sub250 quad, fw 1.18.0", [("CA_AIRFRAME", 0)]),
    ("quad after the drawing", [("CA_AIRFRAME", 0)]),
])
def test_an_export_that_names_a_multirotor_needs_no_word(airframe, settings):
    facts, intake = drone(airframe, *settings)
    assert body.kind(facts, intake, []) == ("multirotor", None) and body.airframe(facts, intake) == []


@pytest.mark.parametrize("airframe, build_target", [
    ("VTOL tailsitter", "x"), ("TailSitter", "x"), ("generic tilt rotor", "x"), ("own", "px4_fmu-v5_rover"), ("13200", "x"),
    ("fixed-wing", "x"), ("RC car", "x"), ("quadplane", "x"), ("Wingcopter", "x"), ("own", "own_board_fw")])
def test_typed_words_of_another_vehicle_never_become_a_multirotor(airframe, build_target):
    facts, intake = drone(airframe, ("SYS_AUTOSTART", 22001), build_target=build_target)
    named, said = body.kind(facts, intake, [])
    assert named is None and f'"{airframe}"' in said and f'"{build_target}"' in said and len(said) <= 300


@pytest.mark.parametrize("version", ["v1.18.0", "1.18", "1.18.0-rc1", "1.17.0", "main"])
@pytest.mark.parametrize("airframe, settings", [("13200", [("CA_AIRFRAME", 0)]), ("4001_quad_x", [("SYS_AUTOSTART", 4015)])])
def test_a_typed_number_is_compared_with_the_export_however_the_version_is_written(version, airframe, settings):
    facts, intake = drone(airframe, *settings)
    intake["firmware"] = intake["firmware"] | {"version": version}
    gap, = body.airframe(facts, intake)
    assert (gap["kind"], gap["blocks"]) == ("conflict", "all_motion")


@pytest.mark.parametrize("version", ["v1.18.0", "1.18", "1.18.0"])
def test_a_typed_number_of_another_vehicle_is_no_multirotor_however_the_version_is_written(version):
    facts, intake = drone("13200")
    intake["firmware"] = intake["firmware"] | {"version": version}
    assert body.kind(facts, intake, [])[0] is None


def test_an_export_with_the_airframe_of_another_vehicle_is_no_multirotor():
    named, said = body.kind(*drone("own", ("SYS_AUTOSTART", 13200)), [])
    assert named is None and "SYS_AUTOSTART is 13200" in said


def test_the_number_of_another_release_names_no_vehicle():
    """4003 is a plane in PX4 1.18.0. Nobody looked at the lists of the other releases."""
    facts, intake = drone("4003")
    intake["firmware"]["version"] = "1.13.0"
    assert body.kind(facts, intake, [])[0] == "multirotor" and len(body.airframe(facts, intake)) == 1


def test_a_setting_of_the_companion_computer_names_no_airframe():
    facts, intake = drone("own", ("CA_AIRFRAME", 0), file="config/own.yaml")
    assert len(body.airframe(facts, intake)) == 1


def test_long_typed_words_fit_into_the_gap():
    facts, intake = drone("a" * 500, ("SYS_AUTOSTART", 4001), build_target="boat " * 90)
    gap, = body.airframe(facts, intake)
    assert pages.errors(gap, "hive.gap/v1") == [] and "aaaa" in gap["text"] and "boat" in gap["text"]
    assert body.airframe(*drone("own", file="x")) and body.airframe({"facts": []}, {}) == []


def setting(name: str, value, file: str) -> dict:
    return fact("parameter", value, name=name) | {"sources": [{"kind": "param_file", "input": "code1", "file": file}]}


def two_robots(*loaded: str, **more) -> tuple[dict, list[dict]]:
    """The code of an arm that is sold alone and on wheels. `loaded`: the settings files that the launch file loads."""
    given = [setting("drive.type", "diff_drive_controller/DiffDriveController", "config/wheels.yaml"),
             setting("wheel_separation", 0.5, "config/wheels.yaml"),
             setting("arm.type", "joint_trajectory_controller/JointTrajectoryController", "config/arm.yaml")]
    source = {"kind": "code_line", "input": "code1", "file": "launch/robot.launch.py"}
    node = {"id": "robot.manager", "what": "node", "package": "controller_manager", "program": "ros2_control_node",
            "renames": [], "source": source, "settings": [{"file": one, "source": source} for one in loaded]}
    facts = {"facts": given + joints(ARM), "launch_nodes": [node], "packages": [], "inputs": [], "unclear": []} | more
    return facts, [match(DRIVES, "L1") | {"interface": [given[0]["id"]]}, match(MOVES, "L1") | {"interface": [given[2]["id"]]}]


@pytest.mark.parametrize("loaded, more, expected", [
    (["config/arm.yaml"], {"picked": True}, "fixed_arm"),
    (["config/arm.yaml", "config/wheels.yaml"], {"picked": True}, "wheeled_base_with_arm"),
    (["config/arm.yaml"], {}, "wheeled_base_with_arm"),
    ([], {"picked": True}, "wheeled_base_with_arm"),
], ids=["the picked robot has no wheels", "it has both", "nobody has picked one", "it loads neither"])
def test_settings_that_the_picked_robot_does_not_load_are_no_part_of_it(loaded, more, expected):
    facts, found = two_robots(*loaded, **more)
    facts["facts"] += joints(*WHEELS) if expected != "fixed_arm" else []
    assert body.kind(facts, {}, found) == (expected, None)


@pytest.mark.parametrize("loaded, why", [
    (["config/wheels.yaml"], "it drives, and it has joints one after another as an arm has"),
    ([], "no base and no arm that Hive knows"),
])
def test_an_arm_that_hive_does_not_know_drives_only_when_the_picked_robot_loads_it(loaded, why):
    """xarm_ros2: the driver of the arm is not known, and a demo in the same code puts the arm on a base."""
    facts, [drives, _] = two_robots(*loaded, picked=True)
    facts["facts"] += joints(*WHEELS)
    found, said = body.kind(facts, {}, [drives])
    assert found is None and why in said


@pytest.mark.parametrize("model, loaded, shown, expected", [
    ("expanded1", [], [ARM], "fixed_arm"),
    ("code1", [], [ARM], None),
    ("expanded1", ["config/other.yaml"], [ARM], None),
    ("expanded1", [], [ARM, *WHEELS], None),
], ids=["another body in the same code", "nobody knows if this is the whole model", "a program loads it", "the model has wheels"])
def test_the_model_that_is_started_shows_whether_an_arm_has_wheels(model, loaded, shown, expected):
    """openarm_description has settings for an arm on a mobile platform beside those of the arm alone."""
    facts, [_, moves] = two_robots("config/arm.yaml", *loaded, picked=True, inputs=[{"id": "code1"}, {"id": "expanded1", "recipe": {}}])
    facts["facts"] = [one for one in facts["facts"] if one["kind"] == "parameter" and "wheels" not in one["sources"][0]["file"]]
    facts["facts"].append(setting("joints.joint2.name", "front_left_wheel_joint", "config/other.yaml"))
    facts["facts"] += [one | {"sources": [one["sources"][0] | {"input": model}]} for one in joints(*shown)]
    assert body.kind(facts, {}, [moves])[0] == expected


def arm_beside_wheels(file: str = "base/config/wheels.yaml", starts: dict | None = None, gaps=()) -> tuple:
    """The model that a picked setup starts shows only an arm, and no launch file loads `file`, the settings of a base."""
    def package(name, *depends):
        return {"name": name, "depends": [{"name": one} for one in depends], "programs": [],
                "source": {"kind": "code_line", "input": "code1", "file": f"{name}/package.xml"}}

    facts, [_, moves] = two_robots("config/arm.yaml", picked=True, inputs=[{"id": "code1"}, {"id": "expanded1", "recipe": {}}],
                                   packages=[package("base"), package("needs_base", "base"), package("other")], gaps=list(gaps))
    facts["facts"] = [one for one in facts["facts"] if "wheels" not in one["sources"][0]["file"]]
    facts["facts"] = [one | {"sources": [one["sources"][0] | {"input": "expanded1"}]} if one["kind"] == "joint" else one
                      for one in facts["facts"]] + [setting("wheel_radius", 0.1, file)]
    node = facts["launch_nodes"][0]
    if starts:
        facts["launch_nodes"].append(node | {"id": "robot.more", "program": "x", "settings": []} | starts)
        for one in facts["launch_nodes"][1]["settings"]:
            one["source"] = node["source"]
    return body.kind(facts, {}, [moves])


@pytest.mark.parametrize("starts", [
    {"package": "base"},
    {"package": "base", "hangs_on": ["if_base.parameter"]},
    {"package": "needs_base"},
    {"package": ""},
    {"package": "other", "arguments": ["--config=/tmp/robot/share/base/config/wheels.yaml"]},
    {"package": "other", "arguments": ["--config=wheels.yaml"]},
    {"package": "rclcpp_components", "settings": [{"name": "config_dir", "value": "/tmp/robot/share/base/config/"}]},
    {"package": "other", "settings": [{"file": "/home/robot/base/config/wheels.yaml"}]},
], ids=["its package", "its package on a condition", "a package that needs it", "a program without a package", "the file behind =",
        "only its name behind =", "its folder", "a path that is not in the code"])
def test_settings_of_wheels_count_while_a_started_program_may_read_them(starts):
    """The program opens the file itself, so no launch file shows it: an arm on a base is no fixed arm."""
    found, said = arm_beside_wheels(starts=starts)
    assert found is None and "the parameter wheel_radius speaks of wheels, but nothing known drives them" in said


@pytest.mark.parametrize("starts", [
    None, {"package": "other"}, {"package": "robot_state_publisher", "arguments": ["base", "/base"]},
    {"package": "controller_manager", "settings": [{"file": "config/arm.yaml"}]},
], ids=["nothing more", "a program that has nothing to do with it", "a word that is no file", "another file"])
def test_settings_of_wheels_that_nothing_started_can_read_are_of_another_robot(starts):
    assert arm_beside_wheels(starts=starts) == ("fixed_arm", None)


def test_settings_in_no_package_count_while_a_program_runs_that_is_not_released():
    assert arm_beside_wheels("config/wheels.yaml", {"package": "other"})[0] is None
    assert arm_beside_wheels("config/wheels.yaml", {"package": "robot_state_publisher"}) == ("fixed_arm", None)


@pytest.mark.parametrize("result, expected", [
    ({"processes": [{"command": ["ros2", "run", "base", "x"]}]}, None),
    ({"processes": [{"command": ["rm", "/tmp/a.rviz; /home/robot/start_base.sh"]}]}, None),
    ({"not_followed": ["what a function for on_exit gives"]}, None),
    ({"nodes": 1}, None),
    ({}, "fixed_arm"),
    ({"processes": [{"command": ["rm", "/tmp/a.rviz"]}], "not_followed": ["EmitEvent"]}, "fixed_arm"),
])
def test_settings_of_wheels_count_while_something_starts_that_nobody_read(tmp_path, monkeypatch, result, expected):
    """doosan-robot2 removes a file of rviz, and xarm_ros2 sends itself an event: neither starts a base."""
    monkeypatch.setattr(hive_models.clean_copy, "scan", lambda program, folder: [])
    files = {"result.json": (json.dumps(RESULT | result, indent=1) + "\n").encode()}
    assert arm_beside_wheels(gaps=run(tmp_path, [job("launch", files)])["gaps"])[0] == expected


def test_settings_of_wheels_count_while_the_picked_launch_file_did_not_open(tmp_path, monkeypatch):
    monkeypatch.setattr(hive_models.clean_copy, "scan", lambda program, folder: [])
    assert arm_beside_wheels(gaps=run(tmp_path, [job("launch", {}, "The sandbox did not start.")])["gaps"])[0] is None
    other = {"id": "code1.process1", "text": "base/launch/base.launch.py starts a program that was not read: ros2 run base x"}
    assert arm_beside_wheels(gaps=[other])[0] == "fixed_arm"  # acel_robot: a launch file that the picked setup does not start


@pytest.mark.parametrize("shown", [joints(*WHEELS, ARM), []])
def test_settings_that_load_on_a_condition_keep_their_signs(shown):
    """Nobody has settled if the arm is there, so the robot is not one without an arm."""
    facts, found = two_robots("config/wheels.yaml", picked=True)
    arm = facts["launch_nodes"][0] | {"id": "robot.arm", "hangs_on": ["if_arm.parameter"]}
    arm["settings"] = [arm["settings"][0] | {"file": "config/arm.yaml"}]
    facts["launch_nodes"].append(arm)
    facts["facts"] = [one for one in facts["facts"] if one["kind"] != "joint"] + shown
    assert body.kind(facts, {}, found)[0] == "wheeled_base_with_arm"


def test_an_arm_with_settings_for_a_simulator_too_is_still_there():
    """turtlebot3_manipulation: one controller stands in two files, and the setup for the real robot loads one of them. As
    long as nobody has said which ROS 2 runs, the match names both."""
    facts, found = two_robots("config/arm.yaml", "config/wheels.yaml", picked=True)
    arm = next(one for one in found if one["role"] == MOVES)
    sources = {one["id"]: one for one in facts["facts"]}
    other = sources[arm["interface"][0]]
    facts["facts"].append(other | {"id": "arm_of_the_simulator", "sources": [other["sources"][0] | {"file": "config/simulator.yaml"}]})
    arm["interface"] = ["arm_of_the_simulator", *arm["interface"]]
    facts["facts"] += joints(*WHEELS)
    assert body.kind(facts, {}, found) == ("wheeled_base_with_arm", None)


def test_the_fingers_of_a_hand_are_one_arm():
    """Three rows of nine joints, and all of them begin with the joints of the arm. Legs begin on the body."""
    arm = joints("j1 j2 j3 j4 j5 j6")
    hand = [one | ({"parent": "j6_part"} if one["parent"] == "body" else {}) for one in joints("a1 a2 a3", "b1 b2 b3", "c1 c2 c3")]
    assert kind(arm + hand, MOVES) == ("fixed_arm", None)
    assert kind(joints(*WHEELS) + arm + hand, DRIVES, MOVES) == ("wheeled_base_with_arm", None)


def test_a_fact_that_is_not_sure_is_no_sign():
    wheels = [one | {"status": "unclear"} for one in joints(*WHEELS)]
    assert kind(wheels, (DRIVES, "L1"))[0] is None


def test_a_ring_of_joints_ends():
    """The files of a stranger decide how the joints hang together."""
    ring = [fact("joint", "a", joint_type="revolute", parent="two", child="one"),
            fact("joint", "b", joint_type="revolute", parent="one", child="two")]
    assert kind(joints(*WHEELS) + ring, DRIVES) == ("wheeled_base", None)


def test_a_very_long_row_of_joints_is_read_in_no_time():
    start = time.perf_counter()
    assert kind(joints(*WHEELS, " ".join(f"a{number}" for number in range(5000))), DRIVES)[0] is None
    assert time.perf_counter() - start < 5


@pytest.mark.parametrize("facts, named, words", [
    ([], "wheeled_base", "shows wheels. "), ([], "fixed_arm", "shows the joints of an arm. "),
    ([], "wheeled_base_with_arm", "shows wheels or the joints of an arm. "),
])
def test_a_kind_that_no_file_shows_is_said_to_a_person(facts, named, words):
    gap, = body.not_seen({"facts": facts}, named)
    assert words in gap["text"] and (gap["blocks"], gap["closed_by"]) == ("all_motion", "person")
    assert pages.errors(gap, "hive.gap/v1") == []


@pytest.mark.parametrize("facts, named", [(joints(*WHEELS), "wheeled_base"), (joints(ARM), "fixed_arm"), ([], "multirotor"),
                                          (joints(*WHEELS, ARM), "wheeled_base_with_arm")])
def test_a_kind_that_the_files_show_needs_no_word(facts, named):
    assert body.not_seen({"facts": facts}, named) == []


def package(files: dict[str, str], tmp_path, monkeypatch) -> dict:
    return built(files, tmp_path, monkeypatch)[0]


def built(files: dict[str, str], tmp_path, monkeypatch, **said) -> tuple[dict, dict]:
    """The package and the review bundle of a made-up robot, from its files on."""
    monkeypatch.setattr(hive_models.clean_copy, "scan", lambda program, folder: [])

    def fetch(repo, commit, folder):
        for name, text in files.items():
            (Path(folder) / name).parent.mkdir(parents=True, exist_ok=True)
            (Path(folder) / name).write_text(text, encoding="utf-8", newline="\n")

    intake = {"schema": "hive.intake/v1", "robot_id": "rover-01", "by": "Tester", "not_provided": ["urdf"], "inputs": [
        {"kind": "code", "repo": "https://example.org/made-up/own", "commit": "7" * 40, "path": "."}]} | said
    made = compose.compose(order(intake=intake), tmp_path / "work", settings(fetcher=fetch))[0]
    return made.package, made.bundle


NO_TELLING_NAME = BODY.replace("hip", "upper").replace("knee", "lower").replace("thigh", "a").replace("shin", "b")
DRIVER = FILES | {"own/src/own.cpp": LEGS.replace("legs", "marks").replace("\n}", '\n  hit_ = create_publisher<std_msgs::msg::Bool>("bumper", 10);\n}')}
STARTED = DRIVER | {
    "own/launch/own.launch.xml": '<launch>\n  <node pkg="own" exec="own" name="own"/>\n</launch>\n',
    "own/package.xml": "<package><name>own</name><version>1.0.0</version><depend>rclcpp</depend>"
                       "<depend>geometry_msgs</depend><depend>nav_msgs</depend></package>\n"}


@pytest.mark.parametrize("files, why", [
    (STARTED | {"own/urdf/own.urdf": BODY}, "as of a robot that walks"),
    (STARTED | {"own/urdf/own.urdf": NO_TELLING_NAME}, "none of its joints is a wheel"),
    (DRIVER, "nothing in the files shows wheels"),
], ids=["legs", "legs without a telling name", "a driver that nothing starts"])
def test_a_run_ends_without_a_package_when_the_kind_of_body_is_not_shown(files, why, tmp_path, monkeypatch):
    with pytest.raises(compose.NotRead, match=f"kind of body is unknown: .*{why}"):
        package(files, tmp_path, monkeypatch)


def test_a_package_says_when_no_file_shows_the_body(tmp_path, monkeypatch):
    made = package(STARTED, tmp_path, monkeypatch)
    assert made["body"] == "wheeled_base"
    gap, = [one for one in made["gaps"] if one["id"] == "body.not_seen"]
    assert "nothing in the files shows wheels" in gap["text"]


def body_file(joint: str, kind: str) -> dict[str, str]:
    return {"own/urdf/own.urdf": f"""<robot name="own"><link name="base_link"/><link name="part"/>
<joint name="{joint}" type="{kind}"><parent link="base_link"/><child link="part"/></joint></robot>"""}


def test_what_the_gap_asks_for_settles_it(tmp_path, monkeypatch):
    """A gap may only ask for something that a person can hand in today."""
    gap, = body.not_seen({"facts": []}, "wheeled_base")
    assert "body file (URDF)" in gap["text"]
    made = package(STARTED | body_file("left_wheel", "continuous"), tmp_path, monkeypatch)
    assert made["body"] == "wheeled_base" and "body.not_seen" not in {one["id"] for one in made["gaps"]}


def test_a_robot_on_tracks_is_told_that_a_person_can_name_its_kind(tmp_path, monkeypatch):
    made = package(STARTED | body_file("left_track", "fixed"), tmp_path, monkeypatch)
    gap, = [one for one in made["gaps"] if one["id"] == "body.not_seen"]
    assert "on tracks" in gap["text"] and "the intake (body)" in gap["text"]


@pytest.mark.parametrize("track", ["fixed", "continuous"])
def test_the_word_of_a_person_settles_the_kind_of_a_base_on_tracks(track, tmp_path, monkeypatch):
    made, bundle = built(STARTED | body_file("left_track", track), tmp_path, monkeypatch, body="wheeled_base")
    assert made["body"] == "wheeled_base" and "body.not_seen" not in {one["id"] for one in made["gaps"]}
    assert [one["says"] for one in bundle["warnings"] if "kind of body" in one["says"]] == [
        "The kind of body, wheeled_base, is the word of a person (Tester) in the intake. Nothing in the files shows wheels."]


@pytest.mark.parametrize("facts, named, against", [
    ([fact("service", "gait/stand_up")], "wheeled_base",
     " But the service gait/stand_up has the word gait, as of a robot that walks."),
    ([fact("service", "gait/stand_up"), *joints(*WHEELS)], "wheeled_base", None),  # the wheels are shown, so nobody had to say it
    ([fact("topic", "target/drone_pose")], "fixed_arm",
     " But the topic target/drone_pose has the word drone, as of a robot that flies."),
    ([fact("topic", "scan")], "wheeled_base", ""),
])
def test_the_review_names_the_word_that_speaks_against_a_person(facts, named, against):
    """A name alone stops nothing once a person has spoken: it can be about a drone that the robot follows. But they see it."""
    said = body.on_a_word({"facts": facts}, {"body": named, "by": "Tester"}, named)
    assert said == {} if against is None else said["compose.body"].endswith(f"{'the joints of an arm' if named == 'fixed_arm' else 'wheels'}.{against}")


def test_wheels_that_only_a_setting_shows_do_not_silence_the_word_that_speaks_against_them():
    """Without the word of the person this run stops at the gait."""
    facts = {"facts": [fact("service", "gait/stand_up"), fact("parameter", 0.05, name="wheel_radius"),
                       fact("parameter", 0.3, name="wheel_separation")]}
    said = body.on_a_word(facts, {"body": "wheeled_base", "by": "Tester"}, "wheeled_base")
    assert said["compose.body"] == ("The kind of body, wheeled_base, is the word of a person (Tester) in the intake. "
                                    "But the service gait/stand_up has the word gait, as of a robot that walks.")


def test_a_kind_that_the_files_show_as_well_needs_no_warning(tmp_path, monkeypatch):
    made, bundle = built(STARTED | body_file("left_wheel", "continuous"), tmp_path, monkeypatch, body="wheeled_base")
    assert made["body"] == "wheeled_base" and not [one for one in bundle["warnings"] if "kind of body" in one["says"]]


@pytest.mark.parametrize("facts, roles, said", [
    ([], ("base.velocity_command",), "wheeled_base"),
    (joints("track_left", "track_right"), ("base.velocity_command",), "wheeled_base"),
    (joints(ARM), ("arm.trajectory_action",), "wheeled_base_with_arm"),  # an arm on tracks
    (joints(*WHEELS, ARM), ("base.velocity_command",), "wheeled_base_with_arm"),  # an arm that Hive cannot command
    (joints(*WHEELS), (), "wheeled_base"),  # wheels that Hive cannot command
    ([fact("link", "hull_link"), fact("joint", "track", joint_type="fixed", parent="hull_link", child="track_link")],
     ("base.velocity_command",), "wheeled_base"),
], ids=["no file", "tracks that turn", "arm on tracks", "unknown arm", "unknown drive", "a hull on tracks"])
def test_the_word_of_a_person_settles_what_the_files_leave_open(facts, roles, said):
    assert kind(facts, *roles)[0] != said or body.not_seen({"facts": facts}, said)
    assert kind(facts, *roles, intake={"body": said}) == (said, None)


@pytest.mark.parametrize("facts, roles, said, why", [
    (joints(*WHEELS), ("base.velocity_command",), "fixed_arm", "something takes a speed for the whole robot"),
    (joints(ARM), ("arm.trajectory_action",), "wheeled_base", "a program moves the joints of an arm"),
    (joints(*WHEELS, ARM), ("base.velocity_command", "arm.trajectory_action"), "fixed_arm", "takes a speed"),
    (joints(*WHEELS, ARM), ("base.velocity_command",), "wheeled_base", "joints one after another as an arm has"),
    (joints(*WHEELS, ARM), ("arm.trajectory_action",), "fixed_arm", "speaks of wheels"),
    (joints("left_hip", "right_hip"), ("base.velocity_command",), "wheeled_base", "as of a robot that walks"),
    (joints("a b"), ("arm.trajectory_action",), "fixed_arm", "no 3 joints one after another"),
    ([], ("base.velocity_command",), "multirotor", "no firmware was named"),
])
def test_the_word_of_a_person_never_overrules_what_the_files_show(facts, roles, said, why):
    found, text = kind(facts, *roles, intake={"body": said})
    assert found is None and why in text and f"a person said {said}" in text


def test_a_firmware_and_another_kind_of_body_do_not_agree():
    found, text = kind([], intake={"firmware": {"airframe": "4001", "build_target": "px4_fmu-v6x_default", "version": "1.18.0"},
                                   "body": "wheeled_base"})
    assert found is None and "a person said wheeled_base" in text


@pytest.mark.parametrize("name", ["hull_link", "table_leg_front_left", "drone_landing_pad_link", "ankle_guard"])
def test_a_part_that_does_not_move_does_not_turn_a_robot_with_wheels_away(name):
    """Many robots on tracks call their body a hull. A robot that walks has legs that move."""
    part = [fact("link", name), fact("joint", f"{name}_joint", joint_type="fixed", parent="body", child=name)]
    carries = [fact("link", name), fact("joint", "mast", joint_type="fixed", parent=name, child="body")]
    assert kind(joints(*WHEELS) + carries, DRIVES)[0] == "wheeled_base"
    assert kind(joints(*WHEELS) + part, DRIVES)[0] == "wheeled_base"
    assert kind(joints(*WHEELS) + joints(name), DRIVES)[0] is None


def test_the_legs_of_the_table_under_an_arm_are_no_legs_of_a_robot():
    table = [fact("link", "table_leg_front_left"), fact("joint", "table_leg_joint", joint_type="fixed", parent="table", child="table_leg_front_left")]
    assert kind(joints(ARM) + table, MOVES)[0] == "fixed_arm"
    assert kind(joints(ARM) + [fact("link", "rotor_1_link")], MOVES)[0] is None, "the arm hangs on a drone"


@pytest.mark.parametrize("names", [
    "left_wheel right_wheel left_flap", "main_gear_wheel prop_joint", "landing_gear_left_wheel landing_gear_right_wheel",
    "wheel_reaction_1 wheel_reaction_2", "flywheel_joint", "filter_wheel_joint", "color_wheel", "encoder_wheel", "gripper_wheel"])
def test_a_wheel_that_carries_no_robot_makes_no_wheeled_base(names):
    """A plane stands on wheels, a satellite turns with them, and a camera changes its filter with one."""
    named, why = kind([fact("joint", one, joint_type="continuous", parent="body", child=f"{one}_part") for one in names.split()], DRIVES)
    assert named is None and why


def test_an_odd_wheel_beside_those_of_a_drive_turns_no_robot_away():
    assert kind(joints(*WHEELS, "encoder_wheel", "flywheel"), DRIVES) == ("wheeled_base", None)
