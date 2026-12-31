"""The way up to a box that stands before the rover, with a pretend rover that moves exactly as told."""

import math
import random
from pathlib import Path

import pytest
import yaml
from ament_index_python.packages import get_package_share_directory
from hive_sim_rover.loader import Loader, check_gap
from hive_sim_rover.picker import BOX_M, Box, Deck
from hive_sim_rover.route import (
    HELD_S,
    LINED_UP_RAD,
    LINES_UP_AT_M,
    OLD_POSE_S,
    Driver,
    before_box_side,
    best_side,
    difference,
    in_odometry,
    line,
    turn_to,
    up_to_box,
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
    """Points on the outline of a box, 16 mm apart."""
    half, cos, sin = BOX_M / 2, math.cos(box.yaw_rad), math.sin(box.yaw_rad)
    along = [-half + BOX_M * i / 8 for i in range(9)]
    edge = [(a, side) for a in along for side in (-half, half)] + [(side, a) for a in along for side in (-half, half)]
    return [(box.x_m + cos * a - sin * b, box.y_m + sin * a + cos * b) for a, b in edge]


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
        assert 0 <= forward <= 0.3 and abs(turn) <= 0.75
        zone = stop_zones["turning" if forward < 0.05 else "forward"]
        assert not any(inside(seen_from(pose, point), zone) for point in points), f"{where}, {pose}"


ARM_AXIS_X_M = 0.131  # joint_1, a test of the arm compares it with the model


def seen_box(pose, box):
    return Box(*seen_from(pose, (box.x_m, box.y_m)), box.yaw_rad - pose[2])


def test_the_way_up_to_200_boxes_before_the_rover():
    """The box stays out of the stop zone, a side of it looks toward the arm in the end, and it is in the arm's reach."""
    dice, stop_zones = random.Random(1), zones()
    for _ in range(200):
        begin = dice.uniform(-3, 3), dice.uniform(-3, 3), dice.uniform(-math.pi, math.pi)
        far, bearing = dice.uniform(0.65, 1.0), begin[2] + dice.uniform(-0.5, 0.5)
        box = Box(begin[0] + far * math.cos(bearing), begin[1] + far * math.sin(bearing), dice.uniform(-math.pi, math.pi))
        goal = before_box_side(begin, seen_box(begin, box))
        over, before = drive(begin, [*line(begin, goal), turn_to(goal[2])])
        where = f"{box} seen from {begin}"
        assert seen_from(before, (box.x_m, box.y_m)) == pytest.approx((LINES_UP_AT_M, 0), abs=0.03), where
        assert abs(best_side(seen_box(before, box))[1]) < LINED_UP_RAD, where
        up, at_box = drive(before, line(before, up_to_box(before, seen_box(before, box))))
        x, y = seen_from(at_box, (box.x_m, box.y_m))
        assert 0.365 < math.hypot(x - ARM_AXIS_X_M, y) < 0.415, where
        nothing_in_the_zone(over + up, outline(box), stop_zones, where)


@pytest.mark.parametrize("yaw_deg, side_deg", [(0, 180), (30, 210), (-30, 150), (50, 140), (100, 190), (185, 185)])
def test_the_side_that_faces_the_rover_best(yaw_deg, side_deg):
    side_rad, past_rad = best_side(Box(0.8, 0.0, math.radians(yaw_deg)))
    assert difference(side_rad, math.radians(side_deg)) == pytest.approx(0)
    assert past_rad == pytest.approx(math.radians(side_deg - 180))


def test_does_not_turn_around_for_a_box_that_is_too_near():
    with pytest.raises(RuntimeError, match="too near"):
        up_to_box((0.0, 0.0, 0.0), Box(0.45, 0.0))


@pytest.mark.parametrize("beside_m", [-0.1, 0.1])
def test_comes_back_to_its_line(beside_m):
    done, end = drive((0.0, beside_m, 0.0), line((0, 0), (3, 0)))
    assert end[0] == pytest.approx(3, abs=0.03)
    assert abs(end[1]) < 0.02
    assert max(abs(pose[1]) for pose, _ in done) <= abs(beside_m) + 1e-9


def test_a_place_that_the_rover_sees_as_a_pose_of_the_odometry():
    assert in_odometry((1.0, 2.0, math.pi / 2), (0.5, 0.1, 0.2)) == pytest.approx((0.9, 2.5, math.pi / 2 + 0.2))


class Pretend(Driver):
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


def test_follow_says_both_when_the_wheels_do_not_stop_either():
    rover = Pretend(silent_at_s=2.0)

    def stop():
        if rover.time_s > 2.0:
            raise RuntimeError("the wheels still turn")

    rover.stop = stop
    with pytest.raises(RuntimeError, match="silent.*the wheels still turn"):
        rover.follow(line((0, 0), (3, 0)))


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


class SeesABox(Loader):
    """Takes the place of the ROS part of Loader and moves exactly as told, but its first way ends off_m beside its place."""

    def __init__(self, box, off_m):
        self.box, self.off_m, self.looks = box, off_m, 0
        self.pose, self.pose_at_s, self.time_s = (0.0, 0.0, 0.0), 0.0, 0.0

    def now_s(self):
        return self.time_s

    timer_s = now_s

    def wait(self, ready, seconds):
        return ready()

    def send(self, forward, turn):
        self.time_s += STEP_S
        self.pose_at_s = self.time_s
        self.pose = in_odometry(self.pose, (forward * STEP_S, 0.0, turn * STEP_S))

    def look_for_box(self):
        self.looks += 1
        if self.looks == 2:
            self.pose = in_odometry(self.pose, (0.0, self.off_m, 0.0))
        return seen_box(self.pose, self.box)

    def is_folded(self):
        return True

    def stop(self):
        pass


@pytest.mark.parametrize("off_m, looks", [(0.0, 3), (0.06, 4)])
def test_lines_up_again_when_it_stands_beside_its_place(off_m, looks):
    """The last look is the one for the arm."""
    rover = SeesABox(Box(0.8, 0.0, 0.7), off_m)
    box = rover.drive_up_to_box()
    assert rover.looks == looks
    assert abs(best_side(box)[1]) < LINED_UP_RAD


def test_loads_only_when_the_mule_is_near_enough_and_not_too_near():
    """site/notes/rover.md: a gap of 50 to 95 mm. The front of the rover is 0.181 m ahead of base_link."""
    for gap_m in (0.051, 0.070, 0.094):
        check_gap(Deck(0.181 + gap_m, 0.0, 0.2179, 0.0))
    for gap_m, told in ((0.047, "47 mm"), (0.100, "100 mm")):
        with pytest.raises(RuntimeError, match=told):
            check_gap(Deck(0.181 + gap_m, 0.0, 0.2179, 0.0))
