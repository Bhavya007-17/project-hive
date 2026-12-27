"""Finds the blue landing pad in a picture of the down camera."""

from dataclasses import dataclass

import cv2
import numpy as np

PAD_SIZE_M = 1.0
SIZE_ERROR = 0.15  # guess: how far the seen size may be from the real one
BLUE_LOW, BLUE_HIGH = (100, 120, 40), (130, 255, 255)  # hue, saturation, value in OpenCV's ranges. Simulated light only
WHITE_PART = (0.15, 0.45)  # ring and H cover 0.31 of the pad


@dataclass(frozen=True)
class Pad:
    """Middle and side length of the pad in pixels."""

    u: float
    v: float
    side: float


def find_pad(picture, focal_px, height_m):
    """The pad in a BGR picture taken from the given height above the floor, or None.

    It must be blue, square, as large as a 1.0 m sheet must look from there, wholly in the picture, and have white in it.
    """
    blue = cv2.inRange(cv2.cvtColor(picture, cv2.COLOR_BGR2HSV), BLUE_LOW, BLUE_HIGH)
    outlines, _ = cv2.findContours(blue, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not outlines:
        return None
    outline = max(outlines, key=cv2.contourArea)
    (u, v), sides, _ = cv2.minAreaRect(outline)
    expected = PAD_SIZE_M * focal_px / height_m
    if any(abs(side - expected) > SIZE_ERROR * expected for side in sides):
        return None
    x, y, width, height = cv2.boundingRect(outline)
    if x == 0 or y == 0 or x + width == picture.shape[1] or y + height == picture.shape[0]:
        return None
    inside = np.zeros_like(blue)
    cv2.drawContours(inside, [outline], -1, 255, cv2.FILLED)
    not_blue = cv2.countNonZero(cv2.bitwise_and(inside, cv2.bitwise_not(blue))) / cv2.countNonZero(inside)
    if not WHITE_PART[0] < not_blue < WHITE_PART[1]:
        return None
    return Pad(u, v, sum(sides) / 2)


def offset_m(pad, focal_px, middle_px, height_m):
    """How far the pad's middle is in front of the camera and to its left. The top of the picture is the drone's front."""
    return (middle_px[1] - pad.v) * height_m / focal_px, (middle_px[0] - pad.u) * height_m / focal_px
