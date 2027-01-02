"""composer.test-plan: the tests that a live robot has to pass, and what should be there when it is on. No AI model.

Every number of a motion comes from the limits of the package or from the table "Test plan and expected graph" of the
Composer notes. Where neither gives one, no test is written and the sentence about it comes back in `missing`, with the
skills that it is about.

Nothing moves before every still test that looks at what keeps the robot safe, and no skill moves a base before the skill
that stops it was tried.
"""

from __future__ import annotations

import math
import re

from hive_common import pages

from .. import shapes
from ..describe import startup
from .join_record import exported, hives_own, on_hive

FIRST_DRIVE_M = 0.2  # site/notes/software/composer.md, "Test plan and expected graph"
TURN_CAP_RAD = math.radians(45)  # contracts/start-values.json, test-step-cap: no first turn is larger
FIRST_JOINT_RAD = math.radians(5)  # the same table
FIRST_HOVER_M = 0.5  # the same table
FIRST_CLIMB_MPS = 0.2  # contracts/start-values.json, creep-drone: no first climb is faster
FIRST_HOVER_S = 10  # the project lead's guess of 2027-01-02; the safety pilot can ask for less before a flight
PENDING = "granted_pending_test"
CAMERAS = ("color_camera", "mono_camera", "depth_camera")
NAME = re.compile(r"[a-z][a-z0-9_.]*")  # what a test may be about. A gap with other words there goes by its own id
ENDS = {  # the released programs, by package, that do one thing at the start and end
    "controller_manager": ("spawner", "unspawner", "hardware_spawner"),
    "gazebo_ros": ("spawn_entity",),
    "nav2_map_server": ("map_saver_cli",),
    "ros_gz_sim": ("create",),
    "ros_ign_gazebo": ("create",),
}
BEFORE_MOTION = ("streams_live", "graph_match", "live_parameters")  # the stop, the time-out and the other senders

# Which test settles a fact of this kind. A kind that is not here is checked by a person in `live_parameters`.
BY_KIND = {
    "sensor": "streams_live",
    "stream_rate": "streams_live",
    "range_limits": "streams_live",
    "topic": "graph_match",
    "service": "graph_match",
    "action": "graph_match",
    "parameter": "graph_match",
    "mavlink_message": "graph_match",
    "command_input": "graph_match",
    "frame": "graph_match",
    "qos": "graph_match",
    "package_dependency": "graph_match",
    "command_timeout": "live_parameters",
    "loss_action": "live_parameters",
    "security_mode": "live_parameters",
    "other_command_source": "live_parameters",
    "firmware_version": "live_parameters",
    "ros_distro": "live_parameters",
    "middleware": "live_parameters",
    "mavlink_system_id": "live_parameters",
    "stop_interface": "live_parameters",
    "stop": "hive_stop",
    "encoding": "colour_or_mono",
    "resolution": "lens_values",
    "field_of_view": "lens_values",
    "intrinsics": "lens_values",
    "stamp_meaning": "time_offsets",
    "footprint": "footprint",
    "height": "footprint",
    "load_surface": "deck_pose",
    "speed_limit": "motion",
    "turn_rate_limit": "motion",
    "acceleration_limit": "motion",
    "altitude_limit": "motion",
    "tilt_limit": "motion",
    "wheel_radius": "motion",
    "track_width": "motion",
    "wheelbase": "motion",
    "stop_distance": "motion",
    "joint": "arm_motion",
    "position_limit": "arm_motion",
    "velocity_limit": "arm_motion",
    "effort_limit": "arm_motion",
    "gripper_opening": "arm_motion",
    "reach_limit": "arm_motion",
    "force_limit": "arm_motion",
}
STILL = {  # tier 1: nothing moves. In this order.
    "streams_live": "Read every stream and check its rate, age and size.",
    "graph_match": "Compare the live nodes, topics and senders with the expected graph.",
    "live_parameters": "Read the settings that keep the robot safe.",
    "colour_or_mono": "Look at real frames: do they hold colour?",
    "lens_values": "Read the lens values of the cameras and compare them with the pictures.",
    "lidar_mount": "Work out from the recordings where the LiDAR sits on the robot.",
    "camera_mount": "Work out from the recordings where each camera sits on the robot.",
    "time_offsets": "Work out the delay between the streams of the robot.",
    "footprint": "Take the outline and the height of the robot.",
    "deck_pose": "Measure where the deck is and how high.",
}
STEERS = re.compile(r"(?i)steer|corner")  # in the name of a joint
CAR_MESSAGE = re.compile(r"ackermann_msgs/.*|.*/msg/.*(Steer|Corner).*")
CAR_PACKAGES = ("ackermann_msgs", "hunter_msgs")


def build(
    run_id: str, package: dict, facts: dict, skill_cap_s: float | None = None, firmware: str | None = None
) -> tuple[dict, dict, list[tuple]]:
    """(hive.test_plan/v1, hive.expected_graph/v1, missing as (sentence, skills)). `skill_cap_s` is the longest a skill test may run, from
    the settings that a person keeps; a skill card with its own time-out keeps that one. `firmware` is the version of a
    drone that the intake gives."""
    pages.check(package, "hive.package/v1")
    missing: list[tuple[str, list[str]]] = []
    robot_id, flies = package["robot_id"], package["body"] == "multirotor"
    pending = [card for card in package["skills"] if card["state"] == PENDING]
    motion, about_motion = _motions(package, facts, pending, missing)
    motions = {test["kind"] for test in motion}
    about, gaps = _sorted_facts(package, motions), _sorted_gaps(package, motions)
    unseen = {one["about"].partition(".")[0] for one in package["gaps"] if one["id"].startswith("seat.")}
    for name, ident, _, _ in gaps:
        about.setdefault(name, []).append(ident)
    tests = _still(package, about, gaps, pending)
    before = [test["test_id"] for test in tests if test["kind"] in BEFORE_MOTION]
    for test in motion:
        test["needs"] = before
        name = "motion" if test["kind"] != "arm_motion" else "arm_motion"
        test["about"] = sorted(set(about.get(name, [])) | set(about_motion.get(test["kind"], [])))
        test["steps"] += _cards(gaps, name)
    if not flies and package["join"].get("stop"):
        motion = _stop_first(motion, pending, about.get("hive_stop", []), package["join"]["stop"])
    if not flies and any(card["needs_motion_grant"] and card["motion_class"] != "arm" for card in pending):
        _outline_first(tests, motion, pending)
    tests += motion
    stops = ("land", "hold") if flies else ("hold",)  # in the order in which they are tried
    state = {card["skill"]: card["state"] for card in package["skills"]}
    written: set[str] = set()
    for card in sorted(pending, key=lambda one: stops.index(one["skill"]) if one["skill"] in stops else len(stops)):
        name = card["skill"]
        cap = card.get("timeout_s") or skill_cap_s
        if cap is None:
            missing.append(
                (f"The skill {name} has no time limit (skill_test_time_s), so no test of it is written.", [name])
            )
            continue
        wanted = _motion_of(card, flies)
        needs = [test["test_id"] for test in motion if test["kind"] == wanted]
        if card["needs_motion_grant"] and not needs:
            said = f"No test of the skill {name} is written: the small first motion before it has none."
            missing.append((said, [name]))
            continue
        needs = needs or before
        if unseen & set(card["needs_streams"]):
            needs = [*needs, "camera_mount"]  # nobody has seen yet that the arm carries this camera
        if name in stops:  # it waits only for an earlier stop that is under test itself
            first = [one for one in stops[: stops.index(name)] if state.get(one) == PENDING]
        elif card["needs_motion_grant"] and card["motion_class"] != "arm":
            first = [one for one in stops if state.get(one) != "tested"]  # one that is missing was never tried
        else:
            first = []
        if untried := [one for one in first if one not in written]:
            said = f"No test of the skill {name} is written: {untried[0]}, which stops the robot, has no test."
            missing.append((said, [name]))
            continue
        needs = [*needs, *first]
        written.add(name)
        tests.append(
            _test(
                card["skill"],
                "skill",
                3,
                needs,
                [],
                [card["skill"]],
                [
                    {"kind": "person", "says": f"Watch the robot and stand at the stop while it runs {card['skill']}."},
                    {
                        "kind": "skill",
                        "skill": card["skill"],
                        "says": f"Run {card['skill']} on the stand-in target.",
                        "max_time_s": cap,
                    },
                ],
            )
        )
    for test in tests:
        test["robot_id"] = robot_id
        if flies and test["tier"] > 1:
            test["pilot"] = True
    plan = {
        "schema": "hive.test_plan/v1",
        "run_id": run_id,
        "robot_id": robot_id,
        "version": package["version"],
        "tests": tests,
    }
    plan["plan_hash"] = shapes.content_hash(plan)
    return pages.check(plan), _graph(package, facts, firmware, missing), missing


def _test(test_id: str, kind: str, tier: int, needs: list, about: list, skills: list, steps: list) -> dict:
    return {
        "test_id": test_id,
        "kind": kind,
        "tier": tier,
        "needs": needs,
        "about": sorted(set(about)),
        "skills": sorted(set(skills)),
        "steps": steps,
    }


def _sorted_facts(package: dict, motions: set) -> dict[str, list[str]]:
    """Every unconfirmed fact, under the test that settles it."""
    about: dict[str, list[str]] = {}
    for fact in package["facts"]:
        if fact["status"] != "confirmed":
            about.setdefault(_settles(package, motions, fact["id"], fact["kind"]), []).append(fact["id"])
    return about


def _settles(package: dict, motions: set, ident: str, kind: str, words: str = "") -> str:
    """The test for a fact of this kind. `words` say whose mount it is when the id does not."""
    test = BY_KIND.get(kind, "live_parameters")
    if kind == "mount_pose":
        cameras = {one["id"] for one in package["streams"] if one["kind"] in CAMERAS}
        owner = ident.partition(".")[0] if "." in ident else words.lower()
        test = "camera_mount" if owner in cameras or "camera" in owner else "lidar_mount"
    if test == "motion" and not motions & {"ground_motion", "flight_motion"}:
        test = "live_parameters"
    stops = {"ground_motion", "arm_motion"} if hives_own(package["join"].get("stop")) else {"ground_motion"}  # the robot's own is for its base
    if test == "hive_stop" and not motions & stops:
        test = "live_parameters"
    if test == "arm_motion" and "arm_motion" not in motions:
        test = "live_parameters"
    return test


def _sorted_gaps(package: dict, motions: set) -> list[tuple[str, str, str, str]]:
    """Every gap that a live test closes, the hints of the documents too: (test, what it is about, who looks, what to
    look at). A camera that does not say where its lens values are needs the test of the lens as well."""
    no_lens = {
        f"stream.{card['id']}"
        for card in package["streams"]
        if card["kind"] in CAMERAS
        and not any("intrinsics_topic" in one["fields"] and one["status"] == "confirmed" for one in card["field_status"])
    }
    found = []
    for gap in package["gaps"]:
        if gap.get("closed_by") != "live_test":
            continue
        ident = gap["about"] if NAME.fullmatch(gap["about"]) else gap["id"]
        words = gap["text"] + (f' It says: "{gap["hint"]}"' if "hint" in gap else "")
        test = _settles(package, motions, ident, ident.rpartition(".")[2], words)
        if ident.startswith("stream."):
            test = "streams_live"
        who = "person" if "hint" in gap or test == "live_parameters" or gap["id"].startswith("seat.") else "observe"
        tests = [test, "lens_values"] if ident in no_lens else [test]
        found += [(one, ident, who, f"{gap['about']}: {words}") for one in tests]
    return found


def _cards(gaps: list[tuple], name: str) -> list[dict]:
    """The steps that put the words of the gaps in front of the one who looks: Hive itself, or a person."""
    steps = []
    for who in ("observe", "person"):
        if said := [words for test, _, looks, words in gaps if (test, looks) == (name, who)]:
            steps.append({"kind": who, "says": " ".join(said)})
    return steps


def _motion_of(card: dict, flies: bool) -> str:
    """The kind of the small motion that has to be tried before this skill. A drone has flight classes of its own."""
    if card["motion_class"] == "arm":
        return "arm_motion"
    return "flight_motion" if flies else "ground_motion"


def _outline_first(tests: list, motion: list, pending: list) -> None:
    """Before the base of a ground robot moves, its outline is taken, whether or not a source names one."""
    if not any(test["test_id"] == "footprint" for test in tests):
        tests.append(
            _test(
                "footprint",
                "footprint",
                1,
                [],
                [],
                [card["skill"] for card in pending],
                [{"kind": "observe", "says": STILL["footprint"]}],
            )
        )
    for test in motion:
        if test["kind"] == "ground_motion":
            test["needs"] = [*test["needs"], "footprint"]


def _stop_first(motion: list, pending: list, about: list, stop: dict) -> list:
    """The stop has to end a motion on its way before that part does anything else: for the base the robot's own, or Hive's
    when it has none, and for an arm always Hive's. The motion is the first one of the part, and it is ended at half its way: one
    that reaches its goal shows no stop. Hive's own stop is the cap of the motion. The robot's own gets no such cap, because that
    would end the motion for it. The limit on the time still ends it just before the goal, so the plan says where the robot's own
    stop leaves the base. What a robot says of itself may only repeat the command, so a person looks."""
    tests, own = [], hives_own(stop)
    for first in motion:
        move = next(step for step in first["steps"] if step["kind"] == "move")
        way, cap = ("distance_m", "max_distance_m") if "distance_m" in move else ("angle_rad", "max_angle_rad")
        part, parts = ("arm", "arm") if first["kind"] == "arm_motion" else ("base", "wheels")
        robots = part == "base" and not own
        lacks = ("Nothing has shown yet that the robot's own stop reaches its wheels" if robots
                 else "The files show no stop of the robot's own that Hive can surely use" if own else "The robot's own stop is for its base")
        ends = f"The robot's own stop ends it at half the way: {stop['trigger']}" if robots else "Hive's own stop ends it at half the way"
        steps = [
            {"kind": "person", "says": f"{first['steps'][0]['says'].partition('.')[0]}. {lacks}: be ready to cut its power."},
            move | ({} if robots else {cap: round(move[way] / 2, 4)}) | {"says": f"{move['says'].rstrip('.')}. {ends}."},
            {"kind": "person", "says": f"Look at the {parts}: the {part} has to stand still, whatever the readings say."},
            {"kind": "observe", "says": (
                f"See in the robot's own readings that the base stood still near {move[way] / 2:g} {way.rpartition('_')[2]} and stays still "
                f"while Hive goes on sending the speed. Near {move[way]:g} the limits of Hive ended it, and the stop did nothing."
                if robots else f"See in the robot's own readings that the {part} stood still before the goal and stays still.")},
        ]
        if robots and "reset" in stop:
            steps.append({"kind": "person", "says": f"Clear the stop with {stop['reset']}."})
        moved = [card["skill"] for card in pending if card["needs_motion_grant"] or card["motion_class"] == "safety"]
        name = f"{'robot' if robots else 'hive'}_stop_{part}"
        tests.append(_test(name, first["kind"], 2, first["needs"], about if own or robots else [], moved, steps))
        tests.append(first | {"needs": [*first["needs"], name]})
    return tests


def _robots_stop(package: dict) -> list[dict]:
    """How the robot's own stop is tried before anything moves."""
    stop = package["join"].get("stop")
    if stop is None or hives_own(stop) or package["body"] == "multirotor":
        return []
    clear = f" Then clear it with {stop['reset']}." if "reset" in stop else ""
    return [{"kind": "person", "says": f"Try the robot's own stop while nothing moves: {stop['trigger']}.{clear}"},
            {"kind": "observe", "says": f"See in {stop['state_stream']} that the robot says it is stopped{', and then that it is not' if clear else ''}."}]


def _still(package: dict, about: dict, gaps: list[tuple], pending: list) -> list[dict]:
    """The tests in which nothing moves."""
    tests, stop = [], _robots_stop(package) if pending else []
    for kind, says in STILL.items():
        ids = about.get(kind, [])
        if kind == "streams_live" and not (package["streams"] or ids):
            continue
        # graph_match is owed by every robot: a node or a second sender that the code does not show has to come out
        if kind not in ("streams_live", "graph_match") and not ids and not (kind == "live_parameters" and stop):
            continue
        skills = [card["skill"] for card in pending]
        if kind == "streams_live":
            steps = [{"kind": "observe", "says": says}]
        elif kind == "live_parameters":
            steps = [{"kind": "observe", "says": says}, *stop]
            if plain := sorted(set(ids) - {ident for _, ident, _, _ in gaps}):
                steps.append({"kind": "person", "says": f"Check on the robot what no program reads: {', '.join(plain)}."})
        else:
            steps = [
                {
                    "kind": "observe" if kind in ("graph_match", "colour_or_mono", "lens_values") else "compute",
                    "says": says,
                }
            ]
        tests.append(_test(kind, kind, 1, [], ids, skills, steps + _cards(gaps, kind)))
    return tests


def steering(facts: dict) -> str | None:
    """What says that wheels of the base steer: a joint, by its name or because a controller lists it as one, a setting, a message that the robot
    sends to its wheels, or the messages of a car that a package needs. Such a base drives a curve, and nobody asks it to turn on the spot.

    A wheelbase says nothing: robots that turn on the spot have one too."""
    joints = (one for one in facts["facts"] if one["kind"] == "joint" and one.get("joint_type") != "fixed")
    named = [one["value"] for one in joints if STEERS.search(one["value"])]
    for one in facts["facts"]:
        if one["kind"] == "parameter" and one.get("name") in ("steering_joints_names", "steering_joint_name", "front_wheels_names"):
            named += one["value"] if isinstance(one["value"], list) else [one["value"]]
        elif one["kind"] == "parameter" and "steer" in one.get("name", "").lower() and one["value"] is not False:
            named.append(one["name"])
        elif one["kind"] == "topic" and one.get("direction") == "publishes" and CAR_MESSAGE.fullmatch(one.get("message_type") or ""):
            named.append(one["message_type"])
    named += [need["name"] for package in facts["packages"] for need in package.get("depends", []) if need["name"] in CAR_PACKAGES]
    return next(iter(named), None)


def _motions(package: dict, facts: dict, pending: list, missing: list) -> tuple[list[dict], dict]:
    """One small motion for each part that a pending skill moves."""
    flies = package["body"] == "multirotor"
    moved = {"arm" if card["motion_class"] == "arm" else "base" for card in pending if card["needs_motion_grant"]}
    tests, about = [], {}

    def skills(motion_class: str) -> list[str]:
        kind = _motion_of({"motion_class": motion_class}, flies)
        return [card["skill"] for card in pending if card["needs_motion_grant"] and _motion_of(card, flies) == kind]

    def rows(part: str, quantity: str) -> list[dict]:
        return [
            one
            for one in package["limits"]
            if one["quantity"] == quantity and one["applies_to"].partition("/")[2] == part
        ]

    def least(part: str, quantity: str, side: str = "max", motion_class: str = "") -> float | None:
        """The strictest bound over the pending skills that the test stands for (shapes.bound)."""
        names = skills(motion_class or ("arm" if part in ("arm", "gripper") else "base")) or [None]
        found = [
            value
            for name in names
            if (value := shapes.bound(package["limits"], part, quantity, name, side)) is not None
        ]
        return (min if side == "max" else max)(found, default=None)

    def margin(part: str, quantity: str, motion_class: str) -> bool:
        """A row that holds for one of these skills. Without one only the robot's own top value is there, which no
        test starts at."""
        return any(
            "max" in one and set(one.get("skills", ())) & set(skills(motion_class)) for one in rows(part, quantity)
        )

    def have(kind: str, motion_class: str, **needed) -> bool:
        lacking = [word.replace("_", " ") for word, there in needed.items() if there is None or there is False]
        if lacking:
            said = f"No {kind} test is written: the limits lack a {' and a '.join(lacking)}."
            missing.append((said, skills(motion_class)))
        return not lacking

    time_s = least("base", "step_time")
    if (
        "base" in moved
        and package["body"] != "multirotor"
        and have("ground motion", "base", speed_margin=margin("base", "speed", "base"), step_time=time_s)
    ):
        cap = least("base", "step_distance")
        speed = least("base", "speed")
        distance = round(min(FIRST_DRIVE_M, speed * time_s, *([] if cap is None else [cap])), 4)
        tests.append(
            _test(
                "base_motion",
                "ground_motion",
                2,
                [],
                [],
                skills("base"),
                [
                    {"kind": "person", "says": "Clear the lane in front of the robot and stand at the stop."},
                    {
                        "kind": "move",
                        "says": f"Drive {distance} m forward.",
                        "motion": "drive",
                        "distance_m": distance,
                        "speed_mps": speed,
                        "max_distance_m": distance if cap is None else cap,
                        "max_time_s": time_s,
                    },
                    {"kind": "compute", "says": "Work out the speed, the delay and the stopping distance."},
                ],
            )
        )
        turn = least("base", "turn_rate")
        owed = any(
            gap["about"] == "base.turn_rate_limit" and gap["kind"] == "calibration_required" for gap in package["gaps"]
        )
        if turn and owed and not steering(facts):  # no table names a first turn: it is as far as one step may take
            cap = least("base", "step_angle") or TURN_CAP_RAD
            angle = round(min(cap, turn * time_s), 4)
            tests[-1]["steps"][-1:-1] = [
                {
                    "kind": "move",
                    "says": f"Turn {angle} rad to the left on the spot.",
                    "motion": "turn",
                    "angle_rad": angle,
                    "speed_radps": turn,
                    "max_angle_rad": cap,
                    "max_time_s": time_s,
                }
            ]
            tests[-1]["steps"][-1]["says"] = "Work out the speed, the turn rate, the delay and the stopping distance."
        about["ground_motion"] = [
            one["id"] for quantity in ("speed", "deceleration") for one in rows("base", quantity) if "skills" not in one
        ]
    hover = least("base", "hover_time")
    climb = least("base", "vertical_speed")
    granted = {card["skill"] for card in package["skills"] if card["state"] in (PENDING, "tested")}
    if "base" in moved and flies and "take_off" not in granted:
        missing.append(("No flight test is written: the drone may not take off.", skills("base")))
    if (
        "base" in moved
        and flies
        and "take_off" in granted
        and have("flight", "base", hover_time=hover, vertical_speed=climb, landing="land" in granted)
    ):
        cap = min(FIRST_HOVER_S, hover)
        height = min([FIRST_HOVER_M, *(one["max"] for one in rows("base", "altitude") if "max" in one)])
        tests.append(
            _test(
                "flight_motion",
                "flight_motion",
                2,
                [],
                [],
                skills("base"),
                [
                    {"kind": "person", "says": "Clear the cage. The safety pilot holds the radio."},
                    {
                        "kind": "move",
                        "says": f"Take off to {height} m.",
                        "motion": "take_off",
                        "height_m": height,
                        "speed_mps": min(FIRST_CLIMB_MPS, climb),
                        "max_time_s": cap,
                    },
                    {
                        "kind": "move",
                        "says": f"Stay there for {cap} s.",
                        "motion": "hover",
                        "hold_s": cap,
                        "max_time_s": cap,
                    },
                    {"kind": "move", "says": "Land.", "motion": "land", "max_time_s": cap},
                ],
            )
        )
    if "arm" in moved:
        joint = _joint(package)
        time_s = (
            least("arm", "step_time")
            or least("base", "step_time", motion_class="arm")
            or least("base", "step_time")
            or least("arm", "path_time")
        )
        share, own = least("arm", "joint_speed_share"), margin("arm", "joint_speed", "arm")
        if joint is None:
            missing.append(("No arm test is written: no joint of the arm has a velocity limit.", skills("arm")))
        elif have("arm motion", "arm", speed_margin=own or share is not None, step_time=time_s):
            name, velocity = joint
            cap = least("arm", "step_angle")
            speeds = [velocity * share] if share is not None else []
            speeds += [least("arm", "joint_speed")] if rows("arm", "joint_speed") else []
            angle = round(min(FIRST_JOINT_RAD, min(speeds) * time_s, *([] if cap is None else [cap])), 4)
            width = {
                side: found for side in ("max", "min") if (found := least("gripper", "grip_width", side)) is not None
            }
            steps = [
                {"kind": "person", "says": "Clear the space around the arm and stand at the stop."},
                {
                    "kind": "move",
                    "says": f"Turn the joint {name} by {angle} rad.",
                    "motion": "joint",
                    "part": name,
                    "angle_rad": angle,
                    "speed_radps": round(min(speeds), 4),
                    "max_angle_rad": angle if cap is None else cap,
                    "max_time_s": time_s,
                },
            ]
            steps += [
                {
                    "kind": "move",
                    "says": f"{word} the empty gripper.",
                    "motion": "gripper",
                    "gap_m": width[side],
                    "max_time_s": time_s,
                }
                for word, side in (("Open", "max"), ("Close", "min"))
                if side in width
            ]
            tests.append(_test("arm_motion", "arm_motion", 2, [], [], skills("arm"), steps))
    return tests, about


def _joint(package: dict) -> tuple[str, float] | None:
    """The first joint of an arm, by name, with a known velocity limit of a turning joint. A wheel is never one: this
    test moves hardware."""
    arms = {part["id"].partition("/")[2] for part in package["parts"] if part["kind"] == "arm"}
    for fact in sorted(package["facts"], key=lambda one: one["id"]):
        if (
            fact["kind"] == "velocity_limit"
            and fact["id"].split(".")[0] in arms
            and fact.get("unit") == "rad/s"
            and fact["status"] != "conflict"
        ):
            if isinstance(fact["value"], (int, float)) and fact["value"] > 0:
                return fact["id"].split(".")[-2], fact["value"]
    return None


def _graph(package: dict, facts: dict, firmware: str | None, missing: list) -> dict:
    """What the robot shows when it is on. A topic whose delivery setting the code does not give is left out."""
    join = package["join"]
    named = {one["id"]: one for one in facts["facts"] if one["kind"] == "topic"}
    said: dict[str, set] = {}  # for each name on Hive's side: (the name that the robot itself shows, its delivery setting)
    for one in facts["facts"]:
        if one["kind"] == "qos" and one["of"] in named and "hangs_on" not in one:
            for name in startup.names_of(facts, named[one["of"]]) or []:
                shown = "/" + name.value.lstrip("/")
                said.setdefault(on_hive(package["robot_id"], shown), set()).add((shown, one["value"]))
    delivery = {name: pairs.pop() for name, pairs in said.items() if len(pairs) == 1}  # two settings: neither
    wanted = [
        (
            one["topic"],
            one["message_type"],
            f"{one['id']}.topic",
            False,
            one.get("rate_hz"),
            all(part["status"] == "confirmed" for part in one["field_status"]),
        )
        for one in package["streams"]
        if one.get("topic") and one.get("message_type")
    ]
    wanted += [
        (one["target"], one["message_type"], one["id"], True, None, True)
        for one in join["command_inputs"]
        if one["channel"] == "ros_topic"
    ]
    sent = [
        (one, startup.nodes_of(facts, one))
        for one in facts["facts"]
        if one["kind"] == "topic" and one.get("direction") == "publishes"
    ]
    topics = []
    for name, message_type, fact_id, command, rate, required in wanted:
        if name not in delivery:
            missing.append(
                (f"The topic {name} is not in the expected graph: the code does not give its delivery setting.", [])
            )
            continue
        shown, reliability = delivery[name]
        senders, open_ = _senders(sent, shown, message_type)
        if command and not all(one["declared"] for one in join["other_command_sources"]):
            senders, open_ = [], True  # a sender of commands that nobody declared stays a stranger
        if open_ or len(senders) < (len(join["other_command_sources"]) if command else 1):
            missing.append((_unsettled(shown, senders, command), []))
        entry = {
            "name": shown,
            "type": message_type,
            "reliability": reliability,
            "senders": senders,
            "command": command,
            "required": required,
            "fact_id": fact_id,
        }
        topics.append(entry | ({"rate_hz": rate} if rate else {}))
    nodes: dict[str, bool] = {}  # its full name: whether it surely runs
    for one in startup.started(facts):
        if name := _called(one):
            nodes[name] = nodes.get(name, False) or "hangs_on" not in one and not _ends(one)
    graph = {
        "schema": "hive.expected_graph/v1",
        "robot_id": package["robot_id"],
        "version": package["version"],
        "topics": topics,
        "nodes": [{"name": name, "required": required} for name, required in sorted(nodes.items())],
    }
    if package["body"] == "multirotor":
        number, hive = _system_id(facts), join.get("mavlink", {}).get("hive_system_id")
        if number and hive and number != hive and _is_firmware(facts, firmware):
            graph["mavlink"] = {"systems": sorted([number, hive]), "firmware": firmware}
        else:
            said = (
                "The expected graph says nothing about MAVLink: an own system id in the parameter export (MAV_SYS_ID) or "
                "the firmware version of the drone is not settled."
            )
            missing.append((said, []))
    return pages.check(graph)


def _called(node: dict) -> str | None:
    """The full name of a launch node, as the running robot shows it. None: the launch files do not settle it."""
    name, namespace = node.get("name", ""), node.get("namespace", "")
    if not name or startup.UNREAD in name + namespace:
        return None
    return "/" + "/".join(part.strip("/") for part in (namespace, name) if part.strip("/"))


def _ends(node: dict) -> bool:
    """Whether this program ends once its work is done, so that a robot that works does not show it."""
    return node.get("program", "").removesuffix(".py") in ENDS.get(node.get("package"), ())


def _senders(sent: list[tuple], topic: str, message_type: str) -> tuple[list[str], bool]:
    """(the nodes that surely send this topic, whether the code shows a sender that it does not settle). `sent` holds each
    topic that the code sends, with the launch nodes of its program."""
    sure, open_ = set(), False
    for one, nodes in sent:
        if not nodes:  # nobody knows which program it is, or which launch file starts it
            open_ |= topic.endswith("/" + one["value"].strip("~/"))
        for node in nodes or []:
            name, _ = startup.renamed(one["value"], node)
            who = _called(node)
            if name == topic and who and "hangs_on" not in one and "hangs_on" not in node:
                sure.add(who)
            elif name == topic or startup.UNREAD in name and one.get("message_type") == message_type:
                open_ = True
    return sorted(sure), open_


def _unsettled(topic: str, senders: list[str], command: bool) -> str:
    known = f"names only {', '.join(senders)}" if senders else "names no sender"
    then = " Any other sender of it stops the motion tests." if command else ""
    return f"The code does not settle which node sends {topic}, so the expected graph {known}.{then}"


def _system_id(facts: dict) -> int | None:
    """The MAVLink number that the drone's own parameter export gives it."""
    inputs = {one["id"]: one for one in facts["inputs"]}
    found = {
        one["value"]
        for one in facts["facts"]
        if one["kind"] == "parameter"
        and one.get("name") == "MAV_SYS_ID"
        and one["status"] == "confirmed"
        and exported(one, inputs)
    }
    number = found.pop() if len(found) == 1 else None
    return number if isinstance(number, int) and 1 <= number <= 255 else None


def _is_firmware(facts: dict, typed: str | None) -> bool:
    """Whether the intake gives the version, and no export states another one."""
    stated = [one["value"].split()[0] for one in facts["facts"] if one["kind"] == "firmware_version"]
    return bool(typed) and all(one == typed for one in stated)
