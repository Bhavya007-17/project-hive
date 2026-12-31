import math

import numpy as np
import pytest

from hive_sim_drone.gimbal import level


def about(axis, angle_rad):
    """The rotation around x (0), y (1) or z (2)."""
    turn, (a, b) = np.eye(3), ((axis + 1) % 3, (axis + 2) % 3)
    turn[a, a] = turn[b, b] = math.cos(angle_rad)
    turn[b, a], turn[a, b] = math.sin(angle_rad), -math.sin(angle_rad)
    return turn


def quaternion(turn):
    w = math.sqrt(1 + np.trace(turn)) / 2
    return w, *((turn[b, a] - turn[a, b]) / (4 * w) for a, b in ((1, 2), (2, 0), (0, 1)))


@pytest.mark.parametrize("yaw_deg", [0, 90, -150])
@pytest.mark.parametrize(("roll_deg", "pitch_deg"), [(0, 0), (20, 0), (0, -20), (12, 15), (-20, 20)])
def test_the_camera_looks_straight_down_however_the_drone_tilts(roll_deg, pitch_deg, yaw_deg):
    body = about(2, math.radians(yaw_deg)) @ about(1, math.radians(pitch_deg)) @ about(0, math.radians(roll_deg))
    roll_joint, pitch_joint = level(*quaternion(body))
    plate = body @ about(0, roll_joint) @ about(1, pitch_joint)
    assert plate == pytest.approx(about(2, math.radians(yaw_deg)), abs=1e-9)
