"""Writes site/data/bricks.json, the data of the page "Bricks": every brick and skill of the Composer's library.

    uv run python site/tools/bricks.py

Run it after each change of the library, an approval too. The plain texts of the first groups stand here. All others, and
the exact texts, come from the library itself."""

import json
from pathlib import Path

import yaml

from hive_composer import library, shapes

OUT = Path(__file__).parents[1] / "data" / "bricks.json"

# id: (title, what it says, what to ask yourself)
WORDS = {
    "arm.trajectory_action": ("How the arm is moved", "If a robot's settings start the standard ROS program `joint_trajectory_controller` for the arm's joints, Hive can move the arm by sending it a path of joint positions.", "Does that program really take paths at `/<its name>/follow_joint_trajectory`?"),
    "arm.joint_state_broadcaster": ("How Hive sees the joints", "If a robot's settings start the standard program `joint_state_broadcaster`, the arm reports its joint positions on `/joint_states`.", "Does that program really publish on `/joint_states`?"),
    "move_arm": ("Move the arm to a named pose", "The arm goes to `folded`, `look_down` or `show` while the base stands still.", "Is that slow enough to stand next to it? The SO-101's file allows 10 rad/s per joint, so 10 percent is 1 rad/s, or 57 degrees per second."),
    "arm_step": ("One small arm correction", "The tool moves one short step while the base stands still.", "Are 2 cm and 5 degrees small enough for a first step? On the SO-101, 10 percent is 57 degrees per second."),
    "flight.px4_arm": ("Switch the motors on and off", "A PX4 drone arms when it gets the command `ARM_DISARM`.", "Is your drone on PX4 1.18? This holds for no other version."),
    "flight.px4_mode": ("Change the flight mode", "A PX4 drone changes its mode when it gets the command `DO_SET_MODE`.", "Same: PX4 1.18 only."),
    "flight.px4_odometry": ("Where the drone is", "PX4 sends its estimated position and speed in the message `ODOMETRY`.", "Is the link to Hive in the mode onboard, external vision or config? In other modes PX4 does not send this by itself."),
    "flight.px4_position_setpoint": ("Fly to a point", "In Offboard mode, PX4 follows position targets that Hive sends.", "Same: PX4 1.18 only."),
    "flight.px4_land": ("Land", "A PX4 drone lands when it gets the command `NAV_LAND`.", "Same: PX4 1.18 only."),
    "take_off": ("Take off", "Climb from the pad to a low hover.", "Is 0.5 m the right height for a first hover?"),
    "land": ("Land on the pad", "Fly over the own pad, land there and switch the motors off.", "Once PX4 takes over, it comes down at 0.7 m/s below 5 m, unless somebody changed that on the drone. Is that fine?"),
    "hold_flight": ("Hover in place", "Stay where it is. After the longest hover it lands.", "Is 120 s a good longest hover?"),
    "fly_step": ("One small flight correction", "One short step from the present place, then hover and look.", "Are 0.5 m and 30 degrees small enough?"),
    "fly_to": ("Fly to a place", "Fly to a hover point in checked steps.", "Is 0.25 m/s slow enough in your room?"),
    "move_aside_flight": ("Get out of the way", "Leave the path of another robot. A landed drone never moves aside. Not used in the first demo.", "Can wait, if you like."),
    "base.own_driver_twist_on_a_port_with_odometry": ("A self-made driver that talks to a port", "A program that takes speed commands, reports its own odometry and has a port and uses a library for ground vehicles is the driver of the base. This is how the Bunker looks.", "Could a program that is not the driver look the same? And what about a car that steers? One of the links is the Hunter, which is such a car. This is a weaker brick than the others: it knows a pattern, not a known program."),
    "base.own_driver_twist_to_wheel_commands": ("A self-made driver that commands the wheels", "A program that turns speed commands into wheel commands is the driver of the base. This is how the JPL rover looks.", "Same question. It was seen in one repository only."),
    "drive_step": ("One small drive correction", "Drive at this speed and turn rate for this time, then stop and look.", "Would you stand next to it?"),
    "hold": ("Stand still", "Stop and stay there.", "Nothing moves in this one."),
    "base.own_driver_twist": ("A self-made driver, known by its topic and a wheel setting", "The robot's own program takes speed commands on `cmd_vel`, `commands/velocity` or `control_vel`, and has a setting for its wheels.", "Could somebody hand in a car that steers? This brick takes it for a base that turns on the spot. The first test here wouldn't notice, only the tests of the driving skills turn."),
}

# The numbers a skill may reach, in plain words.
NUMBERS = {
    "move_arm": "10 percent of each joint's own speed limit",
    "arm_step": "10 percent of each joint's own speed limit, 2 cm, 5 degrees",
    "take_off": "0.5 m high, 0.2 m/s up, 0.5 m from walls, 0.75 m from the ceiling",
    "land": "0.25 m/s sideways, 0.2 m/s down until PX4 takes over the landing",
    "hold_flight": "120 s at most. In the test plan, the first hover in the air takes 10 s",
    "fly_step": "0.25 m/s sideways, 0.2 m/s up and down, 0.5 m, 30 degrees, 0.5 m from walls and floor, 0.75 m from the ceiling",
    "fly_to": "0.25 m/s sideways, 0.2 m/s up and down, 0.5 m from walls and floor, 0.75 m from the ceiling",
    "move_aside_flight": "the same as Fly to a place",
    "drive_step": "0.1 m/s, 0.3 rad/s (17 degrees per second), 2 s, 0.3 m, 45 degrees, 5 cm of free space around it",
}

# (address, title, why, the ids or the start of the ids)
GROUPS = [
    ("so101", "SO-101 arm", "Start here. Once these four are approved, Hive can offer two skills for a test. Before that, somebody also has to answer a few questions and make its launch file start the real motors, not the stand-ins.",
     ["arm.trajectory_action", "arm.joint_state_broadcaster", "move_arm", "arm_step"]),
    ("drone", "PX4 drone", "For PX4 1.18 only. Tried with a made-up drone and in simulation, never with the settings of a real one. Every skill except Land and Hover also needs a height limit on the drone.",
     ["flight.px4_arm", "flight.px4_mode", "flight.px4_odometry", "flight.px4_position_setpoint", "flight.px4_land", "land",
      "hold_flight", "fly_step", "fly_to", "move_aside_flight", "take_off"]),
    ("ground", "Bunker and JPL rover", "These give neither robot a skill yet, because other things are missing on both.",
     ["base.own_driver_twist_on_a_port_with_odometry", "base.own_driver_twist_to_wheel_commands", "drive_step", "hold"]),
    ("base", "More bases", "Wheels, odometry, docks and stops of other robots.", "base."),
    ("arm", "More arms", "Other ways to move an arm and to read it.", "arm."),
    ("gripper", "Grippers", "Open, close and switch on.", "gripper."),
    ("flight", "More drones", "Drones behind MAVROS or a program of their own.", "flight."),
    ("sensor", "Sensors", "Cameras, LiDARs, IMUs and satellite receivers.", "sensor."),
    ("skills", "More skills", "What the other robots may do once their bricks fit.", ""),
]


def place(where: dict) -> list[str]:
    first, last = where["lines"]
    repository = where["repository"].removesuffix(".git").rstrip("/")
    spot = f"#L{first}" if first == last else f"#L{first}-L{last}"
    return [f"{repository.split('/')[-1]}, line {first}", f"{repository}/blob/{where['commit']}/{where['file']}{spot}"]


def places(brick: dict) -> list[list[str]]:
    sources = ([brick["endpoint"]["source"]] if "endpoint" in brick else []) + brick["seen_in"]
    return [one for n, one in enumerate(map(place, sources)) if one not in [place(s) for s in sources[:n]]]


def entry(thing: dict) -> dict:
    brick = "recognizer" in thing
    title, says, ask = WORDS.get(thing["id"], (None, thing["what"] if brick else thing["card"]["description"], None))
    under = {key: value for key, value in thing.items() if key != "approved"}
    card = {
        "id": thing["id"],
        "kind": "brick" if brick else "skill",
        "title": title,
        "says": says,
        "ask": ask,
        "limits": NUMBERS.get(thing["id"]),
        "test": thing["safe_test"] if brick else thing["safe_test"]["what"],
        "code": places(thing) if brick else [],
        "hash": shapes.content_hash(thing),
        "exact": yaml.safe_dump(under, sort_keys=False, width=100, allow_unicode=False),
    }
    # An answer counts for the whole card, our plain texts too. An approval is no change.
    return card | {"shown": shapes.content_hash(card), "approved_by": thing["approved"]["by"] if shapes.is_approved(thing) else None}


def text() -> str:
    everything = library.load(drafts=True)
    left = {**everything.bricks, **everything.modules}
    groups = []
    for address, title, why, which in GROUPS:
        ids = which if isinstance(which, list) else [i for i in left if i.startswith(which)]
        groups.append({"id": address, "title": title, "why": why, "items": [entry(left.pop(i)) for i in ids]})
    return json.dumps({"groups": groups}, indent=1, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    OUT.write_text(text(), encoding="utf-8", newline="\n")
    print(f"{OUT} written")
