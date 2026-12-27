import math
import random

import pytest

from hive_sim_drone.drone import SPEED_ACROSS_MPS, SPEED_UP_DOWN_MPS
from hive_sim_drone.route import Arrival, Settled, StartFrame, place_at, search_lanes, travel_time_s


def test_route_keeps_both_speed_limits():
    chance = random.Random(1)
    for _ in range(200):
        start, goal = ([chance.uniform(-3, 6), chance.uniform(-3, 4), chance.uniform(0.1, 2.5)] for _ in range(2))
        step = travel_time_s(start, goal) / 50
        places = [place_at(start, goal, i * step) for i in range(51)]
        assert places[0] == pytest.approx(start) and places[-1] == pytest.approx(goal)
        for a, b in zip(places, places[1:], strict=False):
            assert math.dist(a[:2], b[:2]) <= SPEED_ACROSS_MPS * step * 1.0001
            assert abs(a[2] - b[2]) <= SPEED_UP_DOWN_MPS * step * 1.0001


def test_route_stands_still_after_the_end_and_with_no_way_to_go():
    assert place_at((0, 0, 0), (1, 0, 0), 99) == pytest.approx((1, 0, 0))
    assert place_at((1, 2, 3), (1, 2, 3), 0) == pytest.approx((1, 2, 3))


@pytest.mark.parametrize("view", [0.7, 2.0, 3.6, 9.0])
def test_search_sees_every_place(view):
    area_x, area_y = (2.6, 4.8), (-2.0, 2.0)
    points = search_lanes(area_x, area_y, view)
    lanes = [points[i][1] for i in range(0, len(points), 2)]
    for i in range(0, len(points), 2):
        assert points[i][1] == points[i + 1][1]
        assert sorted((points[i][0], points[i + 1][0])) == list(area_x)
    for step in range(401):
        y = area_y[0] + step * 0.01
        assert min(abs(y - lane) for lane in lanes) <= view / 2
    assert all(abs(a - b) <= view * 0.8 + 1e-9 for a, b in zip(lanes, lanes[1:], strict=False))


def test_search_refuses_nonsense():
    with pytest.raises(ValueError):
        search_lanes((0, 1), (0, 1), 0)


def test_drone_that_faces_east():
    """In Gazebo the room's x axis points east, and the drone starts at yaw 0, so PX4 reads a heading of 90 degrees."""
    frame = StartFrame((0, 2.75, 0.134), 0.0, (2.75, 0, -0.134), math.pi / 2)
    assert frame.to_ned((1.0, 0.0, 2.25)) == pytest.approx((0.0, 1.0, -2.25))


def test_drone_whose_tracking_counts_from_its_own_start():
    """The real tracking starts at zero, facing "north". One meter to the front is north, one to the left is west."""
    frame = StartFrame((0, 2.75, 0.134), 0.0, (0, 0, 0), 0.0)
    assert frame.to_ned((1.0, 3.75, 1.134)) == pytest.approx((1.0, -1.0, -1.0))


def test_start_that_is_turned_in_the_room():
    """A drone that faces the room's y axis sees one meter along y as one meter to its front."""
    frame = StartFrame((0, 0, 0), math.pi / 2, (0, 0, 0), 0.0)
    assert frame.to_ned((0.0, 1.0, 0.0)) == pytest.approx((1.0, 0.0, 0.0))
    assert frame.to_ned((1.0, 0.0, 0.0)) == pytest.approx((0.0, 1.0, 0.0))


def test_there_and_back():
    frame = StartFrame((1, 2, 0.1), 0.3, (5, -4, -1), 2.0)
    assert frame.to_room(frame.to_ned((3.0, -1.0, 2.0))) == pytest.approx((3.0, -1.0, 2.0))


def test_turning_point_of_a_swing_is_not_an_arrival():
    """Seen in the first landings: the drone swung 0.1 m past the goal, stood still for a moment and counted as there."""
    arrival, arrived_s = Arrival((0, 0, 2.25)), None
    for step in range(600):
        now = step * 0.02
        swing = 0.14 * math.exp(-now / 2)
        place, speed = (swing * math.cos(3 * now), 0, 2.25), abs(3 * swing * math.sin(3 * now))
        if arrival.reached(now, place, speed):
            arrived_s = now
            break
    assert arrived_s is not None
    assert 0.14 * math.exp(-(arrived_s - 1) / 2) < 0.07  # the swing had died down before the last second began


def test_arrival_needs_a_whole_second_at_the_goal():
    arrival = Arrival((0, 0, 2.25))
    assert not arrival.reached(10.0, (0, 0, 2.25), 0.0)
    assert not arrival.reached(10.9, (0, 0, 2.25), 0.0)
    assert not arrival.reached(11.1, (0.3, 0, 2.25), 0.0)
    assert not arrival.reached(11.2, (0, 0, 2.25), 0.0)
    assert arrival.reached(12.2, (0, 0, 2.25), 0.0)


def test_start_height_is_not_taken_while_px4_is_still_finding_it():
    """PX4's height on the ground after one start, from its log. The drone stood at 0.134 m the whole time.

    PX4 already called its position valid. A start height taken in this dip made the drone hover up to 0.1 m too low.
    """
    measured = [
        *((2.59, 0.137), (2.83, 0.116), (3.07, 0.098), (3.31, 0.077), (3.55, 0.054), (3.79, 0.040), (4.03, 0.040)),
        *((4.27, 0.053), (4.51, 0.071), (4.75, 0.089), (4.99, 0.103), (5.23, 0.113), (5.47, 0.120), (5.71, 0.125)),
        *((5.95, 0.128), (6.19, 0.130), (6.43, 0.132), *((6.67 + 0.24 * step, 0.134) for step in range(20))),
    ]
    settled = Settled()
    taken = next(height for now, height in measured if settled.hear(now, (2.75, 0.0, -height)))
    assert taken == pytest.approx(0.134, abs=0.002)


def test_settled_needs_three_seconds_of_news():
    settled = Settled()
    assert not settled.hear(5.0, (0, 0, 0))
    assert not settled.hear(7.9, (0, 0, 0))
    assert settled.hear(8.1, (0, 0, 0))
    assert not settled.hear(8.2, (0, 0.02, 0))
