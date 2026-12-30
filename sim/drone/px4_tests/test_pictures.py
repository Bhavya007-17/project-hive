"""Are the simulated pictures good enough to look around with, and to find something red from above?

The test flies the drone to places where the red box must be in a picture, and to one where it must not be. Only the
test knows where the box stands, from the rules that make the room. No program of the drone does.
"""

import asyncio
import math
from typing import NamedTuple

import cv2
import numpy as np
import pytest
from hive_sim_arena.rooms import WALL_X_M, WALL_Y_M, make_room
from rclpy.qos import qos_profile_sensor_data
from rclpy.time import Time
from sensor_msgs.msg import CompressedImage

from hive_sim_drone.drone import WORK_HEIGHT_M
from hive_sim_drone.flight import Flight

TOPICS = {"front": "/drone_01/front/color/image_raw/compressed", "down": "/drone_01/down/image_raw/compressed"}
TO_A_WALL_M = 1.0  # twice flight.wall_distance of contracts/package/examples/package--drone-01.json
LOOK_FROM_M = 2.5  # guess: far enough that the down camera cannot see the box, near enough for the front camera
RED = 50  # of 255, red over green, as in sim/arena/test/test_colors.py. The yellow tape has less
FRONT_PIXELS, DOWN_PIXELS = 100, 300  # guess: well below the 460 and 680 pixels of the first flight
MIDDLE_SHARE = 0.1  # guess: a patch this near to the middle, as a share of the picture's width, is in the middle


def inside(x, y):
    return min(x - WALL_X_M[0], WALL_X_M[1] - x, y - WALL_Y_M[0], WALL_Y_M[1] - y) >= TO_A_WALL_M


def red_box(seed):
    [box] = [box for box in make_room(seed)["boxes"] if box["name"] == "red_box"]
    return box["x_m"], box["y_m"]


def place_to_look_from(box):
    """A place inside the walls from which the box is LOOK_FROM_M away, and the yaw that turns the front toward it."""
    for step in range(16):
        yaw_rad = step * math.tau / 16
        place = box[0] - LOOK_FROM_M * math.cos(yaw_rad), box[1] - LOOK_FROM_M * math.sin(yaw_rad)
        if inside(*place):
            return place, yaw_rad
    raise ValueError(f"no place inside the walls is {LOOK_FROM_M} m away from {box}")


# Boxes stand anywhere on the floor. The drone can only hover over one that is not too near to a wall
SEED = next(seed for seed in range(1, 1000) if inside(*red_box(seed)))


class Patch(NamedTuple):
    """The largest connected patch of red pixels. The middle is counted from the middle of the picture, right and down."""

    pixels: int
    right_px: float
    down_px: float
    width_px: int


def red_patch(picture):
    blue, green, red = (picture[..., i].astype(int) for i in range(3))
    count, _, sizes, middles = cv2.connectedComponentsWithStats((red - green > RED).astype(np.uint8))
    height, width = picture.shape[:2]
    if count == 1:  # only the background
        return Patch(0, math.nan, math.nan, width)
    largest = 1 + int(np.argmax(sizes[1:, cv2.CC_STAT_AREA]))
    x, y = middles[largest]
    return Patch(int(sizes[largest, cv2.CC_STAT_AREA]), x - (width - 1) / 2, y - (height - 1) / 2, width)


async def look(flight, arrived, name, folder):
    """The red patches in all pictures of the next two seconds. Older pictures may show the way here."""
    begin_s = flight.clock.now_s()
    await flight.wait(2)
    patches = {}
    for camera, messages in arrived.items():
        new = [message for message in messages if Time.from_msg(message.header.stamp).nanoseconds / 1e9 > begin_s]
        pictures = [cv2.imdecode(np.frombuffer(message.data, np.uint8), cv2.IMREAD_COLOR) for message in new]
        assert len(pictures) >= 5, f"only {len(pictures)} pictures of the {camera} camera in 2 s"
        cv2.imwrite(str(folder / f"{name}-{camera}.png"), pictures[-1])
        patches[camera] = [red_patch(picture) for picture in pictures]
        sizes = [patch.pixels for patch in patches[camera]]
        last = patches[camera][-1]
        where = f", the last one {last.right_px:.0f} px right of and {last.down_px:.0f} px below the middle"
        print(
            f"PICTURES {name}, {camera}: red patch of {min(sizes)} to {max(sizes)} pixels in {len(sizes)} pictures"
            f"{where if last.pixels else ''}",
            flush=True,
        )
    return patches


@pytest.fixture(scope="module")
def patches(simulation):
    box = red_box(SEED)
    place, toward_rad = place_to_look_from(box)
    print(f"seed {SEED}, red box at {box}, looking from {place}, pictures in {simulation.parent}")

    async def fly():
        async with Flight() as flight:
            arrived = {camera: [] for camera in TOPICS}
            for camera, topic in TOPICS.items():
                flight.clock.node.create_subscription(
                    CompressedImage, topic, arrived[camera].append, qos_profile_sensor_data
                )
            await flight.take_off()
            await flight.fly_to((*place, WORK_HEIGHT_M), toward_rad + math.pi)
            away = await look(flight, arrived, "turned-away", simulation.parent)
            await flight.fly_to((*place, WORK_HEIGHT_M), toward_rad)
            toward = await look(flight, arrived, "turned-toward", simulation.parent)
            await flight.fly_to((*box, WORK_HEIGHT_M))
            above = await look(flight, arrived, "above", simulation.parent)
            await flight.land_at_start()
            return {"away": away, "toward": toward, "above": above}

    return asyncio.run(fly())


pytestmark = pytest.mark.parametrize("simulation", [SEED], indirect=True, ids=[f"seed{SEED}"])


def test_nothing_is_red_while_the_box_is_behind_the_drone(patches):
    """Without this, the other two could pass on a red propeller."""
    assert max(patch.pixels for camera in TOPICS for patch in patches["away"][camera]) == 0


def test_front_picture_shows_the_red_box_ahead(patches):
    for patch in patches["toward"]["front"]:
        assert patch.pixels > FRONT_PIXELS and abs(patch.right_px) < MIDDLE_SHARE * patch.width_px
    assert all(patch.pixels == 0 for patch in patches["toward"]["down"])


def test_down_picture_shows_the_red_box_below(patches):
    for patch in patches["above"]["down"]:
        off_px = math.hypot(patch.right_px, patch.down_px)
        assert patch.pixels > DOWN_PIXELS and off_px < MIDDLE_SHARE * patch.width_px
