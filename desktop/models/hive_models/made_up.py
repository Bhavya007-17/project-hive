"""A made-up robot situation for the tests and the live scripts. No robot was in it, and its pictures are drawn."""

import json

from hive_common import pages

from .decide import Situation
from .pictures import Picture
from .scenes import lidar_top, wrist_view


NAMES = ("box_17", "rover-01/gripper", "rover-01/base", "mule-01/deck", "landing_pad", "search_area", "home_base.slot_mule")


def package(robot: str = "rover-01") -> dict:
    """The example package with every skill set to tested. The real ones still wait for their tests on the robot."""
    example = json.loads((pages.FOLDER / "package" / "examples" / f"package--{robot}.json").read_text("utf-8"))
    return example | {"skills": [card | {"state": "tested"} for card in example["skills"]]}


def rover_at_the_box() -> Situation:
    """The words of the shared example `model_call--rover-picks.json`, with two drawn pictures. The right step is pick."""
    call = json.loads((pages.FOLDER / "executive" / "examples" / "model_call--rover-picks.json").read_text("utf-8"))
    return Situation(call["saw"]["text"], NAMES, (
        Picture(wrist_view().url(), "wrist camera, GRAY, looks straight down on box_17. [0.3 s old, o721]", "o721"),
        Picture(lidar_top(box_m=(0.35, 0.0)).url(), "LiDAR points from above, 6 m by 6 m. You are the triangle in the "
                "middle and look to the right. [0.2 s old]"),
    ), attempt_id=call["attempt_id"], step=call["step"])
