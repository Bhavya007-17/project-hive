"""composer.configure: which skills a robot gets, which limits hold, and what stops the rest. All robots are made up."""

import copy
from pathlib import Path
from types import SimpleNamespace

import pytest
from hive_composer import compose, library, shapes
from hive_composer import configure as step
from hive_composer.outputs import gap_report, remote_list
from hive_composer.service import work

import hive_models.clean_copy

from .robots import made_up
from .test_match import heron, source

KNOWN = library.load(drafts=True)
GROUND = ["dock_to", "drive_step", "hold", "map_area", "move_aside", "navigate_to"]
STREAMS = {"odometry": "base", "lidar_2d": "laser_scan", "joint_states": "arm", "color_camera": "camera",
           "depth_camera": "camera"}
FIELDS = {"odometry": ["rate_hz", "frame"], "lidar_2d": ["rate_hz", "frame", "range_min_m", "range_max_m"],
          "joint_states": ["rate_hz"],
          "color_camera": ["rate_hz", "frame", "encoding", "intrinsics_topic", "width_px", "height_px"]}
FIELDS["depth_camera"] = [*FIELDS["color_camera"], "range_min_m", "range_max_m"]


def fact(ident, value, unit=None, status="confirmed", **more):
    kind = ident.rpartition(".")[2]
    return {"id": ident, "kind": kind, "value": value, "status": status, "sources": [source(4, f"{kind}: {value}")]} | (
        {"unit": unit} if unit else {}) | more


def match(role, level="L3", **more):
    return {"role": role, "part": role.partition(".")[0], "level": level, "interface": [], "brick": "x"} | more


def card(kind, status="confirmed", **more):
    return {"id": kind, "kind": kind, "part": f"rover-01/{STREAMS[kind]}", "frame": f"rover_01/{kind}",
            "field_status": [{"fields": FIELDS[kind], "status": status}]} | more


class Rover:
    """A made-up base with a laser scanner. Each test breaks one thing about it."""

    body = "wheeled_base"

    def __init__(self):
        self.facts = {one["id"]: one for one in (
            fact("base.speed_limit", 0.4, "m/s"), fact("base.turn_rate_limit", 1.0, "rad/s"),
            fact("base.command_timeout", 0.5, "s"))}
        self.matches = {one["role"]: one for one in map(match, (
            "base.velocity_command", "base.odometry", "sensor.laser_scan"))}
        self.cards = [card("odometry"), card("lidar_2d")]
        self.raw = {"facts": [], "unclear": [], "launch_nodes": [], "packages": [], "inputs": []}
        self.gaps, self.margins, self.may_command, self.library = [], (), True, KNOWN

    def made(self):
        done = step.configure(
            self.raw, {"matches": list(self.matches.values())},
            {"robot_id": "rover-01", "body": self.body, "facts": list(self.facts.values())}, self.library, self.cards,
            {"may_command": self.may_command}, self.gaps, self.margins)
        for one in done["parts"]:
            assert one["what"] and one["frame"].startswith("rover_01/")
        for one in done["skills"]:  # the rule that the whole package stands on: blocked exactly when a gap says so
            stopped = [gap for gap in done["gaps"] if gap["blocks"] != "nothing" and gap_report.stops(gap, one)]
            assert (one["state"] == "blocked") == bool(stopped)
            assert set(one["limits"]) <= {row["id"] for row in done["limits"]}
        return done


class Arm(Rover):
    body = "fixed_arm"

    def __init__(self):
        super().__init__()
        self.raw = heron()
        for one, parent in (("shoulder", "world"), ("elbow", "upper")):
            joint = next(row for row in self.raw["facts"] if row["id"] == f"{one}.joint")
            joint |= {"parent": parent, "child": {"shoulder": "upper", "elbow": "fore"}[one]}
        self.facts = {one["id"]: one for one in (
            fact("arm.shoulder.joint", "shoulder"), fact("arm.elbow.joint", "elbow"),
            fact("arm.shoulder.velocity_limit", 3.0, "rad/s"), fact("arm.elbow.velocity_limit", 2.0, "rad/s"),
            fact("arm.shoulder.position_limit", [-1.5, 1.5], "rad"),
            fact("arm.elbow.position_limit", [-1.0, 2.0], "rad"))}
        self.matches = {one["role"]: one for one in (
            match("arm.trajectory_action", interface=["arm_controller_type.parameter"]), match("arm.joint_state"))}
        self.cards = [card("joint_states")]


def with_camera():
    robot = Rover()
    robot.matches |= {one: match(one) for one in ("sensor.color_image", "sensor.camera_info")}
    robot.cards.append(card("color_camera"))
    return robot


def granted(done):
    return sorted(one["skill"] for one in done["skills"] if one["state"] == "granted_pending_test")


def of(done, what, ident):
    return next((one for one in done[what] if one.get("id", one.get("skill")) == ident), None)


def stopping(done, skill):
    return {gap["id"] for gap in done["gaps"] if skill in gap.get("skills", [])}


# What a complete robot gets

def test_a_complete_base_gets_the_skills_that_its_parts_carry():
    done = Rover().made()
    assert granted(done) == ["drive_step", "hold", "map_area", "move_aside", "navigate_to"]
    assert stopping(done, "dock_to") == {"missing.deck"}  # the files show no deck to dock to
    assert [one["id"] for one in done["parts"]] == ["rover-01/base", "rover-01/laser_scan"]


def test_the_own_limit_holds_for_every_command_and_the_margin_only_for_its_skills():
    done = Rover().made()
    own, creep = of(done, "limits", "base.speed"), of(done, "limits", "creep.speed")
    assert own["max"] == 0.4 and "skills" not in own and own["source"]["kind"] == "param_file"
    assert creep["max"] == 0.1 and creep["skills"] == ["drive_step", "map_area", "move_aside", "navigate_to"]  # docking is slower
    assert creep["source"]["kind"] == "safety_margin" and creep["status"] == "unconfirmed"
    assert "draft" in creep["source"]["stated_by"] and "creep-base" in creep["source"]["reason"]
    assert of(done, "skills", "drive_step")["limits"] == [
        "base.speed", "creep.speed", "base.turn_rate", "creep.turn_rate", "drive_step.step_time",
        "drive_step.step_distance", "drive_step.step_angle", "shared.clearance"]
    assert shapes.bound(done["limits"], "base", "speed") == 0.4
    assert shapes.bound(done["limits"], "base", "speed", "navigate_to") == 0.1
    assert shapes.bound(done["limits"], "base", "step_time", "navigate_to") is None


def test_a_robot_that_is_slower_than_the_margin_keeps_its_own_limit():
    robot = Rover()
    robot.facts["base.speed_limit"]["value"] = 0.08
    done = robot.made()
    creep = of(done, "limits", "creep.speed")
    assert (creep["max"], creep["source"]["kind"], creep["status"]) == (0.08, "param_file", "confirmed")
    speed = of(done, "skills", "drive_step")["params"]["properties"]["speed_mps"]
    assert (speed["minimum"], speed["maximum"]) == (-0.08, 0.08)


def test_the_card_carries_the_robot_and_what_the_agent_may_choose():
    drive = of(Rover().made(), "skills", "drive_step")
    assert drive["after"][0]["args"] == ["rover-01"]
    assert drive["params"]["properties"]["time_s"]["maximum"] == 2
    assert (drive["needs_streams"], drive["proof_streams"]) == (["odometry", "lidar_2d"], ["odometry"])
    draft = KNOWN.modules["drive_step"]["card"]["params"]["properties"]["time_s"]
    assert draft["maximum"] == 0  # the module itself stays as it is


def test_an_approved_module_names_the_person_who_stated_its_margins():
    robot = Rover()
    modules = copy.deepcopy(KNOWN.modules)
    for one in modules.values():
        one["approved"] = {"by": "Tester", "at": 5.0}
    robot.library = SimpleNamespace(roles=KNOWN.roles, modules=modules)
    margin = of(robot.made(), "limits", "drive_step.step_time")["source"]
    assert (margin["stated_by"], margin["stated_at"]) == ("Tester", 5.0)


# What stops a skill

@pytest.mark.parametrize("role, stopped", [
    ("base.velocity_command", GROUND), ("base.odometry", GROUND),
    ("sensor.laser_scan", [one for one in GROUND if one != "hold"])])
@pytest.mark.parametrize("level", [None, "L2", "L1", "L0"])
def test_a_role_that_is_not_bound_stops_every_skill_that_needs_it(role, stopped, level):
    robot = Rover()
    if level:
        robot.matches[role]["level"] = level
    else:
        del robot.matches[role]
    done = robot.made()
    assert sorted(skill for skill in GROUND if f"match.{role}" in stopping(done, skill)) == stopped
    assert not set(stopped) & set(granted(done))


def test_an_l2_match_counts_once_a_person_confirmed_it_but_never_as_exact():
    robot = Rover()
    robot.matches["base.odometry"] |= {"level": "L2", "confirmed": {"by": "Tester", "at": 1.0}}
    assert "navigate_to" in granted(robot.made())
    modules = copy.deepcopy(KNOWN.modules)
    modules["navigate_to"]["roles"][1]["min_level"] = "L4"
    robot.library = SimpleNamespace(roles=KNOWN.roles, modules=modules)
    assert "navigate_to" not in granted(robot.made())


def test_the_gap_that_the_match_step_made_names_the_skills_and_gets_no_twin():
    robot = Rover()
    del robot.matches["sensor.laser_scan"]
    robot.gaps = [{"id": "match.sensor.laser_scan", "kind": "missing_role", "about": "sensor.laser_scan",
                   "blocks": "nothing", "text": "Nothing publishes a scan.", "closed_by": "person"}]
    done = robot.made()
    about = [one for one in done["gaps"] if one["about"] == "sensor.laser_scan"]
    assert len(about) == 1 and about[0]["text"] == "Nothing publishes a scan."
    assert about[0]["skills"] == [one for one in GROUND if one != "hold"]
    assert robot.gaps[0]["blocks"] == "nothing"  # what was handed in stays as it is


def test_a_missing_time_out_stops_every_skill_that_works_with_it():
    robot = Rover()
    del robot.facts["base.command_timeout"]
    done = robot.made()
    assert not granted(done) and "missing.base.command_timeout" in stopping(done, "drive_step")


# A speed that the code does not limit: Hive's creep speed, when nothing at the driver looks like a limit that was not read

CREEP = {"base.speed_limit": ("base.speed", 0.1), "base.turn_rate_limit": ("base.turn_rate", 0.3)}
COMPLETE = [one for one in GROUND if one != "dock_to"]  # this base has no camera


def without_limit(limit, *settings, unclear=(), **node):
    """A base whose driver names no such limit, as the description hands it over, and what else stands in the code. `node`
    is what the launch file gives to the driver."""
    robot = Rover()
    del robot.facts[limit]
    robot.gaps = [{"id": f"missing.{limit}", "kind": "missing_role", "about": limit, "blocks": "nothing",
                   "closed_by": "person", "text": "The code does not say it where own-driver has it."}]
    robot.matches["base.velocity_command"]["interface"] = ["cmd_vel.topic"]
    topic = {"id": "cmd_vel.topic", "kind": "topic", "value": "cmd_vel", "package": "driver", "sources": [line(3)]}
    started = {"id": "driver", "what": "node", "package": "driver", "program": "driver", "name": "driver", "settings": [],
               "renames": [], "source": line(6, LAUNCH)} | node
    robot.raw |= {"facts": [topic, *(setting(*one) for one in settings)], "unclear": list(unclear), "launch_nodes": [started]}
    return robot


LAUNCH = "bringup/launch/driver.launch.py"


def line(number, file="driver/driver.py", kind="code_line"):
    return source(number, "x", file, kind)


def setting(name, value, at=None, **more):
    return {"id": f"{name}.parameter", "kind": "parameter", "name": name, "value": value, "package": "driver",
            "status": "confirmed", "sources": [at or line(12)]} | more


def about(done, name):
    return [one for one in done["gaps"] if one["about"] == name]


def no_number(done, limit, *words):
    """No cap, no motion, and one gap that says what was found and where."""
    (gap,) = [one for one in about(done, limit) if one["blocks"] == "skills"]
    return (of(done, "limits", CREEP[limit][0]) is None and not set(COMPLETE) - {"hold"} & set(granted(done))
            and "sets no number" in gap["text"] and all(word in gap["text"] for word in words))


@pytest.mark.parametrize("name", CREEP)
def test_a_speed_that_nobody_limits_is_kept_to_creep_speed(name):
    done = without_limit(name).made()
    ident, number = CREEP[name]
    row, (gap,) = of(done, "limits", ident), about(done, name)
    assert granted(done) == COMPLETE
    assert row["max"] == number and "skills" not in row and row["status"] == "unconfirmed" and not row["calibrated"]
    assert row["source"]["kind"] == "safety_margin" and row["source"]["stated_by"] == remote_list.NOTES
    assert "Hive's creep speed" in row["source"]["reason"] and "no value of the robot" in row["source"]["reason"]
    assert gap["text"].startswith("Hive found no limit that it can read") and "creep" in gap["text"] and "skills" not in gap
    # the test of the first motion drives at this speed, so it can never tell a higher one
    assert (gap["kind"], gap["closed_by"]) == ("calibration_required", "person") and "has to name" in gap["text"]
    assert "until a live test" not in f"{gap['text']} {row['source']['reason']}".lower()


def test_a_margin_below_the_creep_speed_wins_over_it():
    robot = without_limit("base.speed_limit")
    robot.margins = (margin("base.speed", 0.05),)
    done = robot.made()
    assert of(done, "limits", "base.speed")["max"] == 0.05
    assert of(done, "skills", "drive_step")["params"]["properties"]["speed_mps"]["maximum"] == 0.05


@pytest.mark.parametrize("name", CREEP)
@pytest.mark.parametrize("body, role", [("multirotor", None), ("wheeled_base", "base.velocity_command")])
def test_a_drone_and_a_base_whose_driver_nobody_knows_get_no_creep_speed(name, body, role):
    robot = without_limit(name, ("max_speed", 0.05), ("max_yaw_speed", 0.05))
    robot.body = body
    robot.matches.pop(role, None)
    done = robot.made()
    assert of(done, "limits", CREEP[name][0]) is None
    assert all(gap["kind"] == "missing_role" and "creep" not in gap["text"] for gap in about(done, name))


@pytest.mark.parametrize("limit", CREEP)
@pytest.mark.parametrize("name, value", [
    ("max_speed", 0.05), ("maxLinearVel", [0.05, 0.05]), ("max_speed_cm_s", 5), ("max_ang_speed", 0.2), ("w_max", 0.2),
    ("linear_limit", 0.05), ("vmax", 0.05), ("top_speed", 0.05), ("speed_cap", 0.05), ("max_rpm", 10), ("max_pwm", 40),
    ("max_throttle", 0.1), ("wmax", 0.1), ("max_x", 0.05), ("clamp_speed", 0.05), ("max_yaw_rate", 10), ("turn_rate", 0.1),
    ("governor", 0.05), ("crawl", "1/20"), ("max_ticks_per_rev", 9), ("max_hz", 2), ("max_speed", 50), ("max_speed", 0.0),
    ("max_speed", "0.05 m/s"), ("max_speed", "slow"), ("speed_limit", "0,05"), ("rated_rpm", 9), ("acceptable_speed", 0.05), ("portion", 0.1),
    ("limits", "[0.05, 0.0, 0.2]")])
def test_a_number_of_the_driver_that_nobody_read_leaves_no_number(limit, name, value):
    assert no_number(without_limit(limit, (name, value)).made(), limit, name, "driver/driver.py", "line 12")


@pytest.mark.parametrize("name", ["max_speed", "MAX_SPEED", "governor"])
def test_a_setting_whose_value_nobody_can_read_leaves_no_number_either(name):
    open_one = {"id": "b.parameter", "name": name, "package": "driver", "type": "text", "why": "launch_argument", "source": line(7)}
    done = without_limit("base.speed_limit", unclear=[open_one]).made()
    assert no_number(done, "base.speed_limit", name, "driver/driver.py", "line 7")


def test_a_program_outside_of_every_package_counts_its_own_settings_only():
    """The facts leave the package of such a program out, and an open value names it `no_package`."""
    open_one = {"id": "b.parameter", "name": "governor", "package": "no_package", "type": "text", "why": "other", "source": line(7)}
    robot = without_limit("base.speed_limit", unclear=[open_one])
    assert granted(robot.made()) == COMPLETE  # the driver stands in a package here
    del robot.raw["facts"][0]["package"]
    assert no_number(robot.made(), "base.speed_limit", "governor", "line 7")


@pytest.mark.parametrize("given, words", [
    ({"settings": [{"name": "governor", "value": 0.05, "source": line(8, LAUNCH)}]}, ["governor", "line 8"]),
    ({"settings": [{"name": "max_speed", "source": line(8, LAUNCH)}]}, ["max_speed", "line 8"]),
    ({"settings": [{"source": line(9, LAUNCH)}]}, ["parameter file", "line 9"]),
    ({"settings": [{"file": "/etc/driver.yaml", "source": line(9, LAUNCH)}]}, ["parameter file", "line 9"]),
    ({"arguments": ["--max-speed", "0.05"]}, ["--max-speed", "line 6"]),
    ({"arguments": ["--ros-args", "--log-level", "info", "--", "cruise=0.05"]}, ["cruise=0.05", "line 6"])])
def test_what_the_launch_file_gives_to_the_driver_counts_too(given, words):
    done = without_limit("base.speed_limit", **given).made()
    assert no_number(done, "base.speed_limit", LAUNCH, *words)


@pytest.mark.parametrize("name, key, counts", [
    ("driver", "driver", True), ("driver", "/**", True), ("{name}", "driver", True), ("driver", "planner", False)])
def test_a_parameter_file_of_another_package_counts_for_the_driver_that_gets_it(name, key, counts):
    file = line(4, "bringup/config/all.yaml", "param_file")
    robot = without_limit("base.speed_limit", name=name, settings=[{"file": "config/all.yaml", "source": line(8, LAUNCH)}])
    robot.raw["facts"].append(setting("governor", 0.05, file, package="bringup", node=key))
    done = robot.made()
    assert no_number(done, "base.speed_limit", "governor", "all.yaml") if counts else granted(done) == COMPLETE


@pytest.mark.parametrize("name, joint_type, counts", [
    ("left_wheel_joint", "continuous", True), ("left_drive", "continuous", True), ("wheel_fl", "revolute", True),
    ("camera_pan", "revolute", False)])
def test_a_limit_of_a_wheel_joint_leaves_no_number(name, joint_type, counts):
    robot = without_limit("base.speed_limit")
    at = line(20, "rover/rover.urdf")
    robot.raw["facts"] += [
        {"id": "a.joint", "kind": "joint", "value": name, "joint_type": joint_type, "sources": [at]},
        {"id": "a.velocity_limit", "kind": "velocity_limit", "value": 1.0, "unit": "rad/s", "of": "a.joint", "sources": [at]}]
    done = robot.made()
    assert no_number(done, "base.speed_limit", name, "rover.urdf") if counts else granted(done) == COMPLETE


@pytest.mark.parametrize("name, joint_type, steers", [
    ("front_left_steering_joint", "revolute", True), ("fr_steer", "continuous", True), ("steering_column_joint", "fixed", False),
    ("front_left_wheel_joint", "continuous", False)])
def test_a_base_that_steers_its_wheels_gets_no_turn_rate_of_hive(name, joint_type, steers):
    """A car cannot turn on the spot, and how fast it turns hangs on how fast it drives."""
    robot = without_limit("base.turn_rate_limit")
    robot.raw["facts"].append({"id": "a.joint", "kind": "joint", "value": name, "joint_type": joint_type,
                               "sources": [line(20, "rover/rover.urdf")]})
    done = robot.made()
    if not steers:
        assert granted(done) == COMPLETE and of(done, "limits", "base.turn_rate")["max"] == 0.3
        return
    assert of(done, "limits", "base.turn_rate") is None and "drive_step" not in granted(done)
    (gap,) = [one for one in about(done, "base.turn_rate_limit") if one["blocks"] == "skills"]
    assert name in gap["text"] and "on the spot" in gap["text"]
    robot = without_limit("base.speed_limit")
    robot.raw["facts"].append({"id": "a.joint", "kind": "joint", "value": name, "joint_type": joint_type, "sources": [line(20)]})
    assert of(robot.made(), "limits", "base.speed")["max"] == 0.1  # it can still drive slowly


@pytest.mark.parametrize("name, value", [
    ("control_rate", 50), ("publishRate", 20.0), ("odom_hz", 100.0), ("wheel_diameter", 0.048), ("wheelbase", 0.3),
    ("track_width", 0.2), ("pulses_per_revolution", 400.0), ("port_name", "can0"), ("baud_rate", 38400), ("left_pin", 12),
    ("odom_frame", "odom2"), ("cmd_vel_topic", "cmd_vel_2"), ("cmd_vel_timeout_sec", 0.5), ("max_acceleration", 0.05),
    ("angular_velocity_tolerance", 0.05), ("has_velocity_limits", True), ("use_max_speed", False), ("mode", "diff"),
    ("m1_p", 7.2), ("kd", 0.1), ("robot_model", "mk2"), ("accel", 0.05), ("simulation_step", 5)])
def test_a_setting_of_the_driver_that_is_surely_something_else_changes_nothing(name, value):
    done = without_limit("base.speed_limit", (name, value)).made()
    assert granted(done) == COMPLETE and of(done, "limits", "base.speed")["max"] == 0.1


def test_a_setting_of_another_package_changes_nothing():
    robot = without_limit("base.speed_limit")
    robot.raw["facts"].append(setting("FollowPath.max_vel_x", 0.05, package="navigation"))
    robot.raw["unclear"].append({"id": "b", "name": "max_speed", "package": "navigation", "type": "text", "why": "other",
                                 "source": line(1)})
    assert granted(robot.made()) == COMPLETE


def test_a_driver_whose_place_in_the_code_is_not_known_counts_every_setting():
    robot = without_limit("base.speed_limit", ("governor", 0.05, line(12)))
    robot.matches["base.velocity_command"]["interface"] = []
    assert no_number(robot.made(), "base.speed_limit", "governor")


@pytest.mark.parametrize("place", ["reads", "behind"])
def test_a_limit_that_hive_did_read_does_not_count_as_unread(place):
    """The driver limits how fast it drives and not how fast it turns."""
    robot = without_limit("base.turn_rate_limit", ("max_speed", 0.4))
    robot.raw["launch_nodes"][0]["settings"] = [{"name": "max_speed", "value": 0.4, "source": line(8, LAUNCH)}]
    read = {"speed_limit": ["max_speed.parameter"]}
    robot.matches["base.velocity_command"] |= {
        "reads": {"reads": read, "behind": {}}[place], "behind": [{"brick": "y", "interface": ["z"], "reads": read}]}
    assert granted(robot.made()) == COMPLETE
    del robot.facts["base.speed_limit"]  # it was found, and no usable fact came out of it
    assert no_number(robot.made(), "base.turn_rate_limit", "max_speed")


def test_a_setting_without_a_default_that_gets_its_value_elsewhere_is_not_open():
    open_one = {"id": "b.parameter", "name": "mode", "package": "driver", "type": "text", "why": "no_value", "source": line(7)}
    assert granted(without_limit("base.speed_limit", ("mode", "diff"), unclear=[open_one]).made()) == COMPLETE
    assert no_number(without_limit("base.speed_limit", unclear=[open_one]).made(), "base.speed_limit", "mode")


def test_many_settings_that_may_be_a_limit_fit_in_one_gap():
    settings = [(f"some_rather_long_name_of_a_setting_{number}", 1, line(number)) for number in range(1, 40)]
    assert no_number(without_limit("base.speed_limit", *settings).made(), "base.speed_limit", "setting_1", "...")


@pytest.mark.parametrize("value", [0, 0.0, -1.0, float("nan"), float("inf"), True])
@pytest.mark.parametrize("name", ["base.speed_limit", "base.command_timeout"])
def test_a_value_that_holds_nothing_back_grants_nothing(name, value):
    robot = Rover()
    robot.facts[name]["value"] = value
    done = robot.made()
    assert "drive_step" not in granted(done)
    assert name != "base.speed_limit" or not {"base.speed", "creep.speed"} & {one["id"] for one in done["limits"]}


def test_a_conflict_stops_the_skill_and_shows_no_number():
    robot = Rover()
    robot.facts["base.speed_limit"] |= {"value": "0.4 or a launch argument", "status": "conflict"}
    done = robot.made()
    assert not set(GROUND) - {"hold"} & set(granted(done)) and of(done, "limits", "base.speed") is None


def test_a_name_that_nobody_settled_stops_the_skill():
    robot = Rover()
    robot.facts["base.velocity_command.topic"] = fact("base.velocity_command.topic", "/a or /b", status="conflict")
    assert not set(GROUND) & set(granted(robot.made()))


def test_an_unconfirmed_value_counts_only_when_the_skills_own_test_checks_it():
    robot = Rover()
    robot.facts["base.speed_limit"]["status"] = "unconfirmed"
    done = robot.made()
    assert "drive_step" in granted(done) and of(done, "limits", "base.speed")["status"] == "unconfirmed"
    modules = copy.deepcopy(KNOWN.modules)
    modules["drive_step"]["safe_test"]["checks"].remove("base.speed_limit")
    robot.library = SimpleNamespace(roles=KNOWN.roles, modules=modules)
    done = robot.made()
    assert "drive_step" not in granted(done) and stopping(done, "drive_step") == {"unsure.base.speed_limit"}
    assert "navigate_to" in granted(done)


@pytest.mark.parametrize("unit", ["rad/s", "km/h", None])
def test_a_limit_in_another_unit_or_without_one_is_not_used(unit):
    robot = Rover()
    del robot.facts["base.speed_limit"]["unit"]
    robot.facts["base.speed_limit"] |= {"unit": unit} if unit else {}
    done = robot.made()
    assert stopping(done, "drive_step") == {"unit.base.speed_limit"} and of(done, "limits", "base.speed") is None


def test_an_unsafe_setting_stops_all_motion_but_not_the_view():
    robot = with_camera()
    robot.gaps = [{"id": "unsafe.base.command_timeout", "kind": "unsafe_setting", "about": "base.command_timeout",
                   "blocks": "all_motion", "closed_by": "robot_owner", "text": "The command time-out is off."}]
    done = robot.made()
    assert not set(GROUND) - {"hold"} & set(granted(done)) and "give_view" in granted(done)
    assert of(done, "gaps", "unsafe.base.command_timeout") == robot.gaps[0]


def test_a_robot_that_hive_may_only_read_gets_no_skill_that_sends_a_command():
    robot = with_camera()
    robot.may_command = False
    done = robot.made()
    assert granted(done) == ["give_view"] and "configure.may_command" in stopping(done, "hold")


def test_an_outline_that_nobody_measured_is_a_test_and_no_number():
    done = Rover().made()
    gap = of(done, "gaps", "missing.base.footprint")
    assert (gap["kind"], gap["blocks"], gap["closed_by"]) == ("calibration_required", "nothing", "live_test")
    assert "drive_step" in granted(done)


# Streams

def test_a_stream_that_is_not_there_stops_the_skill():
    robot = Rover()
    robot.cards.pop()
    assert "missing.stream.lidar_2d" in stopping(robot.made(), "navigate_to")


def test_a_stream_of_the_same_kind_with_another_message_does_not_count():
    """A heartbeat is a robot_state too, and it does not say whether the drone has landed."""
    robot, heard = Rover(), {"id": "heartbeat", "kind": "robot_state", "mavlink_message": "HEARTBEAT", "part": "rover-01/base",
                             "field_status": []}
    asks = {"kind": "robot_state", "message": "EXTENDED_SYS_STATE", "needs": ["stream_rate"], "proof": True}
    step_of = KNOWN.modules["drive_step"]
    robot.library = SimpleNamespace(roles=KNOWN.roles, modules={"drive_step": step_of | {"streams": [*step_of["streams"], asks]}})
    robot.cards.append(heard)
    assert "missing.stream.extended_sys_state" in stopping(robot.made(), "drive_step")
    robot.cards.append(heard | {"id": "landed", "mavlink_message": "EXTENDED_SYS_STATE"})
    assert of(robot.made(), "skills", "drive_step")["proof_streams"] == ["odometry", "landed"]


def test_what_the_code_does_not_say_about_a_stream_is_read_on_the_robot_and_a_conflict_stops():
    robot = Rover()
    robot.cards[1] = card("lidar_2d", "unconfirmed")
    done = robot.made()
    assert "navigate_to" in granted(done) and "range_min_m" in of(done, "gaps", "live.stream.lidar_2d")["text"]
    robot.cards[1] = card("lidar_2d", "conflict")
    assert stopping(robot.made(), "navigate_to") == {"conflict.stream.lidar_2d"}
    robot.cards[1]["field_status"] = []  # a card that forgot its fields says nothing for sure
    assert of(robot.made(), "gaps", "live.stream.lidar_2d")


def test_a_sensor_without_a_frame_is_no_part():
    robot = Rover()
    del robot.cards[1]["frame"]
    done = robot.made()
    assert [one["id"] for one in done["parts"]] == ["rover-01/base"] and of(done, "gaps", "frame.laser_scan")


# Arms

def test_an_arm_gets_a_share_of_its_slowest_joint_and_the_range_of_each_joint():
    done = Arm().made()
    assert {"arm_step", "move_arm"} <= set(granted(done))
    assert of(done, "limits", "arm.joint_speed")["max"] == 2.0 and of(done, "limits", "creep.joint_speed")["max"] == 0.2
    elbow = of(done, "limits", "arm.elbow.joint_position")
    assert (elbow["min"], elbow["max"], elbow["unit"]) == (-1.0, 2.0, "rad") and "skills" not in elbow
    assert of(done, "limits", "arm.shoulder.joint_position")["max"] == 1.5
    assert of(done, "parts", "rover-01/arm")["what"] == "Moves 2 joints: shoulder, elbow."
    with pytest.raises(ValueError, match="range of its own"):
        shapes.bound(done["limits"], "arm", "joint_position")


@pytest.mark.parametrize("name", ["arm.elbow.velocity_limit", "arm.elbow.position_limit"])
def test_one_joint_without_its_limit_stops_the_arm(name):
    robot = Arm()
    del robot.facts[name]
    done = robot.made()
    assert not {"arm_step", "move_arm"} & set(granted(done)) and f"missing.{name}" in stopping(done, "move_arm")


def test_a_joint_that_turns_without_end_needs_no_range_but_its_speed():
    robot = Arm()
    next(one for one in robot.raw["facts"] if one["id"] == "elbow.joint")["joint_type"] = "continuous"
    del robot.facts["arm.elbow.position_limit"]
    done = robot.made()
    assert "move_arm" in granted(done) and of(done, "limits", "arm.elbow.joint_position") is None
    assert of(done, "limits", "arm.shoulder.joint_position")
    del robot.facts["arm.elbow.velocity_limit"]
    assert "move_arm" not in granted(robot.made())


def test_a_sliding_joint_is_not_counted_in_radians():
    robot = Arm()
    robot.facts["arm.elbow.velocity_limit"]["unit"] = "m/s"
    assert "unit.arm.elbow.velocity_limit" in stopping(robot.made(), "move_arm")


def with_gripper():
    robot = Arm()
    written = {"sources": [source(9, "joint: jaw")], "status": "confirmed"}
    robot.raw["facts"] += [
        {"id": "grip.parameter", "kind": "parameter", "name": "gripper_controller.type", "value": "x"} | written,
        {"id": "jaws.parameter", "kind": "parameter", "name": "joint", "value": "jaw", "node": "gripper_controller"}
        | written,
        {"id": "jaw.joint", "kind": "joint", "value": "jaw", "joint_type": "prismatic", "parent": "fore",
         "child": "finger"} | written]
    robot.facts["gripper.gripper_opening"] = fact("gripper.gripper_opening", [0.056, 0.141], "m")
    robot.matches |= {one: match(one) for one in ("sensor.color_image", "sensor.camera_info", "sensor.depth_image")}
    robot.matches["gripper.command"] = match("gripper.command", interface=["grip.parameter"])
    robot.cards += [card("color_camera"), card("depth_camera")]
    return robot


def test_a_gripper_brings_its_width_and_its_name_into_the_card():
    done = with_gripper().made()
    pick = of(done, "skills", "pick")
    assert not stopping(done, "pick") and {"pick", "place"} <= set(granted(done))
    assert pick["after"][0]["args"] == ["{object}", "rover-01/gripper"] and pick["after"][1]["args"] == ["{old_spot}"]
    width = of(done, "limits", "gripper.grip_width")
    assert (width["min"], width["max"], width["applies_to"]) == (0.056, 0.141, "rover-01/gripper")
    assert of(done, "parts", "rover-01/gripper")["frame"] == "rover_01/fore"


def with_camera_link(robot, ident, *joints):
    """The camera stands in the frame `ident`, and each joint is (its name, its type, the link above it)."""
    below = ident
    for name, joint_type, above in joints:
        robot.raw["facts"].append({"id": f"{name}.joint", "kind": "joint", "value": name, "joint_type": joint_type, "parent": above,
                                   "child": below, "status": "confirmed", "sources": [source(30, f"joint: {name}")]})
        below = above
    return robot


ON_THE_ARM = [("camera_mount", "fixed", "fore")]
ON_THE_STAND = [("camera_mount", "fixed", "stand"), ("stand_mount", "fixed", "world")]


def test_a_camera_on_the_arm_is_enough_to_pick():
    done = with_camera_link(with_gripper(), "color_camera", *ON_THE_ARM).made()
    assert {"pick", "place"} <= set(granted(done)) and not [gap for gap in done["gaps"] if gap["id"].startswith("seat.")]


@pytest.mark.parametrize("joints", [ON_THE_STAND, [("pan", "revolute", "stand"), ("stand_mount", "fixed", "world")]])
def test_a_camera_that_the_arm_does_not_carry_picks_nothing(joints):
    """The card says: measure the box with the wrist camera. A camera at the front of the base does not see the jaws."""
    done = with_camera_link(with_gripper(), "color_camera", *joints).made()
    assert not {"pick", "place"} & set(granted(done))
    assert "missing.stream.color_camera_on_arm" in stopping(done, "pick") & stopping(done, "place")


def with_a_head(robot, *more, **lists):
    """A camera on a head that turns on the base. `lists` names the role whose controller also lists the joints of the head."""
    with_camera_link(robot, "color_camera", ("head_camera", "fixed", "head"), *more, ("head_pan", "revolute", "world"))
    for role in lists.values():
        robot.raw["facts"] += [
            {"id": f"{role}.type", "kind": "parameter", "name": f"{role}.type", "value": "x", "status": "confirmed",
             "sources": [source(40, f"{role}.type: x")]},
            {"id": f"{role}.joints", "kind": "parameter", "name": "joints", "value": ["shoulder", "elbow", "head_pan", *(one[0] for one in more)], "node": role,
             "status": "confirmed", "sources": [source(41, "joints: [shoulder, elbow, head_pan]")]}]
        robot.matches[role] = match(role, interface=[f"{role}.type"])
    return robot


def test_a_program_that_only_reports_a_joint_does_not_make_it_one_of_the_arm():
    done = with_a_head(with_gripper(), lists="arm.joint_state").made()
    assert not {"pick", "place"} & set(granted(done)) and "missing.stream.color_camera_on_arm" in stopping(done, "pick")


@pytest.mark.parametrize("more", [(), (("head_tilt", "revolute", "neck"),)])
def test_a_head_that_the_controller_of_the_arm_moves_too_is_looked_at(more):
    """Stretch and others list the head with the arm. It can have as many joints as the arm, but a camera at the wrist passes all."""
    robot = with_a_head(with_gripper(), *more, lists="arm.trajectory_action")
    robot.facts |= {"arm.head_pan.velocity_limit": fact("arm.head_pan.velocity_limit", 1.0, "rad/s"),
                    "arm.head_pan.position_limit": fact("arm.head_pan.position_limit", [-1.0, 1.0], "rad")}
    assert of(robot.made(), "gaps", "seat.color_camera")


def test_a_model_without_the_joints_of_the_arm_does_not_show_that_it_carries_the_camera():
    """Only the head can be read. Its joint is then all that the model shows of what the controller of the arm moves."""
    robot = with_a_head(with_gripper(), lists="arm.trajectory_action")
    robot.facts |= {"arm.head_pan.velocity_limit": fact("arm.head_pan.velocity_limit", 1.0, "rad/s"),
                    "arm.head_pan.position_limit": fact("arm.head_pan.position_limit", [-1.0, 1.0], "rad")}
    robot.raw["facts"] = [one for one in robot.raw["facts"] if one["id"] not in ("shoulder.joint", "elbow.joint")]
    assert of(robot.made(), "gaps", "seat.color_camera")


@pytest.mark.parametrize("joints", [ON_THE_STAND, []])
def test_the_gray_camera_at_the_wrist_counts_and_not_the_color_camera_of_the_base(joints):
    robot = with_camera_link(with_gripper(), "color_camera", *joints)
    robot.cards.append(card("color_camera") | {"id": "wrist", "kind": "mono_camera", "part": "rover-01/wrist", "frame": "rover_01/wrist"})
    robot.raw["facts"].append({"id": "w.joint", "kind": "joint", "value": "w", "joint_type": "fixed", "parent": "fore", "child": "wrist",
                               "status": "confirmed", "sources": [source(31, "joint: w")]})
    pick = of(robot.made(), "skills", "pick")
    assert pick["state"] == "granted_pending_test" and "wrist" in pick["proof_streams"] and "color_camera" not in pick["needs_streams"]


@pytest.mark.parametrize("change", [{}, {"frame": None}, {"field_status": [{"fields": FIELDS["color_camera"], "status": "unconfirmed"}]}])
def test_a_camera_whose_seat_the_files_do_not_show_is_looked_at_before_it_is_used(change):
    robot = with_gripper() if not change else with_camera_link(with_gripper(), "color_camera", *ON_THE_STAND)
    robot.cards = [one | change if one["id"] == "color_camera" else one for one in robot.cards]
    done = robot.made()
    gap = of(done, "gaps", "seat.color_camera")  # mount_pose: the test plan works out where the camera sits
    assert (gap["blocks"], gap["closed_by"], gap["about"]) == ("nothing", "live_test", "color_camera.mount_pose")
    assert "arm" in gap["text"] and "pick" in granted(done)


def test_nothing_is_picked_without_a_gripper():
    done = Arm().made()
    assert not {"pick", "place"} & set(granted(done))
    assert any("gripper" in one for one in done["cannot"]) and any("Drive" in one for one in done["cannot"])


# Margins of a person

def margin(limit_id, value, unit="m/s"):
    return {"limit_id": limit_id, "value": value, "unit": unit, "says": "The floor is wet.", "by": "Tester", "at": 7.0}


@pytest.mark.parametrize("value", [0.05, 0])
def test_a_stricter_margin_reaches_the_table_and_the_card(value):
    robot = Rover()
    robot.margins = (margin("base.speed", value),)
    done = robot.made()
    row = of(done, "limits", "base.speed")
    assert row["max"] == value and row["source"] == {"kind": "safety_margin", "stated_by": "Tester", "stated_at": 7.0,
                                                     "reason": "The floor is wet."}
    assert of(done, "skills", "drive_step")["params"]["properties"]["speed_mps"]["maximum"] == value


@pytest.mark.parametrize("wish", [margin("base.speed", 0.5), margin("base.speed", -1), margin("base.speed", 10**17),
                                  margin("base.speed", 0.1, "km/h"), margin("base.jump", 1.0)])
def test_a_margin_that_loosens_or_fits_nothing_is_said_and_the_stricter_limit_stays(wish):
    robot = Rover()
    robot.margins = (wish,)
    done = robot.made()
    assert of(done, "limits", "base.speed")["max"] == 0.4
    gap = of(done, "gaps", f"margin.{wish['limit_id']}")
    assert gap["blocks"] == "nothing" and "not used" in gap["text"]


def test_two_limits_in_the_code_are_told_and_the_lower_one_counts():
    robot = Rover()
    robot.facts["base.speed_limit"] |= {"status": "set_by_rule",
                                        "sources": [source(4, "max: 0.4"), source(9, "max: 0.6")],
                                        "derived_from": {"rule": "min_of_sources", "facts": ["a.max", "b.max"]}}
    robot.raw["facts"] = [{"id": "a.max", "kind": "parameter", "value": 0.4},
                          {"id": "b.max", "kind": "parameter", "value": 0.6}]
    done = robot.made()
    gap = of(done, "gaps", "lower.base.speed_limit")
    assert (gap["kind"], gap["blocks"]) == ("conflict", "nothing")
    assert "0.4, 0.6" in gap["text"] and "strictest: 0.4 m/s" in gap["text"]  # both are named, the lower one is used
    row = of(done, "limits", "base.speed")
    assert (row["max"], row["source"]["quote"]) == (0.4, "max: 0.4")
    assert "drive_step" in granted(done)


def test_a_role_that_two_parts_fill_is_not_picked_but_asked():
    robot = Rover()
    robot.matches["second"] = match("base.velocity_command", part="base_rear")
    done = robot.made()
    assert "drive_step" not in granted(done)
    gap = next(one for one in done["gaps"] if one["about"] == "base.velocity_command")
    assert gap["kind"] == "conflict" and "base, base_rear" in gap["text"] and "drive_step" in gap["skills"]


def test_a_body_that_no_module_is_made_for_gets_no_skill():
    robot = Rover()
    robot.library = SimpleNamespace(roles=KNOWN.roles, modules={})
    assert robot.made()["skills"] == []


def test_two_modules_for_one_skill_are_a_mistake_of_the_library():
    robot = Rover()
    robot.library = SimpleNamespace(roles=KNOWN.roles, modules=KNOWN.modules | {"again": KNOWN.modules["hold"]})
    with pytest.raises(ValueError, match="Two modules set up hold"):
        robot.made()


def test_every_word_that_a_module_needs_of_a_stream_has_its_fields():
    needs = {need for one in KNOWN.modules.values() for stream in one["streams"] for need in stream["needs"]}
    assert needs <= set(step.FIELDS)


def test_an_arm_whose_place_in_the_robot_model_is_not_known_is_no_part_and_moves_nothing():
    robot = Arm()
    robot.body = "wheeled_base_with_arm"
    next(one for one in robot.raw["facts"] if one["id"] == "shoulder.joint")["parent"] = "{prefix}world"
    done = robot.made()
    assert [one["id"] for one in done["parts"]] == ["rover-01/base"]
    assert "missing.arm.frame" in stopping(done, "move_arm") and of(done, "limits", "arm.joint_speed") is None


# The whole way, from the made-up code to the package

@pytest.mark.parametrize("name", made_up.ROBOTS)
def test_the_package_of_each_made_up_robot_keeps_what_the_robot_must_say(name, tmp_path, monkeypatch):
    monkeypatch.setattr(hive_models.clean_copy, "scan", lambda program, folder: [])
    message = made_up.message(name, tmp_path)
    address = {"host_name": "robot.hive.lan", "ip": "10.42.0.11", "ros_domain_id": 11, "ros_distro": "jazzy"}
    settings = compose.Settings(Path("betterleaks"), {message["robot_id"]: address}, drafts=True, uploads=tmp_path,
                                fetcher=made_up.fetcher, setups=lambda *given: [], now=lambda: 1.0)
    built, _ = compose.compose(work.Order("c1", message["robot_id"], 1, message), tmp_path / "work", settings)
    assert made_up.broken(name, built.package) == []
    # This arm has no stop of its own. It takes goals and shows its joints, so Hive's own stop ends a goal and is seen.
    assert built.package["skills"] and granted(built.package) == {"renamed_camera_frame": ["arm_step", "move_arm"]}.get(name, [])
