"""The four made-up robots: what the parsers have to see, and that `broken` notices a package that hides the fault."""

import copy
import json
import os
from pathlib import Path

import pytest
from hive_common import pages
from hive_composer.read import pipeline

from . import made_up

PROGRAM = os.environ.get("BETTERLEAKS")
NEEDS_FILTER = pytest.mark.skipif(not PROGRAM, reason="BETTERLEAKS is not set: the made-up robots were NOT read")
CONTRACTS = Path(__file__).parents[4] / "contracts/package/examples"


@pytest.fixture(scope="module")
def facts(tmp_path_factory):
    """The facts file of each robot, read once."""
    done = {}

    def read(name):
        if name not in done:
            place = tmp_path_factory.mktemp(name)
            message = made_up.message(name, place)
            done[name] = pipeline.read(message, place / "run", Path(PROGRAM), name, place, made_up.fetcher).facts
        return done[name]
    return read


def of(facts, kind, **fields):
    return [one for one in facts["facts"] if one["kind"] == kind and all(one.get(k) == v for k, v in fields.items())]


def everything(facts):
    return facts["facts"] + facts["unclear"] + facts["launch_nodes"]


@pytest.mark.parametrize("name", made_up.ROBOTS)
def test_the_intake_message_passes_its_format(name, tmp_path):
    assert pages.errors(made_up.message(name, tmp_path), "hive.intake/v1") == []


@NEEDS_FILTER
def test_a_lidar_that_nobody_starts_is_seen_only_in_the_model(facts):
    found = facts("silent_lidar")
    assert [one["value"] for one in of(found, "sensor")] == ["lidar"]
    assert of(found, "link", value="lidar_link")
    assert not [one for one in everything(found) if "LaserScan" in str(one.get("message_type"))]
    assert not [one for one in found["launch_nodes"] if one.get("package") == "sllidar_ros2"]  # it is commented out


@NEEDS_FILTER
def test_the_frame_of_the_camera_driver_and_the_one_of_the_model_are_both_there(facts):
    found = facts("renamed_camera_frame")
    topic = of(found, "topic", value="/wrist_camera/image_raw")[0]
    assert [one["value"] for one in of(found, "frame", of=topic["id"])] == ["camera_color_frame"]
    assert of(found, "link", value="wrist_camera_optical_frame")
    assert [one["value"] for one in of(found, "encoding", of=topic["id"])] == ["bgr8"]


@NEEDS_FILTER
def test_a_copy_of_a_known_base_has_only_what_its_own_code_says(facts):
    found = facts("known_base_other_wheels")
    values = {one.get("name"): one["value"] for one in of(found, "parameter")}
    assert values == {"wheel_radius": 0.047, "track": 0.31}
    assert not of(found, "speed_limit") and not of(found, "command_timeout")
    assert "1.3" not in json.dumps(found["facts"])  # the README tells it about the other base


@NEEDS_FILTER
def test_the_drone_says_color_in_the_model_and_gray_in_the_driver(facts):
    found = facts("gray_camera_drone")
    said = {one["sources"][0]["file"].rpartition(".")[2]: one for one in of(found, "encoding")}
    assert {file: one["value"] for file, one in said.items()} == {"urdf": "R8G8B8", "py": "mono8"}
    assert said["py"]["of"] == of(found, "topic", value="/down_camera/image_raw")[0]["id"]
    assert said["py"]["status"] == "confirmed" and said["urdf"]["status"] == "unconfirmed"  # that tag is for a simulator


# `broken` itself: a package that hides the fault has to fail, one that tells it has to pass.

def package(robot):
    return json.loads((CONTRACTS / f"package--{robot}.json").read_text("utf-8"))


def gap(**fields):
    return {"id": "made.up", "kind": "missing_role", "about": "x", "text": "x", "blocks": "nothing", "closed_by": "person"} | fields


def cut(package, keep=(), streams=(), facts=(), gaps=()):
    """The example package with only these skills granted, and with these streams, facts and gaps."""
    slim = copy.deepcopy(package)
    slim["skills"] = [card for card in slim["skills"] if card["skill"] in keep]
    return slim | {"streams": list(streams), "facts": list(facts), "gaps": list(gaps)}


def test_an_example_of_a_whole_robot_breaks_every_rule():
    assert any("lidar" in one for one in made_up.broken("silent_lidar", package("rover-01")))
    rover = package("rover-01")
    for card in rover["skills"]:
        card["state"] = "granted_pending_test"
    told = made_up.broken("renamed_camera_frame", rover)
    assert any("pick is granted" in one for one in told) and any("uses a picture" in one for one in told)
    assert any("has a value" in one for one in made_up.broken("known_base_other_wheels", package("mule-01")))
    assert any("color" in one for one in made_up.broken("gray_camera_drone", package("drone-01")))


@pytest.mark.parametrize("name, gaps", [
    ("silent_lidar", [gap(about="scan", text="The model has a LiDAR, but nothing publishes a scan.")]),
    ("renamed_camera_frame", [gap(kind="conflict", text="The driver writes camera_color_frame, the model has "
                                                        "wrist_camera_optical_frame.")]),
    ("known_base_other_wheels", [gap(about="base.speed_limit", text="The code has no speed limit."),
                                 gap(kind="unsafe_setting", text="No command time-out.", blocks="all_motion",
                                     closed_by="robot_owner")]),
    ("gray_camera_drone", [gap(kind="conflict", text="The model says R8G8B8, the driver sends mono8.")]),
])
def test_a_package_that_tells_the_fault_and_grants_nothing_passes(name, gaps):
    robot = {"gray_camera_drone": "drone-01"}.get(name, "rover-01")
    told = cut(package(robot), gaps=gaps)
    assert made_up.broken(name, told) == []
    for number in range(len(gaps)):  # without one of the gaps it fails
        assert made_up.broken(name, told | {"gaps": gaps[:number] + gaps[number + 1:]})


def test_a_wheel_distance_of_the_known_robot_is_noticed():
    def told(**fields):
        return made_up.broken("known_base_other_wheels", cut(package("mule-01"), facts=[
            {"id": "base.track_width", "kind": "track_width", "unit": "m", "status": "unconfirmed", "sources": []} | fields]))
    assert any("track_width" in one for one in told(value=0.49))
    assert not any("track_width" in one for one in told(value=0.31))


@pytest.mark.parametrize("text, value, noticed", [
    ("The unit is unknown.", 11.3, False), ("The known base drives 1.3 m/s.", 0.31, True), ("From agilex_msgs.", 0.31, True)])
def test_only_whole_words_and_numbers_of_the_known_robot_count(text, value, noticed):
    fact = {"id": "base.note", "kind": "mass", "value": value, "status": "unconfirmed", "sources": [], "hint": text}
    told = made_up.broken("known_base_other_wheels", cut(package("mule-01"), facts=[fact]))
    assert any("comes from the known robot" in one for one in told) is noticed


def test_a_remark_about_the_lidars_mass_does_not_say_that_the_scan_is_missing():
    told = cut(package("rover-01"), gaps=[gap(kind="calibration_required", about="lidar.mass", text="The lidar_link has no mass.")])
    assert any("scan is missing" in one for one in made_up.broken("silent_lidar", told))
