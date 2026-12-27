"""Made-up scenes of the box task, drawn by code. They test the calls and the code. They say little about real photos."""

import math
import random

from .pictures import Drawing

RED, GRAY = (185, 40, 35), (110, 110, 110)
WIDTH, HEIGHT = 640, 400  # the gray wrist camera, contracts/gateway/topics.json, /rover_01/wrist/image_raw/compressed
WHERE = ("on_deck", "beside", "held", "gone")


def mule_view(where: str, seed: int = 0, color: bool = True, box: tuple[int, int, int] = RED) -> Drawing:
    """The mule from the side, with the box on its deck, beside it on the floor, in the rover's jaws above it or gone."""
    if where not in WHERE:
        raise ValueError(f"{where!r} is none of {', '.join(WHERE)}")
    rng = random.Random(seed)
    dx, dy = rng.randint(-50, 50), rng.randint(-20, 20)
    ink = (lambda c: c) if color else _tone
    view = Drawing(WIDTH, HEIGHT, ink((165, 165, 160))).box(0, 130, WIDTH, HEIGHT, ink((125, 122, 118)))
    for wheel in (180, 400):
        view.box(wheel + dx, 315 + dy, wheel + 60 + dx, 365 + dy, ink((25, 25, 25)))
    view.shape([(p + dx, q + dy) for p, q in ((200, 205), (440, 205), (480, 265), (160, 265))], ink((85, 90, 95)))
    view.box(160 + dx, 265 + dy, 480 + dx, 330 + dy, ink((50, 55, 60)))
    if where == "gone":
        return view.noise(seed)
    left, floor = {"on_deck": (285, 250), "beside": (540 - 2 * dx, 380 - dy), "held": (285, 135)}[where]
    left, floor = left + dx, floor + dy
    _box(view, left, floor, box, ink)
    if where == "held":
        for jaw in (left - 12, left + 70):
            view.box(jaw, floor - 95, jaw + 12, floor - 20, ink((30, 30, 30)))
        view.box(left - 12, floor - 115, left + 82, floor - 95, ink((30, 30, 30)))
    return view.noise(seed)


def _box(view: Drawing, left: float, floor: float, box: tuple[int, int, int], ink) -> None:
    light = tuple(min(255, int(c * 1.3)) for c in box)
    view.shape([(left, floor - 60), (left + 70, floor - 60), (left + 85, floor - 80), (left + 15, floor - 80)], ink(light))
    view.box(left, floor - 60, left + 70, floor, ink(box))


def _tone(color: tuple[int, int, int]) -> int:
    return round(0.299 * color[0] + 0.587 * color[1] + 0.114 * color[2])


def wrist_view(seed: int = 0, turn_rad: float = 0.1) -> Drawing:
    """The gray wrist camera, looking straight down on the box between the two open jaws."""
    view = Drawing(WIDTH, HEIGHT, 118)
    for tile in range(80, WIDTH, 220):
        view.box(tile, 0, tile + 3, HEIGHT, 96)
    view.shape(_turned(330, 195, 200, 200, turn_rad), 160).shape(_turned(330, 195, 150, 6, turn_rad), 130)
    for jaw in (30, 575):
        view.box(jaw, 110, jaw + 35, 290, 30)
    return view.noise(seed)


def _turned(x: float, y: float, wide: float, high: float, turn_rad: float) -> list[tuple[float, float]]:
    c, s = math.cos(turn_rad), math.sin(turn_rad)
    return [(x + c * p - s * q, y + s * p + c * q)
            for p, q in ((-wide / 2, -high / 2), (wide / 2, -high / 2), (wide / 2, high / 2), (-wide / 2, high / 2))]


def lidar_top(seed: int = 0, size: int = 512, side_m: float = 6.0, box_m: tuple[float, float] = (1.5, 0.2)) -> Drawing:
    """LiDAR points from above: the walls of a room, a box and the mule. The rover is the triangle in the middle.

    `box_m` is the way to the box: to the front (right in the picture) and to the rover's right (down).
    """
    rng, view = random.Random(seed), Drawing(size, size, 0)
    px = size / side_m

    def dot(x_m: float, y_m: float) -> None:
        at, down = (size / 2 + v * px + rng.uniform(-1, 1) for v in (x_m, y_m))
        view.box(at, down, at + 2, down + 2, 255)

    for (x_m, y_m), (wide_m, deep_m) in (((0, 0), (5.4, 5.4)), (box_m, (0.16, 0.16)), ((-1.2, -0.9), (0.6, 0.4))):
        for step in range(240):
            turn = math.tau * step / 240
            reach = 0.5 / max(abs(math.cos(turn)), abs(math.sin(turn)))
            dot(x_m + wide_m * reach * math.cos(turn), y_m + deep_m * reach * math.sin(turn))
    middle = size / 2
    return view.shape([(middle + 14, middle), (middle - 10, middle - 9), (middle - 10, middle + 9)], 160)
