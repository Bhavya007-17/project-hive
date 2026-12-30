"""Measures 200 rooms in the written files, without the code that placed the boxes."""

import itertools
import json
import math
import xml.etree.ElementTree as ET

import pytest

from hive_sim_arena.make_room import write_room

SEEDS = range(1, 201)
BOX = 0.127
ROVER_LENGTH, ROVER_WIDTH = 0.50, 0.65
LOOKS_FROM, LINES_UP_AT = 0.80, 0.75  # the rover's two places before the red box, from its middle
STOP_ZONE = 0.05  # so far beyond its side the rover's obstacle stop reaches
TURNED = 0.006  # so much further its front corner reaches when the rover is turned by 0.022 rad
BESIDE_LANE = 0.10  # so far beside its lane the rover may drive
VIEW_POINT = (1.0, 0.0, 2.25)
PICTURE = (848, 480)
FOCAL_PX = PICTURE[0] / 2  # assumption: 90 degrees across. The team has not read yet which camera it has
CAMERA_DOWN = math.radians(30)


def corners(x, y, yaw, length, width):
    c, s = math.cos(yaw), math.sin(yaw)
    return [
        (x + c * dx - s * dy, y + s * dx + c * dy)
        for dx, dy in ((length / 2, width / 2), (-length / 2, width / 2), (-length / 2, -width / 2), (length / 2, -width / 2))
    ]


def outline_distance(a, b):
    """Smallest distance between two outlines that do not overlap."""

    def to_edge(p, u, v):
        dx, dy = v[0] - u[0], v[1] - u[1]
        t = min(1, max(0, ((p[0] - u[0]) * dx + (p[1] - u[1]) * dy) / (dx * dx + dy * dy)))
        return math.dist(p, (u[0] + t * dx, u[1] + t * dy))

    edges = lambda q: zip(q, q[1:] + q[:1])  # noqa: E731
    return min(min(to_edge(p, *e) for p in one for e in edges(other)) for one, other in ((a, b), (b, a)))


def pixel(point):
    """Where the drone's front camera sees a point, and how deep it is."""
    x, y, z = (p - v for p, v in zip(point, VIEW_POINT))
    depth = x * math.cos(CAMERA_DOWN) - z * math.sin(CAMERA_DOWN)
    down = -x * math.sin(CAMERA_DOWN) - z * math.cos(CAMERA_DOWN)
    return PICTURE[0] / 2 - FOCAL_PX * y / depth, PICTURE[1] / 2 + FOCAL_PX * down / depth, depth


def in_picture(point, margin=5):
    u, v, depth = pixel(point)
    return depth > 0 and margin <= u <= PICTURE[0] - margin and margin <= v <= PICTURE[1] - margin


@pytest.fixture(scope="module")
def rooms(tmp_path_factory):
    folder = tmp_path_factory.mktemp("rooms")
    found = {}
    for seed in SEEDS:
        world_file, room_file = write_room(seed, folder / str(seed))
        models = ET.parse(world_file).getroot().find("world").findall("model")
        poses = {m.get("name"): [float(n) for n in m.findtext("pose").split()] for m in models}
        found[seed] = (json.loads(room_file.read_text()), poses, models)
    return found


def boxes(poses):
    return {name: (p[0], p[1], p[5]) for name, p in poses.items() if name.endswith("_box") or "_box_" in name}


def test_one_red_and_five_gray_boxes_of_the_right_size_and_weight(rooms):
    for room, poses, models in rooms.values():
        assert sorted(boxes(poses)) == [f"gray_box_{n}" for n in range(1, 6)] + ["red_box"]
        for box in room["boxes"]:
            assert poses[box["name"]] == pytest.approx([box["x_m"], box["y_m"], box["z_m"], 0, 0, box["yaw_rad"]])
            assert box["z_m"] == pytest.approx(BOX / 2)
        for model in models:
            if model.get("name") in boxes(poses):
                assert model.findtext("link/collision/geometry/box/size") == "0.127 0.127 0.127"
                assert float(model.findtext("link/inertial/mass")) == 0.24


def test_box_centers_are_at_least_650_mm_apart(rooms):
    closest = min(math.dist(a[:2], b[:2]) for _, p, _ in rooms.values() for a, b in itertools.combinations(boxes(p).values(), 2))
    assert closest >= 0.65


def test_boxes_keep_500_mm_to_walls_and_other_things(rooms):
    things = {
        "home square": corners(0, 0, 0, 2, 2),
        "taped spot of the drone": corners(0, 2.75, 0, 1, 1),
        "parked rover": corners(2.8, 0, 0, ROVER_LENGTH, ROVER_WIDTH),
        "rover at the handoff": corners(2.2, -0.5, math.pi, ROVER_LENGTH, ROVER_WIDTH),
    }
    for seed, (_, poses, models) in rooms.items():
        room_things = dict(things)
        for model in models:
            if model.get("name").startswith("wall_"):
                x, y = poses[model.get("name")][:2]
                length, width = (float(n) for n in model.findtext("link/collision/geometry/box/size").split()[:2])
                room_things[model.get("name")] = corners(x, y, 0, length, width)
        assert len(room_things) == 8
        for box, (thing, outline) in itertools.product(boxes(poses).values(), room_things.items()):
            assert outline_distance(corners(*box, BOX, BOX), outline) >= 0.5, (seed, thing)


def test_no_three_boxes_in_a_line_with_equal_gaps(rooms):
    for seed, (_, poses, _) in rooms.items():
        for three in itertools.permutations([p[:2] for p in boxes(poses).values()], 3):
            a, middle, b = three
            along = [(b[0] - a[0]) / math.dist(a, b), (b[1] - a[1]) / math.dist(a, b)]
            off_line = abs((middle[0] - a[0]) * along[1] - (middle[1] - a[1]) * along[0])
            between = 0 < (middle[0] - a[0]) * along[0] + (middle[1] - a[1]) * along[1] < math.dist(a, b)
            gaps_differ = abs(math.dist(a, middle) - math.dist(middle, b))
            assert not (between and off_line <= 0.10 and gaps_differ <= 0.10), seed


def test_the_drone_sees_all_boxes_and_the_parking_spot_in_one_picture(rooms):
    assert all(in_picture((x, y, 0)) for x, y in corners(2.8, 0, 0, ROVER_LENGTH, ROVER_WIDTH))
    for seed, (_, poses, _) in rooms.items():
        for x, y, yaw in boxes(poses).values():
            assert all(in_picture((cx, cy, z)) for cx, cy in corners(x, y, yaw, BOX, BOX) for z in (0, BOX)), seed
            assert BOX * FOCAL_PX / pixel((x, y, BOX / 2))[2] >= 12, seed


def lane(start, end):
    """What the rover covers on a straight way between two places of its middle."""
    (x, y), (to_x, to_y) = start, end
    return corners((x + to_x) / 2, (y + to_y) / 2, math.atan2(to_y - y, to_x - x), math.dist(start, end), ROVER_WIDTH)


def test_the_rover_has_free_straight_ways_to_the_red_box_and_back(rooms):
    """Toward the box until it sees it, then to the place straight before the side that it sees best, up to it and back."""
    for seed, (_, poses, _) in rooms.items():
        places, parked = boxes(poses), (2.8, 0.0)
        x, y, yaw = places.pop("red_box")
        toward = math.atan2(-y, 2.8 - x)
        away = lambda angle, far: (x + far * math.cos(angle), y + far * math.sin(angle))  # noqa: E731
        side = min((yaw + n * math.pi / 2 for n in range(4)), key=lambda angle: abs(math.remainder(angle - toward, math.tau)))
        looks, before = away(toward, LOOKS_FROM), away(side, LINES_UP_AT)
        for way in ((parked, (x, y)), (looks, before), (before, (x, y)), (before, parked)):
            free = min(outline_distance(corners(*gray, BOX, BOX), lane(*way)) for gray in places.values())
            assert free >= STOP_ZONE + TURNED + BESIDE_LANE, seed


def test_the_drones_spot_is_only_tape_like_the_home_square(rooms):
    def looks(model):
        return {(part.findtext("material/diffuse"), part.find("geometry/box") is not None) for part in model.iter("visual")}

    tape = {model.get("name"): model for model in rooms[1][2] if model.get("name") in ("home_square", "landing_pad")}
    assert looks(tape["landing_pad"]) == looks(tape["home_square"]) and len(looks(tape["landing_pad"])) == 1
    assert not list(tape["landing_pad"].iter("collision"))


def test_the_drones_spot_is_1500_mm_from_the_home_square_and_walls_are_near(rooms):
    _, poses, _ = rooms[1]
    assert math.dist(poses["landing_pad"][:2], (0, 1.0)) >= 1.5
    assert poses["wall_front"][0] - 4.8 <= 4 and poses["wall_right"][1] + 1.9 >= -4 and poses["wall_left"][1] - 1.9 <= 4


def test_a_seed_always_gives_the_same_files_and_another_seed_another_room(rooms, tmp_path):
    first, again = write_room(7, tmp_path / "first"), write_room(7, tmp_path / "again")
    assert [p.read_bytes() for p in first] == [p.read_bytes() for p in again]
    assert len({json.dumps(room["boxes"]) for room, _, _ in rooms.values()}) == len(SEEDS)
    # A change of these numbers gives everybody other rooms, so it must be on purpose.
    red = json.loads(first[1].read_text())["boxes"][0]
    assert (red["x_m"], red["y_m"], red["yaw_rad"]) == (2.754, -1.555, 0.509)
