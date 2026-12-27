import cv2
import numpy as np
import pytest

from hive_sim_drone.pad import find_pad, offset_m

FOCAL, SIZE, HEIGHT = 405.7, (728, 544), 2.143
SIDE = FOCAL / HEIGHT
FLOOR, BLUE, WHITE = (184, 191, 191), (204, 31, 5), (255, 255, 255)


def draw(u, v, side=SIDE, turn_deg=0.0, blue=BLUE, white=WHITE):
    """The pad of sim/arena, drawn eight times larger and then made small, so that its edges are as soft as in a photo."""
    n = 8
    picture = np.full((SIZE[1] * n, SIZE[0] * n, 3), FLOOR, np.uint8)
    turn = np.radians(turn_deg)
    ahead, left = np.array([np.sin(turn), -np.cos(turn)]), np.array([-np.cos(turn), -np.sin(turn)])

    def box(middle, size, color):
        corners = [
            (np.array([u, v]) + side * ((middle[0] + a * size[0] / 2) * ahead + (middle[1] + b * size[1] / 2) * left))
            * n
            for a, b in ((1, 1), (1, -1), (-1, -1), (-1, 1))
        ]
        cv2.fillPoly(picture, [np.array(corners, np.int32)], color)

    box((0, 0), (1, 1), blue)
    middle = (int(u * n), int(v * n))
    cv2.circle(picture, middle, int(0.45 * side * n), white, cv2.FILLED)
    cv2.circle(picture, middle, int(0.37 * side * n), blue, cv2.FILLED)
    box((0, 0.16), (0.5, 0.08), white)
    box((0, -0.16), (0.5, 0.08), white)
    box((0, 0), (0.08, 0.24), white)
    return cv2.resize(picture, SIZE, interpolation=cv2.INTER_AREA)


@pytest.mark.parametrize("u, v, turn", [(364, 272, 0), (200, 150, 0), (500, 400, 20), (364, 272, 45)])
def test_finds_the_middle(u, v, turn):
    pad = find_pad(draw(u, v, turn_deg=turn), FOCAL, HEIGHT)
    assert (pad.u, pad.v) == pytest.approx((u, v), abs=1.5)
    assert pad.side == pytest.approx(SIDE, rel=0.03)


def test_empty_floor():
    assert find_pad(np.full((SIZE[1], SIZE[0], 3), FLOOR, np.uint8), FOCAL, HEIGHT) is None


def test_pad_that_is_cut_off_does_not_count():
    assert find_pad(draw(60, 272), FOCAL, HEIGHT) is None


@pytest.mark.parametrize("part", [0.7, 1.3])
def test_wrong_size_for_this_height(part):
    assert find_pad(draw(364, 272, side=SIDE * part), FOCAL, HEIGHT) is None


def test_plain_blue_sheet_is_no_pad():
    assert find_pad(draw(364, 272, white=BLUE), FOCAL, HEIGHT) is None


def test_red_and_gray_are_no_pad():
    assert find_pad(draw(364, 272, blue=(13, 13, 204)), FOCAL, HEIGHT) is None
    assert find_pad(draw(364, 272, blue=(92, 92, 92)), FOCAL, HEIGHT) is None


def test_offset_has_the_right_signs():
    """Higher in the picture is in front of the drone, further left is to its left."""
    pad = find_pad(draw(264, 172), FOCAL, HEIGHT)
    assert offset_m(pad, FOCAL, (364, 272), HEIGHT) == pytest.approx((100 / SIDE, 100 / SIDE), abs=0.02)
