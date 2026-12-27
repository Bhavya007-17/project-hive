"""Points of Gemini Robotics-ER 2, turned into pixels. It gives [y, x], each from 0 to 1000, y first.

Form: https://ai.google.dev/gemini-api/docs/robotics-overview, read 2026-12-27. The model stays off until the people in
the lab have agreed (`consent` in hive.model_slot/v1), and a point only suggests where to look.
"""

from dataclasses import dataclass

from .decide import first_error

SCALE = 1000
_NUMBER = {"type": "number", "minimum": 0, "maximum": SCALE}
FORM = {
    "type": "object", "additionalProperties": False, "required": ["points"],
    "properties": {"points": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["point", "label"],
        "properties": {"point": {"type": "array", "description": "[y, x], each from 0 to 1000", "items": _NUMBER,
                                 "minItems": 2, "maxItems": 2},
                       "label": {"type": "string"}}}}},
}


@dataclass(frozen=True)
class Pixel:
    column: int  # from the left edge, 0 first
    row: int  # from the top edge, 0 first
    label: str


def to_pixels(answer: dict, width_px: int, height_px: int) -> list[Pixel]:
    """The pixel under each point, in the picture that was sent. ValueError with the first error when the form is wrong."""
    if wrong := first_error(answer, FORM):
        raise ValueError(wrong)
    return [Pixel(_pixel(x, width_px), _pixel(y, height_px), found["label"])
            for found in answer["points"] for y, x in [found["point"]]]


def _pixel(value: float, size_px: int) -> int:
    return min(int(value * size_px / SCALE), size_px - 1)  # 1000 is the far edge, which belongs to the last pixel
