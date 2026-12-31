"""A small world for the rover alone: one red box and a block as high as the mule's deck."""

import math

from hive_sim_arena import rooms, world

NAME = "rover_bench"
ROVER_FRONT_M = 0.181  # from base_link to its frame, which the LiDAR sees
DECK_GAP_M = 0.07  # site/notes/rover.md, between the rover and the front edge of a deck
DECK_HEIGHT_M = 0.2179
DECK = (ROVER_FRONT_M + DECK_GAP_M, 0.0, DECK_HEIGHT_M, 0.0)  # its front edge before the arm, and the way over it
# Away from the rover and along its front. Not over 0.5 m: a block of 0.508 or 0.60 m that stands on the floor within 1 m of the
# room's zero point let boxes fall through it in Gazebo, only where x and y are positive. Boxes on boxes and on a plate as high
# and as wide as the mule's deck stayed on top at 930 places of the room.
BLOCK_SIZE_M = (0.40, 0.49)
BLOCK_LEFT_M = 0.17  # guess: its middle stands so far left of DECK. On the right the arm needs room to reach the box
BLOCK_START_M = (DECK[0] + BLOCK_SIZE_M[0] / 2, BLOCK_LEFT_M, DECK_HEIGHT_M / 2)
BLOCK_MASS_KG = 20  # guess: nothing pushes it. It is no fixed model, so that a test can put it aside
BLOCK_COLOR = (0.35, 0.40, 0.45)
BOX_YAW_RAD = math.radians(-52)  # guess: right of the block, and a side of it looks toward the arm
BOX_START = {"name": "red_box", "x_m": 0.372, "y_m": -0.309, "z_m": rooms.BOX_SIZE_M / 2, "yaw_rad": round(BOX_YAW_RAD, 3)}


def bench_sdf(box=BOX_START):
    """The rover starts at (0, 0) and looks along x, toward the block."""
    shape = world.box_shape((*BLOCK_SIZE_M, DECK_HEIGHT_M))
    block = (
        f'<model name="block"><pose>{world.numbers(*BLOCK_START_M)} 0 0 0</pose>'
        f'<link name="link"><inertial><mass>{BLOCK_MASS_KG}</mass></inertial>'
        f'<collision name="block">{shape}</collision>{world.visual("block", shape, BLOCK_COLOR)}</link></model>\n'
    )
    return (
        world.HEAD.replace(f'<world name="{rooms.WORLD}">', f'<world name="{NAME}">')
        + world.floor()
        + block
        + world.test_box(box)
        + "</world>\n</sdf>\n"
    )
