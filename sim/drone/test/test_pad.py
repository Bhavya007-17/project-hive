import cv2
import numpy as np
import pytest

from hive_sim_drone.pad import find_pad, offset_m

FOCAL, SIZE, HEIGHT = 405.7, (728, 544), 2.143
SIDE = FOCAL / HEIGHT
FLOOR, BLUE, WHITE = (184, 191, 191), (204, 31, 5), (255, 255, 255)


def draw(u, v, side=SIDE, turn_deg=0.0, blue=BLUE, white=WHITE, ring_inside=0.37):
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
    cv2.circle(picture, middle, int(ring_inside * side * n), blue, cv2.FILLED)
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


@pytest.mark.parametrize("u, v", [(90, 272), (638, 272), (364, 90), (364, 454)])
def test_pad_that_is_cut_off_does_not_count(u, v):
    """Only 5 pixels are missing, so its size still looks right."""
    assert 0 < SIDE / 2 - min(u, v, SIZE[0] - u, SIZE[1] - v) < 5
    assert find_pad(draw(u, v), FOCAL, HEIGHT) is None


@pytest.mark.parametrize("part", [0.7, 0.8, 1.2, 1.3])
def test_wrong_size_for_this_height(part):
    assert find_pad(draw(364, 272, side=SIDE * part), FOCAL, HEIGHT) is None


def test_plain_blue_sheet_is_no_pad():
    assert find_pad(draw(364, 272, white=BLUE), FOCAL, HEIGHT) is None


@pytest.mark.parametrize("ring_inside, white_part", [(0.45, 0.1), (0.2, 0.55)])
def test_too_little_and_too_much_white(ring_inside, white_part):
    """The pad with only its H, and the pad with a ring three times as wide. The real one has 0.31 of white."""
    picture = draw(364, 272, ring_inside=ring_inside)
    assert np.count_nonzero(np.all(picture == WHITE, axis=2)) / SIDE**2 == pytest.approx(white_part, abs=0.05)
    assert find_pad(picture, FOCAL, HEIGHT) is None


@pytest.mark.parametrize("color", [(13, 13, 204), (92, 92, 92), (31, 204, 5)], ids=["red", "gray", "green"])
def test_other_colors_are_no_pad(color):
    assert find_pad(draw(364, 272, blue=color), FOCAL, HEIGHT) is None


def test_offset_has_the_right_signs():
    """Higher in the picture is in front of the drone, further left is to its left. The pad is 1 m wide."""
    pad = find_pad(draw(264, 222), FOCAL, HEIGHT)
    assert offset_m(pad, FOCAL, (364, 272), HEIGHT) == pytest.approx((50 / SIDE, 100 / SIDE), abs=0.02)
    pad = find_pad(draw(404, 392), FOCAL, HEIGHT)
    assert offset_m(pad, FOCAL, (364, 272), HEIGHT) == pytest.approx((-120 / SIDE, -40 / SIDE), abs=0.02)
