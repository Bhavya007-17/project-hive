"""Measures 200 rooms in the written files, without the code that placed the boxes."""

import itertools
import json
import math
import xml.etree.ElementTree as ET

import pytest

from hive_sim_arena.make_room import write_room

SEEDS = range(1, 201)
BOX = 0.127
ROBOT = 0.7  # rover and mule are at most 0.66 m wide, over the wheels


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


THINGS = {
    "home square": corners(0, 0, 0, 2, 2),
    "taped spot of the drone": corners(0, 2.75, 0, 1, 1),
    "rover at its start": corners(0, 0.5, 0, ROBOT, ROBOT),
    "mule at its start": corners(0, -0.5, 0, ROBOT, ROBOT),
}


def test_boxes_keep_500_mm_to_walls_and_other_things(rooms):
    for seed, (_, poses, models) in rooms.items():
        room_things = dict(THINGS)
        for model in models:
            if model.get("name").startswith("wall_"):
                x, y = poses[model.get("name")][:2]
                length, width = (float(n) for n in model.findtext("link/collision/geometry/box/size").split()[:2])
                room_things[model.get("name")] = corners(x, y, 0, length, width)
        assert len(room_things) == 8
        for box, (thing, outline) in itertools.product(boxes(poses).values(), room_things.items()):
            assert outline_distance(corners(*box, BOX, BOX), outline) >= 0.5, (seed, thing)


def test_the_red_box_and_the_others_stand_anywhere_on_the_floor(rooms):
    """Around every point of the floor that is 0.6 m or more from walls, home square and drone, a box stands in some room.
    The red one is only a sixth of them, so it has to come near only one point in each quarter of the floor."""
    stood = [box[:2] for _, poses, _ in rooms.values() for box in boxes(poses).values()]
    for x, y in itertools.product([-0.9 + 0.5 * i for i in range(14)], [-2.9 + 0.5 * i for i in range(14)]):
        if max(abs(x), abs(y)) > 1.6 and max(abs(x), abs(y - 2.75)) > 1.1:
            assert min(math.dist((x, y), box) for box in stood) < 0.5, (x, y)
    red = [poses["red_box"][:2] for _, poses, _ in rooms.values()]
    assert {(x > 2.5, y > 0.375) for x, y in red} == set(itertools.product((False, True), repeat=2))


def test_no_three_boxes_in_a_line_with_equal_gaps(rooms):
    for seed, (_, poses, _) in rooms.items():
        for three in itertools.permutations([p[:2] for p in boxes(poses).values()], 3):
            a, middle, b = three
            along = [(b[0] - a[0]) / math.dist(a, b), (b[1] - a[1]) / math.dist(a, b)]
            off_line = abs((middle[0] - a[0]) * along[1] - (middle[1] - a[1]) * along[0])
            between = 0 < (middle[0] - a[0]) * along[0] + (middle[1] - a[1]) * along[1] < math.dist(a, b)
            gaps_differ = abs(math.dist(a, middle) - math.dist(middle, b))
            assert not (between and off_line <= 0.10 and gaps_differ <= 0.10), seed


def test_the_drones_spot_is_only_tape_like_the_home_square(rooms):
    def looks(model):
        return {(part.findtext("material/diffuse"), part.find("geometry/box") is not None) for part in model.iter("visual")}

    tape = {model.get("name"): model for model in rooms[1][2] if model.get("name") in ("home_square", "landing_pad")}
    assert looks(tape["landing_pad"]) == looks(tape["home_square"]) and len(looks(tape["landing_pad"])) == 1
    assert not list(tape["landing_pad"].iter("collision"))


def test_the_drones_spot_is_1500_mm_from_the_home_square_and_a_wall_is_near_everywhere(rooms):
    _, poses, _ = rooms[1]
    assert math.dist(poses["landing_pad"][:2], (0, 1.0)) >= 1.5
    assert (poses["wall_left"][1] - poses["wall_right"][1]) / 2 <= 4


def test_a_seed_always_gives_the_same_files_and_another_seed_another_room(rooms, tmp_path):
    first, again = write_room(7, tmp_path / "first"), write_room(7, tmp_path / "again")
    assert [p.read_bytes() for p in first] == [p.read_bytes() for p in again]
    assert len({json.dumps(room["boxes"]) for room, _, _ in rooms.values()}) == len(SEEDS)
    # A change of these numbers gives everybody other rooms, so it must be on purpose.
    red = json.loads(first[1].read_text())["boxes"][0]
    assert (red["x_m"], red["y_m"], red["yaw_rad"]) == (1.896, 2.908, 0.509)
