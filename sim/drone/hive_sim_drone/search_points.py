"""Where the search flight goes."""

import math

from hive_sim_arena.rooms import BOX_AREA_X_M, BOX_AREA_Y_M, BOX_SIZE_M

from hive_sim_drone.drone import DOWN_CAMERA_BELOW_BASE_M, WORK_HEIGHT_M
from hive_sim_drone.route import search_lanes

VIEW_ACROSS_RAD = math.radians(83.8)


def search_points():
    """Places over the area with the boxes. The view counts at the top of a box, where it is narrowest."""
    above_box = WORK_HEIGHT_M - DOWN_CAMERA_BELOW_BASE_M - BOX_SIZE_M
    margin = BOX_SIZE_M  # a box may stick out over the area of the middles
    area_y = (BOX_AREA_Y_M[0] - margin, BOX_AREA_Y_M[1] + margin)
    return search_lanes(BOX_AREA_X_M, area_y, 2 * above_box * math.tan(VIEW_ACROSS_RAD / 2))
