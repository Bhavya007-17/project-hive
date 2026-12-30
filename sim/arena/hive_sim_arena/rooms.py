"""Where everything stands in the demo room. A seed number decides the places of the six boxes.

World frame: x forward, y left, z up, zero in the middle of the home square. Meters and radians.
"""

import math
import random

WORLD = "hive_arena"

BOX_SIZE_M = 0.127
BOX_MASS_KG = 0.24
BOX_NAMES = ["red_box", "gray_box_1", "gray_box_2", "gray_box_3", "gray_box_4", "gray_box_5"]

HOME_SIZE_M = 2.0
PAD_SIZE_M = 1.0  # guess: the taped spot where the drone starts and lands
PAD_CENTER_M = (0.0, 2.75)

# guess: inner faces of the walls, and their height
WALL_X_M = (-1.5, 6.5)
WALL_Y_M = (-3.5, 4.25)
WALL_HEIGHT_M = 1.0

# (x, y, yaw)
MULE_START = (0.0, -0.5, 0.0)
ROVER_START = (0.0, 0.5, 0.0)
DRONE_START = (*PAD_CENTER_M, 0.0)
ROVER_PARKED = (2.8, 0.0, 0.0)  # guess
ROVER_HANDOFF = (2.2, -0.5, math.pi / 2)  # guess

ROVER_LENGTH_M = 0.50  # guess, only used to keep boxes away from the rover
ROVER_WIDTH_M = 0.55

BOX_AREA_X_M = (2.6, 4.8)
BOX_AREA_Y_M = (-1.9, 1.9)
BOX_SPACING_M = 0.65
BOX_CLEARANCE_M = 0.5
LINE_WIDTH_M = 0.10
LINE_GAP_M = 0.10
# Free space on each side of the rover on its way to the red box, 0.156 m rounded up:
# 0.050 m: so far its obstacle stop reaches beyond its side
# 0.006 m: so much further the front corner of that zone reaches when the rover is turned by 0.022 rad
# 0.100 m: so far beside its lane it may drive
# Simulated rover, measured in 8 drives in 6 rooms: at most 0.076 m beside the lane and 0.017 rad.
# Simulated rover, worked out for 200 rooms, not measured: at most 0.094 m and 0.022 rad.
ROVER_LANE_MARGIN_M = 0.16

BOX_HALF_DIAGONAL_M = BOX_SIZE_M / math.sqrt(2)


def rover_outline(pose):
    """x and y range of the rover at a pose that is turned by 0 or 90 degrees."""
    x, y, yaw = pose
    along_x, along_y = ROVER_LENGTH_M / 2, ROVER_WIDTH_M / 2
    if abs(math.sin(yaw)) > 0.5:
        along_x, along_y = along_y, along_x
    return (x - along_x, x + along_x), (y - along_y, y + along_y)


def square_outline(center, size):
    return tuple((c - size / 2, c + size / 2) for c in center)


KEEP_AWAY_FROM = [
    rover_outline(ROVER_PARKED),
    rover_outline(ROVER_HANDOFF),
    square_outline((0.0, 0.0), HOME_SIZE_M),
    square_outline(PAD_CENTER_M, PAD_SIZE_M),
]


def distance_to_rectangle(point, rectangle):
    return math.hypot(*(max(low - p, 0.0, p - high) for p, (low, high) in zip(point, rectangle)))


def distance_to_segment(point, start, end):
    dx, dy = end[0] - start[0], end[1] - start[1]
    along = ((point[0] - start[0]) * dx + (point[1] - start[1]) * dy) / (dx * dx + dy * dy)
    along = min(1.0, max(0.0, along))
    return math.dist(point, (start[0] + along * dx, start[1] + along * dy))


def in_a_line(a, b, c):
    """True when the three points stand in one line with nearly equal gaps."""
    middle, first, last = min(
        ((a, b, c), (b, a, c), (c, a, b)), key=lambda p: max(math.dist(p[0], p[1]), math.dist(p[0], p[2]))
    )
    equal_gaps = abs(math.dist(middle, first) - math.dist(middle, last)) <= LINE_GAP_M
    return equal_gaps and distance_to_segment(middle, first, last) <= LINE_WIDTH_M


def place_is_free(point, placed):
    """Checks a new box against the room and the boxes that already stand. The red box is always the first."""
    keep = BOX_CLEARANCE_M + BOX_HALF_DIAGONAL_M
    x, y = point
    if min(x - WALL_X_M[0], WALL_X_M[1] - x, y - WALL_Y_M[0], WALL_Y_M[1] - y) < keep:
        return False
    if any(distance_to_rectangle(point, thing) < keep for thing in KEEP_AWAY_FROM):
        return False
    if any(math.dist(point, other) < BOX_SPACING_M for other in placed):
        return False
    lane = ROVER_WIDTH_M / 2 + ROVER_LANE_MARGIN_M + BOX_HALF_DIAGONAL_M
    if placed and distance_to_segment(point, ROVER_PARKED[:2], placed[0]) < lane:
        return False
    return not any(in_a_line(point, a, b) for i, a in enumerate(placed) for b in placed[:i])


def scatter(rng):
    """Six places that keep every rule. Starts again when the boxes placed so far leave no room for the next one."""
    placed = []
    tries = 0
    while len(placed) < len(BOX_NAMES):
        point = (round(rng.uniform(*BOX_AREA_X_M), 3), round(rng.uniform(*BOX_AREA_Y_M), 3))
        tries += 1
        if place_is_free(point, placed):
            placed.append(point)
        elif tries >= 500:
            placed, tries = [], 0
    return placed


def make_room(seed):
    rng = random.Random(seed)
    boxes = [
        {"name": name, "x_m": x, "y_m": y, "z_m": BOX_SIZE_M / 2, "yaw_rad": round(rng.uniform(0, math.pi / 2), 3)}
        for name, (x, y) in zip(BOX_NAMES, scatter(rng))
    ]
    return {"seed": seed, "world": WORLD, "boxes": boxes}
