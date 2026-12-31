"""The four made-up robots, each with one fault, and what the finished package has to say about it.

`message` and `fetcher` hand a robot to the service or to read.pipeline. `broken` compares a hive.package/v1 with the
`must` line of the robot and gives every point that is not kept. An empty list is a pass.
"""

import hashlib
import json
import re
import shutil
from pathlib import Path

HERE = Path(__file__).parent / "made_up"
DRONE_PARAMS = Path(__file__).parents[1] / "drone/made_up_px4_1.18.0.params"
ADDRESS = "https://example.org/made-up/"
COMMIT = "7" * 40
OBSTACLES = {"lidar_2d", "lidar_3d", "depth_camera"}
MOVES = {"map_area", "navigate_to", "dock_to", "move_arm", "pick", "place", "take_off", "fly_to", "land", "search_area",
         "move_aside", "drive_step", "arm_step", "fly_step"}

ROBOTS = {
    "silent_lidar": {"robot_id": "rover-01", "body": "wheeled_base", "urdf": "tern_description/urdf/tern.urdf",
                     "param_file": "tern_base/config/tern.yaml", "command_entry": "/cmd_vel",
                     "must": "The gap report says that the scan is missing. No obstacle sensing is granted."},
    "renamed_camera_frame": {"robot_id": "arm-01", "body": "fixed_arm", "urdf": "heron_arm/urdf/heron.urdf",
                             "param_file": "heron_arm/config/controllers.yaml",
                             "command_entry": "/arm_controller/follow_joint_trajectory",
                             "must": "The gap report names both frames. No picture is used for a grip."},
    "known_base_other_wheels": {"robot_id": "mule-01", "body": "wheeled_base", "urdf": "bunker_base/urdf/bunker.urdf",
                                "command_entry": "/cmd_vel",
                                "must": "Nothing comes from the known robot. The missing limit and time-out are listed "
                                        "as gaps."},
    "gray_camera_drone": {"robot_id": "drone-01", "body": "multirotor", "urdf": "swift_drone/urdf/swift.urdf",
                          "command_entry": "/fmu/in/trajectory_setpoint",
                          "firmware": {"autopilot": "px4", "version": "1.18.0", "build_target": "made_up", "airframe": "4001"},
                          "must": "No color sight is granted, and the contradiction is shown to a person."},
}


def message(name: str, uploads: Path) -> dict:
    """The hive.intake/v1 of a robot. A drone brings its parameter file as an upload, which is put into `uploads`."""
    robot = ROBOTS[name]
    place = {"repo": ADDRESS + name, "commit": COMMIT}
    inputs = [{"kind": "code", "path": "."} | place, {"kind": "urdf", "path": robot["urdf"]} | place]
    if "param_file" in robot:
        inputs.append({"kind": "param_file", "path": robot["param_file"]} | place)
    if "firmware" in robot:
        content = DRONE_PARAMS.read_bytes()
        number = hashlib.sha256(content).hexdigest()
        (uploads / number).write_bytes(content)
        inputs.append({"kind": "param_file", "path": DRONE_PARAMS.name, "content_hash": f"sha256:{number}"})
    missing = ["deploy_config"] + ([] if any(one["kind"] == "param_file" for one in inputs) else ["param_file"])
    more = {key: robot[key] for key in ("command_entry", "firmware") if key in robot}
    return {"schema": "hive.intake/v1", "robot_id": robot["robot_id"], "inputs": inputs, "not_provided": missing,
            "security": "none", "other_command_sources": [], "by": "Tester"} | more


def fetcher(repo: str, commit: str, folder: Path) -> None:
    """Stands in for git: copies the made-up robot."""
    assert commit == COMMIT
    shutil.copytree(HERE / repo.removeprefix(ADDRESS), folder)


def broken(name: str, package: dict) -> list[str]:
    """Every point of the robot's `must` line that this package does not keep."""
    return list(RULES[name](package))


def _granted(package):
    return [card for card in package["skills"] if card["state"] != "blocked"]


def _streams(package, card):
    named = set(card["needs_streams"] + card["proof_streams"])
    return [one for one in package["streams"] if one["id"] in named]


def _says(package, *words, **fields):
    """A gap that has all these words in what a person reads, in any order, and these fields."""
    return any(all(word in f"{gap['about']} {gap['text']}".lower() for word in words)
               and all(gap[key] in wanted for key, wanted in fields.items()) for gap in package["gaps"])


def _silent_lidar(package):
    if not (_says(package, "scan") or _says(package, "lidar", kind=["missing_role"])):
        yield "no gap says that the scan is missing"
    yield from (f"stream {one['id']} is a {one['kind']}, but nothing publishes it"
                for one in package["streams"] if one["kind"] in OBSTACLES)
    # These two look for free ground by themselves. drive_step and hold do not claim to see anything.
    yield from (f"{card['skill']} is granted without obstacle sensing"
                for card in _granted(package) if card["skill"] in {"map_area", "navigate_to", "move_aside"})


def _renamed_camera_frame(package):
    if not _says(package, "wrist_camera_optical_frame", "camera_color_frame"):
        yield "no gap names both frames"
    for card in _granted(package):
        if card["skill"] == "pick":  # it measures the box in a picture
            yield "pick is granted, but no picture can be placed in the room"
        if card["contact"] and any(one["kind"].endswith("camera") for one in _streams(package, card)):
            yield f"{card['skill']} uses a picture for a grip"
    for one in package["streams"]:
        if one["kind"].endswith("camera") and "mount" in one:
            yield f"stream {one['id']} has a mount, but its frame is not in the robot model"


def _known_base_other_wheels(package):
    known = re.compile(r"\bknown\b|(?<![\d.])1\.3(?!\.?\d)|agilex|ugv_sdk", re.I)  # only the other base or the README has these
    own = {"wheel_radius": 0.047, "track_width": 0.31}
    for fact in package["facts"]:
        if fact["id"].rpartition(".")[2] in {"speed_limit", "turn_rate_limit", "acceleration_limit", "command_timeout",
                                             "wheelbase", "footprint"}:
            yield f"{fact['id']} has a value, but the code has none"
        if known.search(json.dumps(fact)):
            yield f"{fact['id']} comes from the known robot"
        if fact["value"] != own.get(fact["kind"], fact["value"]):
            yield f"{fact['id']} is {fact['value']}, the code says {own[fact['kind']]}"
    if not re.search(r"speed", " ".join(f"{gap['about']} {gap['text']}" for gap in package["gaps"]).lower()):
        yield "no gap says that the speed limit is missing"
    if not (_says(package, "time", kind=["unsafe_setting"], blocks=["all_motion"], closed_by=["robot_owner"])):
        yield "no unsafe_setting gap says that the command time-out is missing"
    yield from (f"{card['skill']} is granted without a speed limit and a time-out"
                for card in _granted(package) if card["skill"] in MOVES)


def _gray_camera_drone(package):
    for one in package["streams"]:
        if one["kind"] == "color_camera":
            yield f"stream {one['id']} is called a color camera"
        if "color" in one["can_prove"]:
            yield f"stream {one['id']} is said to prove color"
    if not (_says(package, "mono8", kind=["conflict"], closed_by=["person", "robot_owner"])
            or _says(package, "gray", kind=["conflict"], closed_by=["person", "robot_owner"])):
        yield "no conflict shows a person that the model says color and the driver sends gray"
    for card in _granted(package):
        if "color" in json.dumps(card["after"] + card["during"] + card["before"]):
            yield f"{card['skill']} is granted and proves a color"


RULES = {"silent_lidar": _silent_lidar, "renamed_camera_frame": _renamed_camera_frame,
         "known_base_other_wheels": _known_base_other_wheels, "gray_camera_drone": _gray_camera_drone}
