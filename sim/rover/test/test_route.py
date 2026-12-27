"""The ways to the red box and to the mule in 200 rooms, with a pretend rover that moves exactly as told."""

import math
import random
from pathlib import Path

import pytest
import yaml
from ament_index_python.packages import get_package_share_directory
from hive_sim_arena.rooms import BOX_SIZE_M, ROVER_HANDOFF, ROVER_START, make_room
from hive_sim_rover.picker import Box, Deck
from hive_sim_rover.route import (
    BEFORE_BOX_M,
    BEFORE_HANDOFF,
    HELD_S,
    OLD_POSE_S,
    Driver,
    beside_deck,
    difference,
    in_room,
    line,
    turn_to,
    up_to_box,
    way_before_handoff,
    way_to_box,
)

STEP_S = 0.05


def zones():
    file = Path(get_package_share_directory("rover_bringup")) / "config" / "driving.yaml"
    zone = yaml.safe_load(file.read_text())["/rover_01/collision_monitor"]["ros__parameters"]["stop_zone"]
    return {name: yaml.safe_load(zone[name]["points"]) for name in zone["velocity_polygons"]}


def inside(point, polygon):
    """For a polygon without dents."""
    sides = [
        (bx - ax) * (point[1] - ay) - (by - ay) * (point[0] - ax)
        for (ax, ay), (bx, by) in zip(polygon, polygon[1:] + polygon[:1])
    ]
    return all(side > 0 for side in sides) or all(side < 0 for side in sides)


def outline(box):
    """Points on the outline of a box in the room, 16 mm apart."""
    half, cos, sin = BOX_SIZE_M / 2, math.cos(box["yaw_rad"]), math.sin(box["yaw_rad"])
    along = [-half + BOX_SIZE_M * i / 8 for i in range(9)]
    edge = [(a, side) for a in along for side in (-half, half)] + [(side, a) for a in along for side in (-half, half)]
    return [(box["x_m"] + cos * a - sin * b, box["y_m"] + sin * a + cos * b) for a, b in edge]


def seen_from(pose, point):
    x, y, cos, sin = point[0] - pose[0], point[1] - pose[1], math.cos(pose[2]), math.sin(pose[2])
    return cos * x + sin * y, cos * y - sin * x


def drive(pose, way):
    """All (pose, command) pairs up to the end of the way."""
    done = []
    for step in way:
        while command := step(pose):
            done.append((pose, command))
            assert len(done) * STEP_S < 300, f"no end near {pose}"
            forward, turn = command
            yaw = pose[2] + turn * STEP_S / 2
            pose = pose[0] + forward * STEP_S * math.cos(yaw), pose[1] + forward * STEP_S * math.sin(yaw), pose[2] + turn * STEP_S
    return done, pose


def nothing_in_the_zone(driven, points, stop_zones, where):
    for pose, (forward, turn) in driven[::3]:  # 45 mm apart at most
        assert -0.1 <= forward <= 0.3 and abs(turn) <= 0.75
        zone = stop_zones["turning" if abs(forward) < 0.05 else "forward" if forward > 0 else "backward"]
        assert not any(inside(seen_from(pose, point), zone) for point in points), f"{where}, {pose}"


def test_the_ways_by_odometry_end_at_their_places_and_no_box_gets_into_the_stop_zone():
    stop_zones = zones()
    for seed in range(200):
        boxes = make_room(seed)["boxes"]
        points = [point for box in boxes for point in outline(box)]
        red = boxes[0]["x_m"], boxes[0]["y_m"]
        there, at_box = drive(ROVER_START, way_to_box(red))
        assert seen_from(at_box, red) == pytest.approx((BEFORE_BOX_M, 0), abs=0.03), seed
        back, before = drive(at_box, way_before_handoff(red))
        assert before[:2] == pytest.approx(BEFORE_HANDOFF[:2], abs=0.03), seed
        last, at_handoff = drive(before, line(BEFORE_HANDOFF, ROVER_HANDOFF, backward=True))
        assert at_handoff[:2] == pytest.approx(ROVER_HANDOFF[:2], abs=0.03), seed
        assert difference(at_handoff[2], ROVER_HANDOFF[2]) == pytest.approx(0, abs=0.02), seed
        nothing_in_the_zone(there + back + last, points, stop_zones, f"room {seed}")


# What odometry was off by in four rooms, seen by the LiDAR: up to 0.08 m and 0.014 rad
OFF_M, OFF_RAD = 0.08, 0.03


def misplaced(dice, pose):
    angle, off = dice.uniform(-math.pi, math.pi), dice.uniform(0, OFF_M)
    return pose[0] + off * math.cos(angle), pose[1] + off * math.sin(angle), pose[2] + dice.uniform(-OFF_RAD, OFF_RAD)


def test_the_last_part_to_the_box():
    """The arm reaches a box on the floor between 0.340 and 0.411 m from its axis, which is 0.1125 m left of the middle.
    With the odometry off by OFF_M a neighbor of the box gets into the stop zone in 1 of these rooms. The rover then stops
    and says so, so the zones are only checked without that error."""
    stop_zones, dice = zones(), random.Random(1)
    for seed in range(200):
        boxes = make_room(seed)["boxes"]
        points = [outline(box) for box in boxes]
        red = boxes[0]["x_m"], boxes[0]["y_m"]
        before_box = drive(ROVER_START, way_to_box(red))[1]
        for begin in (misplaced(dice, before_box), before_box):
            there, at_box = drive(begin, line(begin, up_to_box(begin, Box(*seen_from(begin, red)))))
            x, y = seen_from(at_box, red)
            assert 0.35 < math.hypot(x, y - 0.1125) < 0.41, seed
        nothing_in_the_zone(there, sum(points, []), stop_zones, f"to the box of room {seed}")
        back, _ = drive(at_box, way_before_handoff(red))
        nothing_in_the_zone(back, sum(points[1:], []), stop_zones, f"away with the box of room {seed}")


def test_does_not_turn_around_for_a_box_that_is_too_near():
    with pytest.raises(RuntimeError, match="too near"):
        up_to_box((0.0, 0.0, 0.0), Box(0.30, 0.0))


MULE_AT_HANDOFF = (2.2 - 0.275 - 0.05 - 0.254, -0.5)  # its middle: rover's side, gap and half a deck away, yaw 0


def mule_outline():
    """Its deck, 0.508 m long and wide, and its front wheels, which end 0.2743 m ahead of its middle."""
    x, y = MULE_AT_HANDOFF
    deck = [(x + 0.254, y - 0.254 + 0.508 * i / 30) for i in range(31)]
    wheels = [(x + 0.2743, y + side * (0.2608 + 0.05 * i / 4)) for side in (-1, 1) for i in range(5)]
    return deck + wheels


def test_the_last_part_ends_beside_the_mule_with_the_agreed_gap_and_without_a_touch():
    zone, mule, dice = zones()["turning"], mule_outline(), random.Random(1)
    body = [(0.188, 0.275), (0.188, -0.275), (-0.181, -0.275), (-0.181, 0.275)]
    for _ in range(200):
        begin = misplaced(dice, BEFORE_HANDOFF)

        def deck(pose):
            edge = MULE_AT_HANDOFF[0] + 0.254, MULE_AT_HANDOFF[1]
            return Deck(*seen_from(pose, edge), 0.2179, math.pi - pose[2])

        free, beside = beside_deck(begin, deck(begin))
        there, before = drive(begin, [*line(begin, free), turn_to(free[2])])
        last, end = drive(before, line(free, beside, backward=True))
        at = deck(end)
        assert at.y_m - 0.275 == pytest.approx(0.05, abs=0.01)
        assert at.x_m == pytest.approx(0, abs=0.03)
        assert at.yaw_rad == pytest.approx(math.pi / 2, abs=0.03)
        for pose, (forward, _) in there + last:
            assert not any(inside(seen_from(pose, point), body) for point in mule), pose
            if abs(forward) < 0.05:  # turns; on the line back 50 mm is the edge of the zone, only Gazebo can tell
                assert not any(inside(seen_from(pose, point), zone) for point in mule), pose


@pytest.mark.parametrize("backward", [False, True])
@pytest.mark.parametrize("beside_m", [-0.1, 0.1])
def test_comes_back_to_its_line(backward, beside_m):
    facing = math.pi if backward else 0.0
    done, end = drive((0.0, beside_m, facing), line((0, 0), (3, 0), backward))
    assert end[0] == pytest.approx(3, abs=0.03)
    assert abs(end[1]) < 0.02
    assert max(abs(pose[1]) for pose, _ in done) <= abs(beside_m) + 1e-9


def test_odometry_begins_at_the_start_place():
    assert in_room((1.0, 2.0, math.pi / 2), (0.5, 0.1, 0.2)) == pytest.approx((0.9, 2.5, math.pi / 2 + 0.2))


class Pretend:
    """Takes the place of the ROS part of Driver. It moves as told until it is held or its filter goes silent.
    Its wall clock can jump once by 5 s."""

    def __init__(self, held_at_s=math.inf, silent_at_s=math.inf, jump_at_s=math.inf):
        self.held_at_s, self.silent_at_s, self.jump_at_s = held_at_s, silent_at_s, jump_at_s
        self.pose, self.pose_at_s, self.time_s, self.stops = (0.0, 0.0, 0.0), 0.0, 0.0, 0

    def now_s(self):
        return self.time_s + (5 if self.time_s >= self.jump_at_s else 0)

    def timer_s(self):
        return self.time_s

    def wait(self, ready, seconds):
        return ready()

    def send(self, forward, turn):
        self.time_s += STEP_S
        assert self.time_s < 60, "follow does not end"
        if self.time_s >= self.silent_at_s:
            return
        self.pose_at_s = self.now_s()
        if self.time_s < self.held_at_s:
            x, y, yaw = self.pose
            self.pose = x + forward * STEP_S * math.cos(yaw), y + forward * STEP_S * math.sin(yaw), yaw + turn * STEP_S

    def stop(self):
        self.stops += 1


def test_follow_stops_after_each_step():
    rover = Pretend()
    Driver.follow(rover, line((0, 0), (0, 1)))
    assert rover.pose[:2] == pytest.approx((0, 1), abs=0.03)
    assert rover.stops == 2


def test_follow_stops_and_says_so_when_something_holds_the_rover():
    rover = Pretend(held_at_s=2.0)
    with pytest.raises(RuntimeError, match="does not move"):
        Driver.follow(rover, line((0, 0), (3, 0)))
    assert rover.stops == 2  # after the turn, which was already done, and now
    assert rover.time_s == pytest.approx(2.0 + HELD_S, abs=0.2)


def test_follow_stops_and_says_so_when_the_filter_goes_silent():
    rover = Pretend(silent_at_s=2.0)
    with pytest.raises(RuntimeError, match="silent"):
        Driver.follow(rover, line((0, 0), (3, 0)))
    assert rover.stops == 2
    assert rover.time_s == pytest.approx(2.0 + OLD_POSE_S, abs=0.1)


def test_follow_does_not_take_a_corrected_wall_clock_for_a_held_rover():
    rover = Pretend(jump_at_s=0.1)
    Driver.follow(rover, [turn_to(0.1)])
    assert rover.time_s > 0.1
    assert rover.pose[2] == pytest.approx(0.1, abs=0.02)


def test_follow_does_not_start_without_a_pose():
    rover = Pretend()
    rover.pose = None
    with pytest.raises(RuntimeError, match="silent"):
        Driver.follow(rover, line((0, 0), (3, 0)))
    assert rover.time_s == 0
