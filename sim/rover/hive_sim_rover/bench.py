"""A small world for the rover alone: one red box and a block as high as the mule's deck."""

import math

from hive_sim_arena import rooms, world

NAME = "rover_bench"
HANDOFF_GAP_M = 0.05  # between the rover's left side and the front edge of the deck, TASK.md
ROVER_LEFT_SIDE_M = 0.275
DECK_HEIGHT_M = 0.2179
DECK = (0.0, ROVER_LEFT_SIDE_M + HANDOFF_GAP_M, DECK_HEIGHT_M, math.pi / 2)  # middle of its front edge and the way over it
DECK_SIZE_M = (0.60, 0.40)  # along the rover, away from the rover. Only has to be larger than the box
BLOCK_COLOR = (0.35, 0.40, 0.45)
BOX_START = {"name": "red_box", "x_m": 0.363, "y_m": 0.1125, "z_m": rooms.BOX_SIZE_M / 2, "yaw_rad": 0.0}


def bench_sdf(box=BOX_START):
    """The rover starts at (0, 0) and looks along x, so the block is at its left side."""
    long, deep = DECK_SIZE_M
    shape = world.box_shape((long, deep, DECK_HEIGHT_M))
    place = (0, ROVER_LEFT_SIDE_M + HANDOFF_GAP_M + deep / 2, DECK_HEIGHT_M / 2)
    block = f'<collision name="block">{shape}</collision>' + world.visual("block", shape, BLOCK_COLOR)
    return (
        world.HEAD.replace(f'<world name="{rooms.WORLD}">', f'<world name="{NAME}">')
        + world.floor()
        + world.fixed_model("block", block, place)
        + world.test_box(box)
        + "</world>\n</sdf>\n"
    )
