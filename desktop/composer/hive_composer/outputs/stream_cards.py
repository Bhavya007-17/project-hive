"""composer.stream-cards: how to read each sensor stream of a robot. No AI model.

A field that the code does not give stands in no card; its name is listed as unconfirmed, to be read on the live robot.
A gray camera never gets "color". A topic that the code only listens to is not a stream of this robot.
"""

from __future__ import annotations

import re

from hive_common import pages

from .. import shapes
from ..describe import disagree, startup
from .join_record import on_hive

KINDS = {  # message type: kind of stream; a picture gets its kind from its encoding or its role
    "sensor_msgs/msg/Image": "camera", "sensor_msgs/msg/CompressedImage": "camera",
    "sensor_msgs/msg/LaserScan": "lidar_2d", "sensor_msgs/msg/PointCloud2": "lidar_3d", "sensor_msgs/msg/Imu": "imu",
    "nav_msgs/msg/Odometry": "odometry", "sensor_msgs/msg/JointState": "joint_states",
    "sensor_msgs/msg/NavSatFix": "gps", "tf2_msgs/msg/TFMessage": "transforms",
}
# Not streams of their own: buttons of a gamepad and the lens values of a camera. Battery data is never read.
NO_STREAM = ("Joy", "CameraInfo", "BatteryState")
ROLES = {"sensor.color_image": "color_camera", "sensor.depth_image": "depth_camera", "base.stop_state": "robot_state"}
MAVLINK = {"ODOMETRY": "odometry", "LOCAL_POSITION_NED": "odometry", "HIGHRES_IMU": "imu", "SCALED_IMU": "imu",
           "ATTITUDE": "imu", "GPS_RAW_INT": "gps", "GLOBAL_POSITION_INT": "gps"}
# What PX4 1.18 sends without being asked (src/modules/mavlink/mavlink_main.cpp): the heartbeat on every link (line 2578), and
# the landed state on each link that carries the odometry (modes onboard, external vision and config, from line 1743).
PX4_SENDS, WITH_ODOMETRY = ("HEARTBEAT",), ("ODOMETRY", "EXTENDED_SYS_STATE")
# What shared perception may learn from a stream of this kind, as the example packages of contracts/ say it.
PROVES = {"color_camera": ["color", "class", "size", "pose", "presence"],
          "mono_camera": ["luminance", "class", "size", "pose", "presence"],
          "depth_camera": ["class", "size", "pose", "presence"], "lidar_3d": ["class", "pose", "size", "presence"],
          "lidar_2d": ["pose", "presence"], "odometry": ["pose"]}
CAMERA_FIELDS = ("encoding", "compression", "width_px", "height_px", "fov_h_rad", "fov_v_rad", "intrinsics_topic", "pairs_with")
EVERY = ("frame", "mount", "rate_hz", "bytes_per_s", "stamp_means", "stamp_delay_s")
EXTRA = {"color_camera": CAMERA_FIELDS, "mono_camera": CAMERA_FIELDS, "depth_camera": (*CAMERA_FIELDS, "range_min_m",
         "range_max_m"), "lidar_2d": ("range_min_m", "range_max_m"), "lidar_3d": ("range_min_m", "range_max_m")}


def build(robot_id: str, facts: dict, matches: dict) -> tuple[list[dict], list[str]]:
    """(hive.stream_card/v1 cards, sentences about streams that got no card or no kind)."""
    shapes.check_against(matches, facts)
    cards: dict[str, dict] = {}
    missing: list[str] = []
    bound = [match for match in matches["matches"] if shapes.binds(match) and match["brick"]]
    role_of = {ident: match for match in bound for ident in match["interface"]}
    for fact in facts["facts"]:
        if fact["kind"] == "topic" and fact.get("direction") == "publishes":
            for name, one in _running(facts, fact):
                _ros(cards, missing, robot_id, name, fact.get("message_type", ""), role_of.get(fact["id"]), facts, one)
        if fact["kind"] == "mavlink_message" and fact.get("direction") == "subscribes":
            _mavlink(cards, fact)
    for match in bound:  # a released driver sends it; the robot's code does not show the line
        endpoint = match.get("endpoint")
        if endpoint and endpoint["kind"] == "topic" and endpoint.get("direction") == "publishes":
            _ros(cards, missing, robot_id, endpoint["name"], endpoint.get("message_type", ""), match, facts, None)
        if endpoint and endpoint["kind"] == "mavlink_message":
            for name in (*PX4_SENDS, *(WITH_ODOMETRY if endpoint["name"] == "ODOMETRY" else ())):
                _sent_by_px4(cards, f"{robot_id}/{match['part']}", name)
    for name, kind in _listened(facts):
        if not any(card.get("topic", "").endswith("/" + name.strip("/")) for card in cards.values()):
            missing.append(f"The code listens to the {kind} topic {name}, and nothing shows what sends it: no card.")
    return [pages.check(card, "hive.stream_card/v1") for card in cards.values()], missing


def _running(facts: dict, topic: dict) -> list[tuple[str, dict]]:
    """Each name that this topic has when the robot runs, and the topic with what the name hangs on and where it stands.

    When nobody knows which program sends it, or no launch file starts that program, the name of the code is not sure."""
    nodes = startup.nodes_of(facts, topic)
    if not nodes:
        unsure = {"status": "unconfirmed"} if nodes is None or facts["launch_nodes"] else {}
        return [(topic["value"], topic | unsure)]
    return [(one.value, {**topic, "sources": list(one.sources)} | ({"hangs_on": list(one.hangs_on)} if one.hangs_on else {}))
            for one in startup.names_of(facts, topic)]


def _listened(facts: dict):
    for fact in facts["facts"]:
        if fact["kind"] == "topic" and fact.get("direction") == "subscribes":
            if kind := KINDS.get(fact.get("message_type", "")):
                yield from ((name, kind) for name, _ in _running(facts, fact))


def _ros(cards: dict, missing: list, robot_id: str, name: str, message_type: str, match, facts: dict,
         fact: dict | None) -> None:
    role = match["role"] if match else ""
    kind = KINDS.get(message_type) or ROLES.get(role)
    if not kind and message_type.startswith("sensor_msgs/msg/") and message_type.rpartition("/")[2] not in NO_STREAM:
        kind = "other"  # a sensor stream that the list of kinds has no word for
    if not kind:
        return
    if "{" in name or name.startswith("~"):
        missing.append(f"The name of the {kind} topic {name} is not settled: no card.")
        return
    topic = on_hive(robot_id, name)
    if any(card.get("topic") == topic for card in cards.values()):
        return
    about = [one for one in facts["facts"] if fact and one.get("of") == fact["id"] and "hangs_on" not in one]
    if kind == "camera":
        kind = _camera([one for one in about if one["kind"] == "encoding"], ROLES.get(role))
        if kind == "other":
            missing.append(f"Nothing says whether the pictures of {name} are color, gray or depth.")
    sure = fact is not None and fact["status"] == "confirmed" and "hangs_on" not in fact
    values = {"topic": topic, "message_type": message_type}
    groups = [([field], "confirmed" if sure else "unconfirmed", fact["sources"][at] if sure else None)
              for field, at in (("topic", -1), ("message_type", 0))]  # the last source is the rename, when there is one

    def take(field: str, fact_kind: str, convert) -> None:
        found = [one for one in about if one["kind"] == fact_kind]
        said = {str(one["value"]) for one in found}
        if len(said) > 1:
            groups.append(([field], "conflict", None))
        elif found and (value := convert(found[0]["value"])) not in (None, ""):
            values[field] = value
            status = found[0]["status"]
            groups.append(([field], status, found[0]["sources"][0] if status == "confirmed" else None))

    take("frame", "frame", lambda value: on_hive(robot_id, str(value))[1:])
    take("rate_hz", "stream_rate", lambda value: value if isinstance(value, (int, float)) and value > 0 else None)
    if kind in ("color_camera", "mono_camera", "depth_camera", "other"):
        take("encoding", "encoding", str)
        if message_type.endswith("/Image"):
            values["compression"] = "none"
            groups.append((["compression"], "set_by_rule", fact["sources"][0]) if sure else
                          (["compression"], "unconfirmed", None))
        infos = {info for one in facts["facts"] if one["kind"] == "topic"
                 and one.get("message_type") == "sensor_msgs/msg/CameraInfo" for info, _ in _running(facts, one)
                 if info.rpartition("/")[0].strip("/") == name.rpartition("/")[0].strip("/")}
        if len(infos) == 1 and "{" not in min(infos):
            values["intrinsics_topic"] = on_hive(robot_id, min(infos))
            groups.append((["intrinsics_topic"], "unconfirmed", None))
    values["stamp_means"] = "unknown"
    ident = _ident(match["part"] if match else fact["id"].rpartition(".")[0], cards)
    card = {"id": ident, "kind": kind, **values, "can_prove": PROVES.get(kind, [])}
    if match and re.fullmatch(r"[a-z][a-z0-9_]*", match["part"]):
        card["part"] = f"{robot_id}/{_part(match)}"
    cards[ident] = card | {"field_status": _status(groups, kind, values)}


def _part(match: dict) -> str:
    """A sensor is its own part, named after its role, so that each has one frame. The pictures of a camera and its
    lens values are one part, `camera`."""
    if match["part"] != "sensor":
        return match["part"]
    word = match["role"].partition(".")[2]
    return "camera" if word in ("color_image", "depth_image", "camera_info") else word


def _camera(encodings: list[dict], role_kind: str | None) -> str:
    """Gray wins over color, because a gray camera that is called color would prove colors it never saw.

    Color and depth need an encoding that is confirmed: the tag for a simulator tells of the simulator's camera.
    """
    gray = [str(one["value"]) for one in encodings if disagree.shows(str(one["value"])) == "gray"]
    if gray and not (role_kind == "depth_camera" and all("16" in one for one in gray)):  # 16 bits can be a distance
        return "mono_camera"
    sure = {disagree.shows(str(one["value"])) for one in encodings if one["status"] == "confirmed"}
    if "depth" in sure or role_kind == "depth_camera":
        return "depth_camera"
    return "color_camera" if "color" in sure else role_kind or "other"


def _status(groups: list, kind: str, values: dict) -> list[dict]:
    """Every field of the card and every field that it could have gets a status."""
    listed = [{"fields": fields, "status": status} | ({"source": source} if source else {})
              for fields, status, source in groups]
    named = {field for fields, _, _ in groups for field in fields}
    rest = [field for field in (*EVERY, *EXTRA.get(kind, ())) if field not in named]
    return listed + ([{"fields": rest, "status": "unconfirmed"}] if rest else [])


def _mavlink(cards: dict, fact: dict) -> None:
    name = fact["value"]
    if name.endswith("_ACK") or not re.fullmatch(r"[A-Z][A-Z0-9_]*", name):
        return
    if any(card.get("mavlink_message") == name for card in cards.values()):
        return
    kind = MAVLINK.get(name, "robot_state")
    sure = fact["status"] == "confirmed" and "hangs_on" not in fact
    group = (["mavlink_message"], "confirmed" if sure else "unconfirmed", fact["sources"][0] if sure else None)
    ident = _ident(name.lower(), cards)
    values = {"mavlink_message": name, "stamp_means": "unknown"}
    cards[ident] = {"id": ident, "kind": kind, **values, "can_prove": PROVES.get(kind, []),
                    "field_status": _status([group], kind, values)}


def _sent_by_px4(cards: dict, part: str, name: str) -> None:
    """No line of the robot's code shows that PX4 sends it. So the card is like the one of
    contracts/package/examples/stream_card--drone-heartbeat.json: the running drone confirms it."""
    for card in cards.values():
        if card.get("mavlink_message") == name:  # a program of the robot waits for it
            card.setdefault("part", part)
            return
    kind, ident = MAVLINK.get(name, "robot_state"), _ident(name.lower(), cards)
    values = {"mavlink_message": name, "stamp_means": "arrival_at_desktop"}
    cards[ident] = {"id": ident, "kind": kind, **values, "part": part, "can_prove": PROVES.get(kind, []),
                    "field_status": _status([(list(values), "unconfirmed", None)], kind, values)}


def _ident(wanted: str, cards: dict) -> str:
    base = re.sub(r"[^a-z0-9_.]+", "_", wanted.lower()).strip("_.") or "stream"
    base = base if base[0].isalpha() else f"stream_{base}"
    ident, number = base, 1
    while ident in cards:
        number += 1
        ident = f"{base}_{number}"
    return ident
