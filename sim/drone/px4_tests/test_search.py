"""The search flight, measured with Gazebo's true places: every box was in the down camera's view, and the drone landed."""

import math
import subprocess

from truth import Truth

from hive_sim_arena.rooms import PAD_CENTER_M, WALL_X_M, WALL_Y_M, make_room
from hive_sim_drone.drone import DOWN_CAMERA_BELOW_BASE_M
from hive_sim_drone.search_points import VIEW_ACROSS_RAD

SEED = 1  # the launch file's own default
PICTURE = (728, 544)


def seen(row, box):
    """The whole box was in the view of a camera that hangs straight down. A tilted drone does not count."""
    _, x, y, z, tilt = row
    above_box = z - DOWN_CAMERA_BELOW_BASE_M - 0.127
    across = above_box * math.tan(VIEW_ACROSS_RAD / 2)
    along = across * PICTURE[1] / PICTURE[0]
    return tilt < 0.05 and abs(box["x_m"] - x) < along - 0.09 and abs(box["y_m"] - y) < across - 0.09


def test_search_flight(simulation):
    truth = Truth()
    result = subprocess.run(
        ["ros2", "run", "hive_sim_drone", "search_flight"], capture_output=True, text=True, timeout=300
    )
    print(result.stdout[-3000:], result.stderr[-1500:])
    assert result.returncode == 0
    high = [row for row in truth.track if row[3] > 2.0]
    views = {box["name"]: sum(seen(row, box) for row in high) for box in make_room(SEED)["boxes"]}
    print("TRUE VIEWS:", views)
    assert len(views) == 6 and all(views.values())
    # Half a second between two places, so that the times of single messages do not count
    fastest = max(math.dist(a[1:3], b[1:3]) / (b[0] - a[0]) for a, b in zip(high, high[30:], strict=False))
    room = min(min(r[1] - WALL_X_M[0], WALL_X_M[1] - r[1], r[2] - WALL_Y_M[0], WALL_Y_M[1] - r[2]) for r in high)
    print(f"TRUE SPEED: at most {fastest:.2f} m/s. TRUE DISTANCE to a wall: at least {room:.2f} m")
    assert fastest < 1.0 and room > 0.5
    _, x, y, z, tilt = truth.now()
    print(f"TRUE LANDING: x {x - PAD_CENTER_M[0]:+.3f} y {y - PAD_CENTER_M[1]:+.3f} from the middle, z {z:.3f}")
    assert math.hypot(x - PAD_CENTER_M[0], y - PAD_CENTER_M[1]) < 0.35 and z < 0.2 and tilt < 0.1
