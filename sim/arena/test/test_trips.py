"""How the mule measures the gap to the rover, with made-up scans. No simulation runs here."""

import math
import random
from types import SimpleNamespace

import pytest
from hive_sim_arena.trips import DECK_FRONT_M, HANDOFF_GAP_M, LASER_X_M, gap_to_rover_m

BEAMS = 500


def scan(gap_m, half_width_m=0.275, turned=0.0, far_m=3.0, left_m=0.0):
    """A rover with a flat front across the mule's way, nothing else nearer than far_m. Its middle is left_m beside the mule's."""
    noise, step = random.Random(1), math.tau / BEAMS
    front = DECK_FRONT_M + gap_m - LASER_X_M
    ranges = []
    for number in range(BEAMS):
        angle = -math.pi + number * step
        distance = front / math.cos(angle - turned) if math.cos(angle - turned) > 0.05 else math.inf
        seen = abs(distance * math.sin(angle) - left_m) <= half_width_m if math.isfinite(distance) else False
        ranges.append((distance if seen else far_m) + noise.gauss(0, 0.01))
    ranges[:100] = [math.nan] * 100  # the filter takes the mule itself out
    return SimpleNamespace(ranges=ranges, angle_min=-math.pi, angle_increment=step)


@pytest.mark.parametrize("gap", [0.30, 0.10, HANDOFF_GAP_M, 0.03])
def test_gap_to_the_front_of_the_rover(gap):
    assert gap_to_rover_m([scan(gap)] * 5) == pytest.approx(gap, abs=0.005)


@pytest.mark.parametrize("left", [0.12, -0.12])
def test_gap_to_a_rover_that_stands_beside_its_place(left):
    """So far beside the arm is tested too, in test_picking.py of the rover."""
    assert gap_to_rover_m([scan(HANDOFF_GAP_M, left_m=left)] * 5) == pytest.approx(HANDOFF_GAP_M, abs=0.005)


def test_without_a_rover_it_measures_nothing():
    empty = scan(0.1)
    empty.ranges = [math.inf] * BEAMS
    with pytest.raises(RuntimeError, match="nothing in front"):
        gap_to_rover_m([empty] * 5)


@pytest.mark.parametrize(
    "other", [{"half_width_m": 0.06}, {"turned": 0.5}], ids=["a box", "a rover that stands askew"]
)
def test_other_things_are_no_flat_front(other):
    with pytest.raises(RuntimeError, match="no flat front"):
        gap_to_rover_m([scan(0.1, **other)] * 5)
