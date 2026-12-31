"""Cards from made-up facts: what the code gives, and nothing more."""

from hive_common import pages
from hive_composer import shapes
from hive_composer.outputs import stream_cards

SOURCE = {"kind": "code_line", "input": "code1", "file": "a.py", "lines": [1, 1], "quote": "x"}


def fact(ident, kind, value, **more):
    return {"id": ident, "kind": kind, "value": value, "status": "confirmed", "sources": [SOURCE]} | more


def build(*found):
    facts = {"robot": "R", "inputs": [{"id": "code1", "kind": "code", "path": ".", "content_hash": "sha256:" + "0" * 64}],
             "packages": [], "facts": list(found), "launch_nodes": [], "unclear": [], "gaps": []}
    matches = {"robot": "R", "facts_hash": shapes.content_hash(facts), "library_hash": "sha256:" + "0" * 64,
               "drafts": False, "matches": [], "unmatched": []}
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


def test_a_picture_of_unknown_kind_and_a_topic_that_is_only_heard():
    cards, missing = build(topic("img.topic", "image", "sensor_msgs/msg/Image"),
                           topic("imu.topic", "imu/data", "sensor_msgs/msg/Imu", "subscribes"))
    assert [(card["kind"], card["can_prove"]) for card in cards] == [("other", [])]
    assert len(missing) == 2


def test_a_mavlink_message_that_the_code_waits_for_is_a_stream():
    cards, _ = build(fact("odometry.mavlink_message", "mavlink_message", "ODOMETRY", direction="subscribes"),
                     fact("command_long.mavlink_message", "mavlink_message", "COMMAND_LONG", direction="publishes"))
    assert [(card["kind"], card["mavlink_message"]) for card in cards] == [("odometry", "ODOMETRY")]


def test_every_sensor_message_gets_a_card_and_battery_data_gets_none():
    cards, _ = build(topic("mag.topic", "imu/mag", "sensor_msgs/msg/MagneticField"),
                     topic("range.topic", "range", "sensor_msgs/msg/Range"),
                     topic("battery.topic", "battery", "sensor_msgs/msg/BatteryState"),
                     topic("joy.topic", "joy", "sensor_msgs/msg/Joy"))
    assert [(card["kind"], card["topic"]) for card in cards] == [("other", "/rover_01/imu/mag"),
                                                                ("other", "/rover_01/range")]
