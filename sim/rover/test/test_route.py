"""The way to the red box and to the handoff place in 200 rooms, with a pretend rover that moves exactly as told."""

import math
from pathlib import Path

import pytest
import yaml
from ament_index_python.packages import get_package_share_directory
from hive_sim_arena.rooms import BOX_SIZE_M, ROVER_HANDOFF, ROVER_START, make_room
from hive_sim_rover.route import BEFORE_BOX_M, HELD_S, OLD_POSE_S, Driver, difference, in_room, line, turn_to, way_to_box, way_to_handoff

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


def test_both_ways_end_at_their_places_and_no_box_gets_into_the_stop_zone():
    stop_zones = zones()
    for seed in range(200):
        boxes = make_room(seed)["boxes"]
        points = [point for box in boxes for point in outline(box)]
        red = boxes[0]["x_m"], boxes[0]["y_m"]
        there, at_box = drive(ROVER_START, way_to_box(red))
        back, at_handoff = drive(at_box, way_to_handoff(red))
        assert seen_from(at_box, red) == pytest.approx((BEFORE_BOX_M, 0), abs=0.03), seed
        assert at_handoff[:2] == pytest.approx(ROVER_HANDOFF[:2], abs=0.03), seed
        assert difference(at_handoff[2], ROVER_HANDOFF[2]) == pytest.approx(0, abs=0.02), seed
        for pose, (forward, turn) in (there + back)[::3]:  # 45 mm apart at most
            assert -0.1 <= forward <= 0.3 and abs(turn) <= 0.75
            zone = stop_zones["turning" if abs(forward) < 0.05 else "forward" if forward > 0 else "backward"]
            assert not any(inside(seen_from(pose, point), zone) for point in points), f"room {seed}, {pose}"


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
