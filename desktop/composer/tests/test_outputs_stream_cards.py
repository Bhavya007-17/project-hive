"""Cards from made-up facts: what the code gives, and nothing more."""

import pytest

from hive_common import pages
from hive_composer import shapes
from hive_composer.outputs import stream_cards

SOURCE = {"kind": "code_line", "input": "code1", "file": "a.py", "lines": [1, 1], "quote": "x"}


def fact(ident, kind, value, **more):
    return {"id": ident, "kind": kind, "value": value, "status": "confirmed", "sources": [SOURCE]} | more


def build(*found, launch=(), matched=()):
    facts = {"robot": "R", "inputs": [{"id": "code1", "kind": "code", "path": ".", "content_hash": "sha256:" + "0" * 64}],
             "facts": list(found),
             "packages": [{"name": "lidar", "programs": [{"name": "a.py", "files": ["a.py"]}], "source": SOURCE}], "launch_nodes": list(launch), "unclear": [], "gaps": []}
    matches = {"robot": "R", "facts_hash": shapes.content_hash(facts), "library_hash": "sha256:" + "0" * 64,
               "drafts": False, "matches": list(matched), "unmatched": []}
    return stream_cards.build("rover-01", facts, matches)


def topic(ident, name, message_type, direction="publishes"):
    return fact(ident, "topic", name, message_type=message_type, direction=direction)


def status(card):
    return {field: one["status"] for one in card["field_status"] for field in one["fields"]}


def test_a_stream_of_the_code_gets_a_card_and_every_field_a_status():
    cards, missing = build(topic("scan.topic", "scan", "sensor_msgs/msg/LaserScan"),
                           fact("scan.frame", "frame", "laser", of="scan.topic"))
    card, = cards
    assert (card["kind"], card["topic"], card["frame"], card["stamp_means"]) == (
        "lidar_2d", "/rover_01/scan", "rover_01/laser", "unknown")
    said = status(card)
    assert said["topic"] == "confirmed" and said["rate_hz"] == said["mount"] == "unconfirmed"
    assert "rate_hz" not in card and not missing and pages.errors(card, "hive.stream_card/v1") == []


def test_a_gray_driver_and_a_color_model_never_prove_a_color():
    cards, _ = build(topic("down.topic", "down/image_raw", "sensor_msgs/msg/Image"),
                     fact("a.encoding", "encoding", "mono8", of="down.topic"),
                     fact("b.encoding", "encoding", "R8G8B8", of="down.topic"))
    card, = cards
    assert card["kind"] == "mono_camera" and "color" not in card["can_prove"]
    assert status(card)["encoding"] == "conflict" and "encoding" not in card


def test_a_color_that_only_the_tag_for_a_simulator_gives_is_no_proof_of_color():
    """The simulator's camera is not the robot's. A gray one is believed, because it claims less."""
    def camera(encoding):
        (card,), missing = build(topic("front.topic", "front/image_raw", "sensor_msgs/msg/Image"),
                                 fact("a.encoding", "encoding", encoding, of="front.topic", status="unconfirmed"))
        return card["kind"], "color" in card["can_prove"], len(missing)
    assert camera("R8G8B8") == ("other", False, 1)
    assert camera("L8") == ("mono_camera", False, 0)


FORMATS = {
    "color_camera": ["rgb8", "RGBA8", "bgr8", "bgra16", "bayer_rggb8", "yuv422", "yuv422_yuy2", "UYVY", "yuyv", "nv21", "nv24",
                     "R8G8B8", "B8G8R8", "R16G16B16"],
    "mono_camera": ["mono8", "mono16", "L8", "L16", "L_INT8", "L_INT16", "8UC1"],
    "depth_camera": ["16UC1", "32FC1", "R_FLOAT32"],
    "other": ["8UC3", "jpeg", ""],
}


@pytest.mark.parametrize("kind, encoding", [(kind, one) for kind, some in FORMATS.items() for one in some])
def test_each_picture_format_makes_the_camera_that_it_can_show(kind, encoding):
    (card,), _ = build(topic("front.topic", "front", "sensor_msgs/msg/Image"),
                       *([fact("a.encoding", "encoding", encoding, of="front.topic")] if encoding else []))
    assert card["kind"] == kind


@pytest.mark.parametrize("encoding, kind", [("mono16", "depth_camera"), ("16UC1", "depth_camera"), ("mono8", "mono_camera"),
                                            ("8UC1", "mono_camera")])
def test_a_depth_camera_may_send_its_depth_as_mono16(encoding, kind):
    """16 bits without a color hold a distance in mm. 8 bits are a picture of it to look at."""
    assert stream_cards._camera([fact("a.encoding", "encoding", encoding, of="d.topic")], "depth_camera") == kind


def test_a_picture_of_unknown_kind_and_a_topic_that_is_only_heard():
    cards, missing = build(topic("img.topic", "image", "sensor_msgs/msg/Image"),
                           topic("imu.topic", "imu/data", "sensor_msgs/msg/Imu", "subscribes"))
    assert [(card["kind"], card["can_prove"]) for card in cards] == [("other", [])]
    assert len(missing) == 2


def test_a_mavlink_message_that_the_code_waits_for_is_a_stream():
    cards, _ = build(fact("odometry.mavlink_message", "mavlink_message", "ODOMETRY", direction="subscribes"),
                     fact("command_long.mavlink_message", "mavlink_message", "COMMAND_LONG", direction="publishes"))
    assert [(card["kind"], card["mavlink_message"]) for card in cards] == [("odometry", "ODOMETRY")]


def by_mavlink(ident, level="L3"):
    """A match of a PX4 brick by one setting of the export."""
    endpoint = {"kind": "mavlink_message", "message_type": "MAV_CMD_NAV_LAND", "direction": "subscribes", "name": "COMMAND_LONG"}
    tried = [{"how": "structure", "brick": "flight.px4_land", "fits": level == "L3", "why": "x"}]
    return {"role": "base.land_command", "part": "base", "brick": "flight.px4_land", "level": level, "interface": [ident],
            "evidence": [SOURCE], "tried": tried, "reads": {}, "endpoint": endpoint, "why": "x"} | (
                {} if level == "L3" else {"gap": "match.base.land_command"})


@pytest.mark.parametrize("level, listens, cards", [("L3", False, 1), ("L3", True, 1), ("L1", False, 0)])
def test_a_robot_that_surely_speaks_mavlink_sends_one_heartbeat(level, listens, cards):
    found = [fact("land.parameter", "parameter", 0.6, name="MPC_LAND_SPEED")]
    if listens:
        found.append(fact("heartbeat.mavlink_message", "mavlink_message", "HEARTBEAT", direction="subscribes"))
    made, _ = build(*found, matched=[by_mavlink("land.parameter", level)])
    assert [(one["id"], one["kind"]) for one in made] == [("heartbeat", "robot_state")] * cards


@pytest.mark.parametrize("listens", [False, True])
def test_px4_sends_the_landed_state_wherever_it_sends_the_odometry(listens):
    """A program that waits for one of them changes nothing: the card stays one, and it belongs to the base."""
    found = [fact("height.parameter", "parameter", 3, name="EKF2_HGT_REF")]
    if listens:
        found.append(fact("landed.mavlink_message", "mavlink_message", "EXTENDED_SYS_STATE", direction="subscribes"))
    sends = by_mavlink("height.parameter")
    sends |= {"role": "base.flight_odometry", "brick": "flight.px4_odometry", "tried": [sends["tried"][0] | {"brick": "flight.px4_odometry"}],
              "endpoint": {"kind": "mavlink_message", "message_type": "mavlink/ODOMETRY", "direction": "publishes", "name": "ODOMETRY"}}
    made, _ = build(*found, matched=[sends])
    assert {one["mavlink_message"]: (one["kind"], one.get("part", "").partition("/")[2], one["can_prove"]) for one in made} == {
        "HEARTBEAT": ("robot_state", "base", []), "ODOMETRY": ("odometry", "base", ["pose"]),
        "EXTENDED_SYS_STATE": ("robot_state", "base", [])}
    assert len(made) == 3


def test_every_sensor_message_gets_a_card_and_battery_data_gets_none():
    cards, _ = build(topic("mag.topic", "imu/mag", "sensor_msgs/msg/MagneticField"),
                     topic("range.topic", "range", "sensor_msgs/msg/Range"),
                     topic("battery.topic", "battery", "sensor_msgs/msg/BatteryState"),
                     topic("joy.topic", "joy", "sensor_msgs/msg/Joy"))
    assert [(card["kind"], card["topic"]) for card in cards] == [("other", "/rover_01/imu/mag"),
                                                                ("other", "/rover_01/range")]


RENAME = SOURCE | {"file": "robot.launch.py", "lines": [9, 9]}


def driver(name, **more):
    """A launch node that runs the program of the package "lidar", whose code stands in a.py."""
    return {"what": "node", "package": "lidar", "program": "a.py", "name": name, "arguments": [], "renames": [],
            "settings": [], "source": RENAME} | more


def test_a_name_that_already_stands_in_the_robots_namespace_gets_no_second_one():
    cards, _ = build(topic("scan.topic", "/rover_01/scan", "sensor_msgs/msg/LaserScan"),
                     fact("scan.frame", "frame", "rover_01/laser", of="scan.topic"),
                     topic("other.topic", "/rover_011/imu", "sensor_msgs/msg/Imu"))
    assert [card["topic"] for card in cards] == ["/rover_01/scan", "/rover_01/rover_011/imu"]
    assert cards[0]["frame"] == "rover_01/laser"


def test_a_card_has_the_name_that_the_launch_file_gives_the_topic():
    scan = topic("scan.topic", "scan", "sensor_msgs/msg/LaserScan") | {"package": "lidar"}
    renamed = driver("front", renames=[{"from": "scan", "to": "front/scan", "source": RENAME}])
    cards, _ = build(scan, launch=[renamed, driver("back", namespace="back")])
    assert [card["topic"] for card in cards] == ["/rover_01/front/scan", "/rover_01/back/scan"]
    lines = {field: one["source"]["file"] for one in cards[0]["field_status"] for field in one["fields"] if "source" in one}
    assert (lines["topic"], lines["message_type"]) == ("robot.launch.py", "a.py")


def test_a_topic_of_a_driver_that_may_not_start_is_not_confirmed():
    scan = topic("scan.topic", "scan", "sensor_msgs/msg/LaserScan") | {"package": "lidar"}
    cards, _ = build(scan, launch=[driver("front", hangs_on=["use_lidar.parameter"])])
    assert [status(card)["topic"] for card in cards] == ["unconfirmed"]


def test_the_camera_info_belongs_to_the_picture_by_the_names_at_run_time():
    both = [topic("image.topic", "image_raw", "sensor_msgs/msg/Image"), topic("info.topic", "camera_info", "sensor_msgs/msg/CameraInfo")]
    cards, _ = build(*(one | {"package": "lidar"} for one in both), launch=[driver("eye", namespace="wrist")])
    assert [card["intrinsics_topic"] for card in cards if "intrinsics_topic" in card] == ["/rover_01/wrist/camera_info"]
