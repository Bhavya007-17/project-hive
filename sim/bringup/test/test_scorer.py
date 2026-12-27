"""The scorer's rules on made-up positions. No simulation runs here."""

import json
import math
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
import xacro
from ament_index_python.packages import get_package_share_directory
from hive_sim_arena.true_places import Place
from hive_sim_bringup import scorer
from hive_sim_bringup.scorer import (
    feet_on_pad,
    highest_speeds,
    in_home,
    on_deck,
    score,
    score_hover,
    score_landing,
    share_over_deck,
)

LISTS = Path(__file__).resolve().parents[3] / "contracts" / "executive" / "lists.json"
MULE = Place(0.2, -0.3, 0.0, 0.4, 0.0)
ON_DECK_Z_M = 0.2179 + 0.127 / 2
ON_THE_FLOOR = Place(3.0, 1.0, 0.0635, 0.0, 0.0)


def on_mule(ahead_m, left_m, mule=MULE, z_m=ON_DECK_Z_M, turned=0.0):
    """A box at a place seen from the middle of the mule."""
    c, s = math.cos(mule.yaw_rad), math.sin(mule.yaw_rad)
    x, y = mule.x_m + c * ahead_m - s * left_m, mule.y_m + s * ahead_m + c * left_m
    return Place(x, y, z_m, mule.yaw_rad + turned, 0.0)


def standing(box, mule=MULE):
    return [(10 + 0.02 * i, {"red_box": box, "mule_01": mule, "gray_box_1": ON_THE_FLOOR}) for i in range(101)]


def failed(track):
    return [check.name for check in score(track) if not check.ok]


def moving(speed_mps=0.0, turn_radps=0.0, stops_at_s=9.0, yaw=0.0):
    """Two seconds of a thing that moves until it stops."""
    times = [0.02 * i for i in range(101)]
    return [(t, Place(speed_mps * min(t, stops_at_s), 0, 0, yaw + turn_radps * min(t, stops_at_s), 0)) for t in times]


def test_box_on_the_mule_in_the_home_square_is_delivered():
    assert failed(standing(on_mule(0.12, 0.0))) == []


def test_the_end_of_the_run_counts():
    def drive(start_x, end_x):
        track = []
        for i in range(151):  # drives for 1.5 s, then stands for 1.5 s
            mule = MULE._replace(x_m=start_x + (end_x - start_x) * min(1, i / 75))
            track.append((0.02 * i, {"red_box": on_mule(0.12, 0.0, mule), "mule_01": mule}))
        return track

    assert failed(drive(1.2, 0.2)) == []
    assert failed(drive(0.2, 1.2)) == ["red_box is in the home square"]


def drive_home(red_box, gray_box):
    """The mule drives home from x 2.2 in 3 s, then stands for 1.5 s. The boxes are given for each place of the mule."""
    track = []
    for i in range(226):
        mule = MULE._replace(x_m=2.2 - 2.0 * min(1, i / 150))
        track.append((0.02 * i, {"red_box": red_box(mule), "gray_box_1": gray_box(mule), "mule_01": mule}))
    return track


NOT_DELIVERED = ["red_box is in the home square", "red_box is on the mule's deck"]


def carried(mule):
    return on_mule(0.12, 0.0, mule)


def left_behind(mule):
    return ON_THE_FLOOR


def test_only_the_red_box_counts():
    assert failed(drive_home(red_box=carried, gray_box=left_behind)) == []
    assert failed(drive_home(red_box=left_behind, gray_box=carried)) == NOT_DELIVERED


def test_a_box_that_never_moved_is_not_delivered():
    assert failed(drive_home(red_box=left_behind, gray_box=left_behind)) == NOT_DELIVERED


def test_a_box_dropped_on_the_way_is_not_delivered():
    def dropped(mule):
        return carried(mule) if mule.x_m > 1.5 else ON_THE_FLOOR._replace(x_m=1.6, y_m=-0.3)

    assert failed(drive_home(red_box=dropped, gray_box=left_behind)) == NOT_DELIVERED


def test_each_rule_fails_alone():
    assert failed(standing(ON_THE_FLOOR._replace(x_m=0.5, y_m=0.5))) == ["red_box is on the mule's deck"]
    far = MULE._replace(x_m=2.2)
    assert failed(standing(on_mule(0.12, 0.0, far), far)) == ["red_box is in the home square"]
    track = standing(on_mule(0.12, 0.0))
    turning = [(t, places | {"mule_01": MULE._replace(yaw_rad=0.4 + 0.02 * (t - 12))}) for t, places in track]
    assert failed(turning) == ["mule_01 stands still"]
    sliding = [(t, places | {"red_box": on_mule(0.12 + 0.006 * (t - 12), 0.0)}) for t, places in track]
    assert failed(sliding) == ["red_box stands still"]


def test_the_middle_of_the_box_decides_about_the_home_square():
    for x, y, inside in (
        (0.99, -0.99, True),
        (-0.99, 0.99, True),
        (1.01, 0, False),
        (-1.01, 0, False),
        (0, 1.01, False),
        (0, -1.01, False),
    ):
        assert in_home(Place(x, y, 0.3, 0, 0)) is inside, (x, y)


@pytest.mark.parametrize("turned", [0.0, 0.3, math.pi / 4, 2.0])
def test_share_over_the_deck(turned):
    # A square whose middle is on an edge is halved, on a corner quartered, whichever way it is turned.
    assert share_over_deck(on_mule(0, 0, turned=turned), MULE) == pytest.approx(1)
    for sign in (1, -1):
        assert share_over_deck(on_mule(sign * 0.254, 0.05, turned=turned), MULE) == pytest.approx(0.5)
        assert share_over_deck(on_mule(0.05, sign * 0.254, turned=turned), MULE) == pytest.approx(0.5)
        assert share_over_deck(on_mule(sign * 0.254, 0.254, turned=turned), MULE) == pytest.approx(0.25)
    assert share_over_deck(on_mule(0.4, 0, turned=turned), MULE) == 0


def test_box_may_hang_over_the_edge_by_a_tenth():
    flush = 0.254 - 0.127 / 2
    assert on_deck(on_mule(flush + 0.0125, 0), MULE)
    assert not on_deck(on_mule(flush + 0.0129, 0), MULE)


def test_gap_between_deck_and_box():
    for gap, ok in ((0.0, True), (0.029, True), (0.031, False), (-0.031, False)):
        assert on_deck(on_mule(0, 0, z_m=ON_DECK_Z_M + gap), MULE) is ok, gap


def test_a_tilted_box_is_not_on_the_deck():
    # A box that leans on the edge of the deck or on the gripper can have the right height and the right place.
    for tilt, ok in ((0.0, True), (0.09, True), (0.11, False), (math.pi / 4, False)):
        assert on_deck(on_mule(0, 0)._replace(tilt_rad=tilt), MULE) is ok, tilt
        assert on_deck(on_mule(0, 0), MULE._replace(tilt_rad=tilt)) is ok, tilt
    leaning = on_mule(0.12, 0.0)._replace(tilt_rad=0.3)
    assert failed(standing(leaning)) == ["red_box is on the mule's deck"]
    assert "box tilted by 0.300 rad, mule by 0.000 rad" in score(standing(leaning))[1].text


def shaking(**swings):
    """Two seconds of a box on the deck that swings three times a second. swings: {value of Place: how far each way}."""
    box = on_mule(0.12, 0.0)
    track = standing(box)
    return [
        (
            t,
            places
            | {
                "red_box": box._replace(
                    **{k: getattr(box, k) + a * math.sin(6 * math.pi * t) for k, a in swings.items()}
                )
            },
        )
        for t, places in track
    ]


@pytest.mark.parametrize("value", ["x_m", "y_m", "z_m", "yaw_rad", "tilt_rad"])
def test_a_box_that_moves_in_one_way_only_is_not_still(value):
    assert failed(shaking(**{value: 0.002})) == ["red_box stands still"]


def test_places_too_far_apart_do_not_show_that_a_thing_stands_still():
    ends = [
        (10.0, {"red_box": on_mule(0.12, 0.0), "mule_01": MULE}),
        (11.0, {"red_box": on_mule(0.12, 0.0), "mule_01": MULE}),
    ]
    with pytest.raises(ValueError, match="no position for 1.00 s"):
        score(ends)
    track = standing(on_mule(0.12, 0.0))
    assert failed(track[::5]) == []  # every 0.1 s
    with pytest.raises(ValueError, match="no position for 0.12 s"):
        score(track[::6])
    assert failed(track[:1] + track[40:]) == []  # a gap before the last second does not matter


def test_still_looks_at_the_whole_last_second():
    assert highest_speeds(moving(0.004)) == pytest.approx((0.004, 0))
    assert highest_speeds(moving(0.4, stops_at_s=0.9))[0] == pytest.approx(0, abs=1e-9)
    assert highest_speeds(moving(0.4, stops_at_s=1.1))[0] == pytest.approx(0.4)


def test_turning_past_half_a_circle_is_no_jump():
    track = [
        (t, p._replace(yaw_rad=math.remainder(p.yaw_rad, math.tau))) for t, p in moving(0, 0.01, yaw=math.pi - 0.01)
    ]
    assert highest_speeds(track)[1] == pytest.approx(0.01)


def test_missing_data_is_an_error():
    track = standing(on_mule(0.12, 0.0))
    with pytest.raises(ValueError, match="at least 1.0 s"):
        score(track[-40:])
    with pytest.raises(ValueError, match="at least 1.0 s"):
        score([])
    with pytest.raises(ValueError, match="time does not go forward"):
        score([*track, track[-1]])
    with pytest.raises(ValueError, match="no position of red_box"):
        score([*track[:-1], (12.0, {"mule_01": MULE})])


PAD_Y_M = 2.75
FEET_DOWN_M = 0.134


def on_pad(ahead_m=0.0, left_m=0.0, yaw=0.0, z_m=FEET_DOWN_M, tilt=0.0):
    return Place(ahead_m, PAD_Y_M + left_m, z_m, yaw, tilt)


def drone(place, seconds=2.0):
    """place: gives the drone's place for a time in seconds."""
    return [(10 + 0.02 * i, {"drone_01": place(0.02 * i)}) for i in range(round(seconds / 0.02) + 1)]


def failed_landing(place):
    return [check.name for check in score_landing(drone(place)) if not check.ok]


def test_drone_that_comes_down_on_the_pad_has_landed():
    def comes_down(t):
        return on_pad(0.05, -0.08, z_m=max(FEET_DOWN_M, 0.4 - 0.4 * t))  # touches the pad after 0.7 s

    assert failed_landing(comes_down) == []


def test_each_rule_of_the_landing_fails_alone():
    assert failed_landing(lambda t: on_pad(left_m=-0.6)) == ["drone_01 has all feet on the pad"]
    assert failed_landing(lambda t: on_pad(z_m=0.3)) == ["drone_01 stands on the ground"]
    assert failed_landing(lambda t: on_pad(z_m=0.077, tilt=math.pi)) == ["drone_01 stands on the ground"]  # on its back
    assert failed_landing(lambda t: on_pad(tilt=0.2)) == ["drone_01 stands on the ground"]
    assert failed_landing(lambda t: on_pad(0.006 * t)) == ["drone_01 stands still"]
    assert failed_landing(lambda t: on_pad(yaw=0.02 * t)) == ["drone_01 stands still"]
    assert failed_landing(lambda t: on_pad(tilt=0.02 * t)) == ["drone_01 stands still"]


@pytest.mark.parametrize(("ahead", "left"), [(1, 0), (-1, 0), (0, 1), (0, -1)])
def test_all_four_feet_must_be_on_the_pad(ahead, left):
    # Seen from the middle a foot is 0.11 m ahead and 0.11 m to the side, and the pad ends at 0.5 m.
    assert feet_on_pad(on_pad(0.389 * ahead, 0.389 * left))
    assert not feet_on_pad(on_pad(0.391 * ahead, 0.391 * left))
    # Turned by an eighth of a circle one foot points straight at the edge, 0.156 m away.
    assert feet_on_pad(on_pad(0.344 * ahead, 0.344 * left, yaw=math.pi / 4))
    assert not feet_on_pad(on_pad(0.345 * ahead, 0.345 * left, yaw=math.pi / 4))


def test_hover_keeps_its_height_for_20_s():
    def height(t):
        return 2.25 + 0.19 * math.sin(t)

    assert score_hover(drone(lambda t: on_pad(z_m=height(t)), 24), begin_s=12, end_s=32).ok
    for wrong_m in (2.04, 2.46):  # for one moment only
        track = drone(lambda t: on_pad(z_m=wrong_m if 8 <= t < 8.02 else height(t)), 24)
        assert not score_hover(track, begin_s=12, end_s=32).ok
        assert score_hover(track, begin_s=12, end_s=32).text.startswith("20.000 s, at most 0.210 m from 2.25 m")


def test_hover_counts_only_between_begin_and_end():
    def flight(t):  # climbs for 5 s, hovers for 20 s, comes down
        return on_pad(z_m=min(2.25, 0.25 + 0.4 * t, max(0.25, 2.25 - 0.4 * (t - 25))))

    track = drone(flight, 30)
    assert score_hover(track, begin_s=15, end_s=35).ok
    assert not score_hover(track, begin_s=14, end_s=34).ok
    assert not score_hover(track, begin_s=16, end_s=36).ok
    assert not score_hover(track, begin_s=15, end_s=34.999).ok  # too short
    assert 35.032 - 15.032 < 20  # a computer's rounding must not count as too short
    assert score_hover(track, begin_s=15.032, end_s=35.032).ok


def test_hover_says_how_far_the_drone_went_to_the_side():
    track = drone(lambda t: on_pad(0.03 * t, 0.04 * t, z_m=2.25), 20)
    assert score_hover(track, begin_s=10, end_s=30).text.endswith("1.00 m to the side")


def test_missing_places_of_the_drone_are_an_error():
    track = drone(lambda t: on_pad(z_m=2.25), 24)
    with pytest.raises(ValueError, match="do not cover"):
        score_hover(track, begin_s=9, end_s=30)
    with pytest.raises(ValueError, match="do not cover"):
        score_hover(track, begin_s=15, end_s=35)
    with pytest.raises(ValueError, match="do not cover"):
        score_hover([], begin_s=15, end_s=35)
    with pytest.raises(ValueError, match="no position for 0.60 s"):
        score_hover(track[:400] + track[429:], begin_s=10, end_s=32)
    with pytest.raises(ValueError, match="no position of drone_01 at 10.0 s"):
        score_landing(standing(on_mule(0.12, 0.0)))
    with pytest.raises(ValueError, match="at least 1.0 s"):
        score_landing(track[-40:])


def test_margins_are_those_of_the_shared_list():
    margins = {row["value"]: row for row in rows(json.loads(LISTS.read_text(encoding="utf-8"))) if "start" in row}
    used = {
        "M-on": scorer.ON_GAP_M,
        "M-on-overlap": scorer.ON_OVERLAP,
        "M-still": scorer.STILL_MPS,
        "M-still-yaw": scorer.STILL_RADPS,
        "M-still-time": scorer.STILL_TIME_S,
    }
    assert {name: margins[name]["start"] for name in used} == used


def rows(thing):
    """Every table row that has a value, however deep it lies."""
    if isinstance(thing, dict) and isinstance(thing.get("value"), str):
        yield thing
    for part in thing.values() if isinstance(thing, dict) else thing if isinstance(thing, list) else ():
        yield from rows(part)


def test_feet_are_those_of_the_drone():
    file = Path(get_package_share_directory("drone_description")) / "urdf" / "drone.urdf.xacro"
    robot = ET.fromstring(xacro.process_file(str(file)).toxml())
    feet = [part for part in robot.iter("collision") if part.get("name", "").startswith("foot_")]
    places = {tuple(float(v) for v in foot.find("origin").get("xyz").split()[:2]) for foot in feet}
    f = scorer.FOOT_M
    assert places == {(f, f), (f, -f), (-f, f), (-f, -f)}


def test_deck_is_the_one_of_the_mule():
    file = Path(get_package_share_directory("mule_description")) / "urdf" / "mule.urdf.xacro"
    robot = ET.fromstring(xacro.process_file(str(file)).toxml())
    size = robot.find("link[@name='deck']/collision/geometry/box").get("size").split()
    height = robot.find("joint[@name='deck_joint']/origin").get("xyz").split()[2]
    assert [float(size[0]), float(size[1]), float(height)] == [
        scorer.DECK_SIZE_M,
        scorer.DECK_SIZE_M,
        scorer.DECK_HEIGHT_M,
    ]
