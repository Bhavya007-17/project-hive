"""What a robot can do right now, read from its approved package, its record and its heartbeat."""

from .types import Card

# Why a skill of the package may not be used, by its state in the list package:skill_state.
_NOT_USABLE = {"paused": "is paused: the robot changed after the approval", "taken_away": "failed its live test",
               "blocked": "is blocked by a gap"}


def card(record: dict, package: dict, heartbeat: dict | None) -> Card:
    """The card of a robot. Raises ValueError for a robot with `no_commands`: Hive may only read it."""
    robot_id = record["robot_id"]
    if record.get("no_commands"):
        raise ValueError(f"{robot_id} takes no commands, so it gets no card.")
    off = {entry["skill"] for entry in record.get("paused", [])}
    off |= {entry["skill"] for entry in (heartbeat or {}).get("skills_off", [])}
    return Card(
        robot_id=robot_id,
        body=package["body"],
        skills=frozenset(s["skill"] for s in package["skills"] if s["state"] == "tested" and s["skill"] not in off),
        streams={stream["id"]: stream for stream in package["streams"]},
        package_hash=package["package_hash"],
        version=package["version"],
        package=package,
    )


def has_color(card: Card) -> bool:
    """True when one of its streams can prove a color."""
    return any("color" in stream.get("can_prove", []) for stream in card.streams.values())


def is_drone(card: Card) -> bool:
    return card.body == "multirotor"


def part(card: Card, name: str) -> str | None:
    """The id of a part, for example "deck" gives "mule-01/deck". None when the robot has no such part."""
    wanted = f"{card.robot_id}/{name}"
    return next((p["id"] for p in card.package["parts"] if p["id"] == wanted), None)


def skill_missing(card: Card, skill: str) -> str | None:
    """Why the robot cannot use a skill, as a sentence. None when it can."""
    if skill in card.skills:
        return None
    states = {s["skill"]: s["state"] for s in card.package["skills"]}
    if skill not in states:
        return f"It has no skill {skill}."
    if states[skill] == "tested":
        return f"Its skill {skill} is paused."
    return f"Its skill {skill} {_NOT_USABLE.get(states[skill], 'is not tested yet')}."
