"""Where the robot's own files do not fit together: a sensor frame that is nowhere on the robot, and pictures whose
format two files name differently. Only a person who knows the robot can say which file is right.
"""

import re
from difflib import get_close_matches

from . import startup

# The words of sensor_msgs/image_encodings and of the SDF camera format, by what the picture can show.
SHOWS = {"color": r"(rgb|bgr|bayer|yuv|uyvy|yuyv|nv2|r8g8b8|b8g8r8|r16g16b16).*", "gray": r"(mono|l_?(int)?(8|16)).*|8uc1",
         "depth": r"16uc1|32fc1|r_float32"}
SENSOR_DATA = re.compile(r"sensor_msgs/msg/(?!JointState|Joy)\w+")  # odometry and maps have frames that are no part of the robot


def shows(encoding: str) -> str | None:
    """color, gray or depth. None for a format that says neither, such as 8UC3."""
    return next((what for what, words in SHOWS.items() if re.fullmatch(words, encoding.lower())), None)


def formats(facts: dict, topic: dict) -> list[dict]:
    """What the pictures of this topic are. A format that only a tag for a simulator gives is none."""
    return [one for one in _said(facts, topic) if one["status"] == "confirmed"]


def _said(facts: dict, topic: dict) -> list[dict]:
    return [one for one in facts["facts"] if one["kind"] == "encoding" and one["of"] == topic["id"]]


def picture(facts: dict, topic: dict) -> str | None:
    """Two files that give the same picture formats which show different things."""
    named = {one["value"]: shows(one["value"]) for one in _said(facts, topic)}
    if len({what for what in named.values() if what}) < 2:
        return None
    words = " and ".join(f"{value} ({what})" for value, what in named.items() if what)
    return f"The files of the robot give {topic['value']} two formats: {words}."


def frame(facts: dict, topic: dict) -> str | None:
    """A sensor message whose frame has no place on the robot, so nobody knows where the sensor sits."""
    if not SENSOR_DATA.fullmatch(topic.get("message_type", "")):
        return None
    links = {one["value"] for one in facts["facts"] if one["kind"] == "link"}
    for one in facts["facts"]:
        if one["kind"] != "frame" or one["of"] != topic["id"] or one["status"] != "confirmed":
            continue
        if "parent" in one or one["value"] in links | _transformed(facts):  # a parent: the code broadcasts it itself
            continue
        near = get_close_matches(one["value"], sorted(links), n=3, cutoff=0.0)
        there = f"The nearest names there are {', '.join(near)}." if near else "It has no links."
        return f"{topic['value']} carries the frame {one['value']}, which is not in the robot model. {there}{unread(facts, 'link')}"
    return None


def unread(facts: dict, kind: str) -> str:
    """A model that is not expanded yet may have more than what was read."""
    more = any(one["id"].endswith(f".{kind}") for one in facts["unclear"]) or any(
        one["kind"] == kind and "hangs_on" in one for one in facts["facts"])
    return " A part of the model could not be read yet." if more else ""


def gaps(facts: dict) -> list[dict]:
    """One gap for each topic of the robot's own code that does not fit the rest."""
    found = []
    for topic in (one for one in facts["facts"] if one["kind"] == "topic" and one["direction"] == "publishes"):
        for what, text in (("frame", frame(facts, topic)), ("encoding", picture(facts, topic))):
            if text:
                found.append({"id": f"disagree.{topic['id']}.{what}", "kind": "conflict", "about": topic["value"], "text": text[:300],
                              "blocks": "nothing", "closed_by": "person", "source": topic["sources"][0]})
    return found


def _transformed(facts: dict) -> set[str]:
    """The frames that a static transform of the launch files puts on the robot."""
    frames = set()
    for node in startup.started(facts):
        words = node.get("arguments", [])
        if node.get("program") != "static_transform_publisher" or "hangs_on" in node or not words:
            continue
        frames.add(words[words.index("--child-frame-id") + 1] if "--child-frame-id" in words[:-1] else words[-1])
    return frames
