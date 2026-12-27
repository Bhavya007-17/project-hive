"""The scorer's rules on made-up positions. No simulation runs here."""

import json
import math
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
import xacro
from ament_index_python.packages import get_package_share_directory
from hive_sim_bringup import scorer
from hive_sim_bringup.scorer import Place, highest_speeds, in_home, on_deck, score, share_over_deck

LISTS = Path(__file__).resolve().parents[3] / "contracts" / "executive" / "lists.json"
MULE = Place(0.2, -0.3, 0.0, 0.4)
ON_DECK_Z_M = 0.2179 + 0.127 / 2


def on_mule(ahead_m, left_m, mule=MULE, z_m=ON_DECK_Z_M, turned=0.0):
    """A box at a place seen from the middle of the mule."""
    c, s = math.cos(mule.yaw_rad), math.sin(mule.yaw_rad)
    x, y = mule.x_m + c * ahead_m - s * left_m, mule.y_m + s * ahead_m + c * left_m
    return Place(x, y, z_m, mule.yaw_rad + turned)


def standing(box, mule=MULE):
    return [
        (10 + 0.02 * i, {"red_box": box, "mule_01": mule, "gray_box_1": Place(3, 1, 0.0635, 0)}) for i in range(101)
    ]


def failed(track):
    return [check.name for check in score(track) if not check.ok]


def moving(speed_mps=0.0, turn_radps=0.0, stops_at_s=9.0, yaw=0.0):
    """Two seconds of a thing that moves until it stops."""
    times = [0.02 * i for i in range(101)]
    return [(t, Place(speed_mps * min(t, stops_at_s), 0, 0, yaw + turn_radps * min(t, stops_at_s))) for t in times]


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


ON_THE_FLOOR = Place(3.0, 1.0, 0.0635, 0)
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
        return carried(mule) if mule.x_m > 1.5 else Place(1.6, -0.3, 0.0635, 0)

    assert failed(drive_home(red_box=dropped, gray_box=left_behind)) == NOT_DELIVERED


def test_each_rule_fails_alone():
    assert failed(standing(Place(0.5, 0.5, 0.0635, 0))) == ["red_box is on the mule's deck"]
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
        assert in_home(Place(x, y, 0.3, 0)) is inside, (x, y)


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
