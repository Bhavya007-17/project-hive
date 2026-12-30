"""The ways to the red box and to the mule in 200 rooms, with a pretend rover that moves exactly as told."""

import math
import random
from pathlib import Path

import pytest
import yaml
from ament_index_python.packages import get_package_share_directory
from hive_sim_arena.rooms import BOX_SIZE_M, ROVER_HANDOFF, ROVER_LINES_UP_AT_M, ROVER_LOOKS_FROM_M, ROVER_START, make_room
from hive_sim_rover.loader import Loader, check_gap
from hive_sim_rover.picker import Box, Deck
from hive_sim_rover.route import (
    HELD_S,
    LINED_UP_RAD,
    OLD_POSE_S,
    Driver,
    before_box_side,
    best_side,
    difference,
    in_room,
    line,
    turn_to,
    up_to_box,
    way_to_box,
    way_to_handoff,
)
from nav_msgs.msg import Odometry
from rclpy.time import Time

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


ARM_AXIS_X_M = 0.131  # joint_1, a test of the arm compares it with the model
# What odometry was off by in four rooms, seen by the LiDAR: up to 0.08 m and 0.014 rad
OFF_M, OFF_RAD = 0.08, 0.03


def seen_box(pose, box):
    return Box(*seen_from(pose, (box["x_m"], box["y_m"])), box["yaw_rad"] - pose[2])


def misplaced(dice, pose):
    angle, off = dice.uniform(-math.pi, math.pi), dice.uniform(0, OFF_M)
    return pose[0] + off * math.cos(angle), pose[1] + off * math.sin(angle), pose[2] + dice.uniform(-OFF_RAD, OFF_RAD)


def test_the_ways_to_the_box_and_to_the_handoff_place_in_200_rooms():
    """No box gets into the stop zone, a side of the box looks toward the arm, and the box is in its reach."""
    stop_zones = zones()
    for seed in range(200):
        boxes = make_room(seed)["boxes"]
        points = [outline(box) for box in boxes]
        red = boxes[0]["x_m"], boxes[0]["y_m"]
        there, looks = drive(ROVER_START, way_to_box(red))
        assert seen_from(looks, red) == pytest.approx((ROVER_LOOKS_FROM_M, 0), abs=0.03), seed
        goal = before_box_side(looks, seen_box(looks, boxes[0]))
        over, before = drive(looks, [*line(looks, goal), turn_to(goal[2])])
        assert seen_from(before, red) == pytest.approx((ROVER_LINES_UP_AT_M, 0), abs=0.03), seed
        assert abs(best_side(seen_box(before, boxes[0]))[1]) < LINED_UP_RAD, seed
        up, at_box = drive(before, line(before, up_to_box(before, seen_box(before, boxes[0]))))
        x, y = seen_from(at_box, red)
        assert 0.365 < math.hypot(x - ARM_AXIS_X_M, y) < 0.415, seed
        nothing_in_the_zone(there + over + up, sum(points, []), stop_zones, f"to the box of room {seed}")
        back, at_handoff = drive(at_box, way_to_handoff(at_box))
        assert at_handoff[:2] == pytest.approx(ROVER_HANDOFF[:2], abs=0.03), seed
        assert difference(at_handoff[2], ROVER_HANDOFF[2]) == pytest.approx(0, abs=0.02), seed
        nothing_in_the_zone(back, sum(points[1:], []), stop_zones, f"away with the box of room {seed}")


def test_the_rover_gets_square_to_the_box_although_the_odometry_is_off():
    """It looks at the box from a place that is off by OFF_M. A second look makes up for what is still off then."""
    dice = random.Random(1)
    for seed in range(200):
        red = make_room(seed)["boxes"][0]
        looks = misplaced(dice, drive(ROVER_START, way_to_box((red["x_m"], red["y_m"])))[1])
        goal = before_box_side(looks, seen_box(looks, red))
        before = drive(looks, [*line(looks, goal), turn_to(goal[2])])[1]
        assert abs(best_side(seen_box(before, red))[1]) < LINED_UP_RAD, seed


@pytest.mark.parametrize("yaw_deg, side_deg", [(0, 180), (30, 210), (-30, 150), (50, 140), (100, 190), (185, 185)])
def test_the_side_that_faces_the_rover_best(yaw_deg, side_deg):
    side_rad, past_rad = best_side(Box(0.8, 0.0, math.radians(yaw_deg)))
    assert difference(side_rad, math.radians(side_deg)) == pytest.approx(0)
    assert past_rad == pytest.approx(math.radians(side_deg - 180))


def test_does_not_turn_around_for_a_box_that_is_too_near():
    with pytest.raises(RuntimeError, match="too near"):
        up_to_box((0.0, 0.0, 0.0), Box(0.45, 0.0))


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


def odometry(at_s, pose):
    message = Odometry()
    message.header.stamp = Time(seconds=at_s).to_msg()
    message.pose.pose.position.x, message.pose.pose.position.y = pose[:2]
    message.pose.pose.orientation.z, message.pose.pose.orientation.w = math.sin(pose[2] / 2), math.cos(pose[2] / 2)
    return message


class HasStood(Loader):
    """Takes the place of the ROS part of Loader and moves exactly as told. It has stood at its start for a while, and in
    that time odometry/filtered has turned by drift_rad. wheels: where the wheel odometry says it is before it drives.
    turned_box: how the box stands. off_m: so far beside its place the rover ends when it lines up for the first time."""

    def __init__(self, red, turned_box=0.0, drift_rad=0.0, wheels=(0.0, 0.0, 0.0), off_m=0.0):
        self.red, self.turned_box, self.drift_rad, self.wheels, self.off_m = red, turned_box, drift_rad, wheels, off_m
        self.start, self.true, self.time_s, self.sent = ROVER_START, ROVER_START, 100.0, 0
        self.pose, self.pose_at_s, self.odom, self.looked_from, self.picked = None, None, None, [], None

    def now_s(self):
        return self.time_s

    timer_s = now_s

    def wait(self, ready, seconds):
        self.let_messages_in(0.1)
        return bool(ready())

    def let_messages_in(self, longest_s):
        self.time_s += STEP_S
        since_start = *seen_from(ROVER_START, self.true), difference(self.true[2], ROVER_START[2])
        self.on_pose(odometry(self.time_s, in_room((0.0, 0.0, self.drift_rad), since_start)))
        if self.wheels:
            self.odom = odometry(self.time_s, self.wheels)

    def send(self, forward, turn):
        x, y, yaw = self.true
        self.true = x + forward * STEP_S * math.cos(yaw), y + forward * STEP_S * math.sin(yaw), yaw + turn * STEP_S
        self.sent += 1
        self.let_messages_in(0.0)

    def look_for_box(self):
        self.looked_from.append(self.true)
        if len(self.looked_from) == 2:
            self.true = in_room(self.true, (0.0, self.off_m, 0.0))
            self.let_messages_in(0.0)
        return Box(*seen_from(self.true, self.red), self.turned_box - self.true[2])

    def pick(self, box):
        self.picked = box

    def is_folded(self):
        return True

    def stop(self, *_):
        pass

    fold_arm = check_held = stop


@pytest.mark.parametrize("drift_rad", [-0.03, 0.0, 0.03])
def test_fetch_finds_its_places_although_the_odometry_has_turned_while_the_rover_stood(drift_rad):
    """In one room the rover waited 80 s for the drone. Then it drove 0.1 m beside its lane, until the obstacle stop held it."""
    red = make_room(2)["boxes"][0]
    rover = HasStood((red["x_m"], red["y_m"]), red["yaw_rad"], drift_rad)
    rover.fetch(rover.red)
    assert seen_from(rover.looked_from[0], rover.red) == pytest.approx((ROVER_LOOKS_FROM_M, 0), abs=0.03)
    assert abs(best_side(rover.picked)[1]) < LINED_UP_RAD
    assert rover.true[:2] == pytest.approx(ROVER_HANDOFF[:2], abs=0.03)
    assert difference(rover.true[2], ROVER_HANDOFF[2]) == pytest.approx(0, abs=0.02)


@pytest.mark.parametrize("off_m, looks", [(0.0, 3), (0.06, 4)])
def test_fetch_lines_up_again_when_it_stands_beside_its_place(off_m, looks):
    """The last look is the one for the arm."""
    red = make_room(2)["boxes"][0]
    rover = HasStood((red["x_m"], red["y_m"]), red["yaw_rad"], off_m=off_m)
    rover.fetch(rover.red)
    assert len(rover.looked_from) == looks
    assert abs(best_side(rover.picked)[1]) < LINED_UP_RAD


@pytest.mark.parametrize("wheels", [(0.5, 0.0, 0.0), (0.0, 0.0, -0.3)])
def test_fetch_does_not_begin_when_the_rover_has_already_driven(wheels):
    rover = HasStood((4.7, 1.7), wheels=wheels)
    with pytest.raises(RuntimeError, match="has already driven"):
        rover.fetch(rover.red)
    assert rover.sent == 0


def test_fetch_does_not_begin_when_the_wheels_are_silent():
    rover = HasStood((4.7, 1.7), wheels=None)
    with pytest.raises(RuntimeError, match="wheel odometry is silent"):
        rover.fetch(rover.red)
    assert rover.sent == 0


def test_loads_only_when_the_mule_is_near_enough_and_not_too_near():
    """site/notes/rover.md: a gap of 50 to 95 mm. The front of the rover is 0.181 m ahead of base_link."""
    for gap_m in (0.051, 0.070, 0.094):
        check_gap(Deck(0.181 + gap_m, 0.0, 0.2179, 0.0))
    for gap_m, told in ((0.047, "47 mm"), (0.100, "100 mm")):
        with pytest.raises(RuntimeError, match=told):
            check_gap(Deck(0.181 + gap_m, 0.0, 0.2179, 0.0))
