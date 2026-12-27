"""When the helper holds the box and when it lets go."""

import math

import pytest
from hive_sim_arena.true_places import Place
from hive_sim_rover.grip_helper import BOX_IN_GRIPPER_M, decide, seen_from

GOOD = BOX_IN_GRIPPER_M


@pytest.mark.parametrize(
    "held, gap_m, box, order",
    [
        (False, 0.127, GOOD, "attach"),
        (False, 0.146, GOOD, None),  # jaws still open around the box
        (False, 0.117, GOOD, None),  # jaws closed further than a box allows
        (False, 0.127, (0.05, 0.0, GOOD[2]), None),  # box is somewhere else
        (False, 0.127, (0.0, 0.0, GOOD[2] - 0.05), None),  # box is too low
        (True, 0.127, GOOD, None),
        (True, 0.1295, GOOD, None),
        (True, 0.131, GOOD, "detach"),
    ],
)
def test_decide(held, gap_m, box, order):
    assert decide(held, gap_m, box) == order


def test_seen_from():
    rover = Place(x_m=2.0, y_m=1.0, z_m=0.1, yaw_rad=math.pi / 2, tilt_rad=0.0)
    assert seen_from(rover, 2.0, 1.5, 0.3) == pytest.approx((0.5, 0.0, 0.2))
    assert seen_from(rover, 1.5, 1.0, 0.1) == pytest.approx((0.0, 0.5, 0.0))
