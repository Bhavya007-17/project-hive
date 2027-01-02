"""composer.modules: what each skill asks of a robot and which limits its card carries. All robots are made up.

The numbers come from contracts/start-values.json and the notes in site/notes/software/."""

import json
import math
from pathlib import Path

import jsonschema
import pytest
from hive_composer import library

from .test_configure import Arm, Rover, card, fact, granted, match, of, stopping, with_camera

KNOWN = library.load(drafts=True)
FLIES = ["fly_step", "fly_to", "give_view", "land", "move_aside", "search_area", "take_off"]
AIRBORNE = ["fly_step", "fly_to", "give_view", "move_aside", "search_area"]
ARM = ["arm_step", "move_arm", "pick", "place"]
DRIVES = ["dock_to", "drive_step", "map_area", "move_aside", "navigate_to"]
LIDAR_3D = {"id": "cloud", "kind": "lidar_3d", "part": "rover-01/point_cloud", "frame": "rover_01/cloud",
            "field_status": [{"fields": ["rate_hz", "frame", "range_min_m", "range_max_m"], "status": "confirmed"}]}
GRAY = card("color_camera") | {"id": "wrist_camera", "kind": "mono_camera"}


class Drone(Rover):
    body = "multirotor"

    def __init__(self):
        super().__init__()
        self.facts = {one["id"]: one for one in (
            fact("base.speed_limit", 3.0, "m/s"), fact("base.vertical.speed_limit", 1.0, "m/s"),
            fact("base.altitude_limit", 2.0, "m"), fact("base.tilt_limit", 0.349, "rad"))}
        self.matches = {one["role"]: one for one in map(match, (
            "base.flight_arm", "base.flight_mode", "base.flight_odometry", "base.position_setpoint", "base.land_command",
            "sensor.color_image", "sensor.camera_info"))}
        seen = {"field_status": [{"fields": ["rate_hz"], "status": "confirmed"}]}
        self.cards = [card("odometry"), card("color_camera"), *(
            {"id": name.lower(), "kind": "robot_state", "mavlink_message": name} | seen
            for name in ("HEARTBEAT", "EXTENDED_SYS_STATE"))]


def limits(done, skill):
    """{quantity: [(smallest, largest)]} of one skill card."""
    rows = {one["id"]: one for one in done["limits"]}
    found = {}
    for row in (rows[ident] for ident in of(done, "skills", skill)["limits"]):
        found.setdefault(row["quantity"], []).append((row.get("min"), row.get("max")))
    return found


def module_of(skill, body):
    return next(one for one in KNOWN.modules.values() if one["skill"] == skill and body in one["bodies"])


# In the air

def test_a_complete_drone_gets_every_flight_skill():
    assert granted(Drone().made()) == sorted([*FLIES, "hold"])


@pytest.mark.parametrize("role", ["base.land_command", "base.position_setpoint"])
def test_a_drone_that_cannot_land_or_keep_its_place_gets_no_flight_skill(role):
    robot = Drone()
    del robot.matches[role]
    assert granted(robot.made()) == []


@pytest.mark.parametrize("skill", sorted({*AIRBORNE, "take_off"}))
def test_every_flight_keeps_its_distance_and_lasts_120_seconds_at_most(skill):
    found = limits(Drone().made(), skill)
    assert found["wall_distance"] == [(0.5, None)] and found["ceiling_distance"] == [(0.75, None)]
    assert found["hover_time"] == [(None, 120)]


@pytest.mark.parametrize("skill", ["take_off", "fly_to", "search_area", "move_aside", "fly_step"])
def test_a_flight_carries_the_largest_lean_that_the_drone_itself_allows(skill):
    robot = Drone()
    assert limits(robot.made(), skill)["tilt"] == [(None, 0.349)]
    del robot.facts["base.tilt_limit"]
    assert skill not in granted(robot.made())


@pytest.mark.parametrize("skill", AIRBORNE)
def test_nobody_flies_below_half_a_metre(skill):
    assert (0.5, None) in limits(Drone().made(), skill)["altitude"]


def test_a_take_off_ends_at_half_a_metre_and_not_on_the_floor():
    height = of(Drone().made(), "skills", "take_off")["params"]["properties"]["height_m"]
    assert (height["minimum"], height["maximum"]) == (0.5, 0.5)


def test_a_landing_keeps_to_a_speed_on_the_way_to_its_pad():
    found = limits(Drone().made(), "land")
    assert (None, 0.25) in found["speed"] and (None, 0.2) in found["vertical_speed"] and found["hover_time"] == [(None, 120)]


def test_a_drone_that_may_not_reach_half_a_metre_gets_no_take_off():
    robot = Drone()
    robot.facts["base.altitude_limit"]["value"] = 0.4
    assert not {"take_off", "fly_to", "fly_step"} & set(granted(robot.made()))


# On wheels

@pytest.mark.parametrize("skill", DRIVES)
def test_every_drive_keeps_five_centimetres_to_an_obstacle(skill):
    assert limits(Rover().made(), skill)["clearance"] == [(0.05, None)]


def test_a_base_that_sees_nothing_does_not_drive():
    robot = Rover()
    del robot.matches["sensor.laser_scan"]
    robot.cards = [card("odometry")]
    done = robot.made()
    assert granted(done) == ["hold"]
    [gap] = [one for one in done["gaps"] if one["id"] == "match.sensor.laser_scan"]
    assert "2D LiDAR" in gap["text"] and "3D points" in gap["text"]  # a person reads both ways out


def test_a_step_turns_45_degrees_at_most():
    assert limits(Rover().made(), "drive_step")["step_angle"] == [(None, 0.785)]


def test_docking_is_half_as_fast_as_creeping_and_the_scan_proves_it():
    done = Rover().made()
    assert (None, 0.05) in limits(done, "dock_to")["speed"] and (None, 0.1) not in limits(done, "dock_to")["speed"]
    assert of(done, "skills", "dock_to")["proof_streams"] == ["odometry", "lidar_2d"]
    assert module_of("dock_to", "wheeled_base")["bodies"] == ["wheeled_base"]


def test_the_scan_proves_a_map():
    assert "lidar_2d" in of(Rover().made(), "skills", "map_area")["proof_streams"]


@pytest.mark.parametrize("body, asked", [("wheeled_base", []), ("wheeled_base_with_arm", ["arm_folded"])])
def test_only_a_base_with_an_arm_folds_it(body, asked):
    robot = Rover()
    robot.body = body
    done = robot.made()
    for skill in ("navigate_to", "move_aside", "map_area", "drive_step"):
        assert of(done, "skills", skill)["body_conditions"] == asked


# This or that: Hive's own rover has a 3-D LiDAR and a gray camera on its wrist

def with_cloud():
    robot = Rover()
    del robot.matches["sensor.laser_scan"]
    robot.matches["sensor.point_cloud"] = match("sensor.point_cloud")
    robot.cards = [card("odometry"), LIDAR_3D]
    return robot


def test_a_3d_lidar_does_the_work_of_a_2d_one():
    done = with_cloud().made()
    assert granted(done) == ["drive_step", "hold", "map_area", "move_aside", "navigate_to"]
    assert of(done, "skills", "navigate_to")["needs_streams"] == ["odometry", "cloud"]
    assert of(done, "skills", "map_area")["proof_streams"] == ["odometry", "cloud"]


def test_a_cloud_that_no_brick_knows_is_no_lidar():
    """It may come from a depth camera that looks ahead only."""
    robot = with_cloud()
    del robot.matches["sensor.point_cloud"]
    robot.cards = [card("odometry"), {key: value for key, value in LIDAR_3D.items() if key != "part"}]
    assert granted(robot.made()) == ["hold"]


def test_a_known_2d_scan_comes_first_where_a_robot_has_both():
    robot = with_cloud()
    robot.matches["sensor.laser_scan"] = match("sensor.laser_scan")
    robot.cards.append(card("lidar_2d"))
    assert of(robot.made(), "skills", "navigate_to")["needs_streams"] == ["odometry", "lidar_2d"]


@pytest.mark.parametrize("level", ["L1", "L2"])
def test_the_other_part_has_to_be_as_sure_as_the_first(level):
    robot = with_cloud()
    robot.matches["sensor.point_cloud"]["level"] = level
    assert granted(robot.made()) == ["hold"]


def test_a_gray_camera_gives_a_view():
    robot = with_camera()
    robot.body = "wheeled_base_with_arm"
    robot.matches["sensor.mono_image"] = robot.matches.pop("sensor.color_image") | {"role": "sensor.mono_image"}
    robot.cards[-1] = GRAY
    done = robot.made()
    assert "give_view" in granted(done) and of(done, "skills", "give_view")["proof_streams"] == ["wrist_camera"]


def test_a_rover_with_a_3d_lidar_and_a_gray_wrist_camera_is_asked_for_nothing_else_to_pick():
    robot = with_cloud()
    robot.body = "wheeled_base_with_arm"
    robot.matches |= {one: match(one) for one in ("sensor.mono_image", "sensor.camera_info")}
    robot.cards.append(GRAY)
    done = robot.made()
    for skill in ("pick", "place"):
        assert not {one for one in stopping(done, skill) if "image" in one or "camera" in one or "laser" in one}
        assert {"cloud", "wrist_camera"} <= set(of(done, "skills", skill)["needs_streams"])


# The arm

@pytest.mark.parametrize("skill", ARM)
def test_an_arm_path_is_short_so_that_silence_stops_the_arm(skill):
    robot = Arm()
    assert limits(robot.made(), skill)["path_time"] == [(None, 0.5)]


# The contract

EXAMPLES = Path(__file__).parents[3] / "contracts"


@pytest.mark.parametrize("robot", ["drone-01", "mule-01", "rover-01"])
def test_a_skill_takes_the_parameters_that_the_packages_of_the_contract_show(robot):
    package = json.loads((EXAMPLES / f"package/examples/package--{robot}.json").read_text("utf-8"))
    for shown in package["skills"]:
        ours = [one["card"]["params"] for one in KNOWN.modules.values() if one["skill"] == shown["skill"]]
        for params in ours:
            kinds = [{name: form["type"] for name, form in one.get("properties", {}).items()} for one in (params, shown["params"])]
            assert kinds[0] == kinds[1] and set(params.get("required", [])) == set(shown["params"].get("required", [])), shown["skill"]
        assert ours, shown["skill"]


def test_the_pick_that_the_contract_shows_fits_our_card():
    call = json.loads((EXAMPLES / "executive/examples/model_call--rover-picks.json").read_text("utf-8"))["answer"]
    module = module_of("pick", "wheeled_base_with_arm")
    jsonschema.validate(json.loads(call)["args"], module["card"]["params"])
    (turn,) = [one for one in module["settings"] if any(fill["param"] == "yaw_rad" for fill in one.get("fills", []))]
    assert turn["value"]["margin"] == pytest.approx(math.pi / 4, abs=1e-4) and turn["value"]["stated_in"].endswith("retry-yaw-bin, label guessed")


# What a person reads

def test_a_number_that_is_a_guess_says_so():
    for module in KNOWN.modules.values():
        for setting in module["settings"]:
            for margin in margins(setting["value"]):
                where = margin["stated_in"]
                if any(one in where for one in ("First drone hover", "A direct drone step", "A direct arm step")):
                    assert where.endswith(", label guess"), (module["id"], setting["name"])


def margins(term):
    if not isinstance(term, dict):
        return []
    inner = [one for part in term.values() for one in (part if isinstance(part, list) else [part])]
    return [term] if "margin" in term else [found for one in inner for found in margins(one)]


def test_no_text_names_a_sensor_that_the_module_does_not_ask_for():
    assert "both cameras" not in module_of("search_area", "multirotor")["card"]["description"]
    assert "LiDAR" not in module_of("pick", "wheeled_base_with_arm")["card"]["description"]


# The roles

@pytest.mark.parametrize("role, needs", [
    ("base.land_command", ["base.flight_odometry"]), ("base.takeoff_command", ["base.flight_odometry", "base.flight_arm"]),
    ("base.goto_command", ["base.flight_odometry"]), ("arm.trajectory_action", ["arm.joint_state"]),
    ("base.position_setpoint", ["base.flight_odometry", "base.flight_mode", "base.flight_arm"])])
def test_a_command_names_the_reading_that_shows_what_it_did(role, needs):
    assert KNOWN.roles[role]["needs"] == needs


@pytest.mark.parametrize("role", ["base.takeoff_command", "base.goto_command", "gripper.command", "arm.trajectory_action"])
def test_a_goal_that_was_sent_once_runs_on_when_hive_is_silent(role):
    assert KNOWN.roles[role]["on_silence"] == "keeps_going"


def test_a_role_has_a_unit_for_everything_that_it_says():
    units = {name: role["units"] for name, role in KNOWN.roles.items()}
    assert units["base.flight_odometry"]["yaw"] == "rad" and units["gripper.command"]["angle"] == "rad"
    assert units["arm.tool_pose"]["orientation"] == units["sensor.imu"]["attitude"] == "quaternion"
    assert KNOWN.roles["base.position_setpoint"]["rate_hz"] == [2, 20]
