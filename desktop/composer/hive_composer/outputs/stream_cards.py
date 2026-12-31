"""composer.stream-cards: how to read each sensor stream of a robot. No AI model.

A field that the code does not give stands in no card; its name is listed as unconfirmed, to be read on the live robot.
A gray camera never gets "color". A topic that the code only listens to is not a stream of this robot.
"""

from __future__ import annotations

import re

from hive_common import pages

from .. import shapes
from .join_record import namespace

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
            match = role_of.get(fact["id"])
            _ros(cards, missing, robot_id, fact["value"], fact.get("message_type", ""), match, facts, fact)
        if fact["kind"] == "mavlink_message" and fact.get("direction") == "subscribes":
            _mavlink(cards, fact)
    for match in bound:  # a released driver sends it; the robot's code does not show the line
        endpoint = match.get("endpoint")
        if endpoint and endpoint["kind"] == "topic" and endpoint.get("direction") == "publishes":
            _ros(cards, missing, robot_id, endpoint["name"], endpoint.get("message_type", ""), match, facts, None)
    for name, kind in _listened(facts):
        if not any(card.get("topic", "").endswith("/" + name.strip("/")) for card in cards.values()):
            missing.append(f"The code listens to the {kind} topic {name}, and nothing shows what sends it: no card.")
    return [pages.check(card, "hive.stream_card/v1") for card in cards.values()], missing


def _listened(facts: dict):
    for fact in facts["facts"]:
        if fact["kind"] == "topic" and fact.get("direction") == "subscribes":
            if kind := KINDS.get(fact.get("message_type", "")):
                yield fact["value"], kind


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
    topic = f"{namespace(robot_id)}/{name.strip('/')}"
    if any(card.get("topic") == topic for card in cards.values()):
        return
    about = [one for one in facts["facts"] if fact and one.get("of") == fact["id"] and "hangs_on" not in one]
    encodings = {str(one["value"]) for one in about if one["kind"] == "encoding"}
    if kind == "camera":
        kind = _camera(encodings, ROLES.get(role), name)
        if kind == "other":
            missing.append(f"Nothing says whether the pictures of {name} are color, gray or depth.")
    sure = fact is not None and fact["status"] == "confirmed" and "hangs_on" not in fact
    values = {"topic": topic, "message_type": message_type}
    groups = [(["topic", "message_type"], "confirmed" if sure else "unconfirmed", fact["sources"][0] if sure else None)]

    def take(field: str, fact_kind: str, convert) -> None:
        found = [one for one in about if one["kind"] == fact_kind]
        said = {str(one["value"]) for one in found}
        if len(said) > 1:
            groups.append(([field], "conflict", None))
        elif found and (value := convert(found[0]["value"])) not in (None, ""):
            values[field] = value
            status = found[0]["status"]
            groups.append(([field], status, found[0]["sources"][0] if status == "confirmed" else None))

    take("frame", "frame", lambda value: f"{namespace(robot_id)[1:]}/{str(value).strip('/')}")
    take("rate_hz", "stream_rate", lambda value: value if isinstance(value, (int, float)) and value > 0 else None)
    if kind in ("color_camera", "mono_camera", "depth_camera", "other"):
        take("encoding", "encoding", str)
        if message_type.endswith("/Image"):
            values["compression"] = "none"
            groups.append((["compression"], "set_by_rule", fact["sources"][0]) if sure else
                          (["compression"], "unconfirmed", None))
        infos = [one["value"] for one in facts["facts"] if one["kind"] == "topic"
                 and one.get("message_type") == "sensor_msgs/msg/CameraInfo"
                 and one["value"].rsplit("/", 1)[0].strip("/") == name.rsplit("/", 1)[0].strip("/")]
        if len(set(infos)) == 1 and "{" not in infos[0]:
            values["intrinsics_topic"] = f"{namespace(robot_id)}/{infos[0].strip('/')}"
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


def _camera(encodings: set, role_kind: str | None, name: str) -> str:
    """Gray wins over color, because a gray camera that is called color would prove colors it never saw."""
    low = {one.lower() for one in encodings}
    if any(one.startswith("mono") or one in ("l8", "8uc1") for one in low):
        return "mono_camera"
    if low & {"16uc1", "32fc1", "mono16"} or role_kind == "depth_camera":
        return "depth_camera"
    if any(one.startswith(("rgb", "bgr", "r8g8b8", "b8g8r8", "yuv", "bayer")) for one in low):
        return "color_camera"
    return role_kind or "other"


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


def _ident(wanted: str, cards: dict) -> str:
    base = re.sub(r"[^a-z0-9_.]+", "_", wanted.lower()).strip("_.") or "stream"
    base = base if base[0].isalpha() else f"stream_{base}"
    ident, number = base, 1
    while ident in cards:
        number += 1
        ident = f"{base}_{number}"
    return ident
