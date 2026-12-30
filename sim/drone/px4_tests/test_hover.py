"""The hover flight of task s9, measured with Gazebo's true places on Gazebo's clock."""

import re
import subprocess

from hive_sim_arena.rooms import DRONE_START
from hive_sim_bringup.scorer import score_hover, score_landing
from truth import Truth, told


def test_hovers_20_s_at_2_25_m_and_lands_where_it_started(simulation):
    with Truth() as truth:
        result = subprocess.run(
            ["ros2", "run", "hive_sim_drone", "hover_flight"], capture_output=True, text=True, timeout=300
        )
    print(result.stdout[-2500:], result.stderr[-1500:])
    assert result.returncode == 0
    begin, end = (float(re.search(rf"HOVER {word} ([\d.]+)", result.stdout)[1]) for word in ("BEGIN", "END"))
    heights = [place.z_m for when, place in truth.drone() if begin <= when <= end]
    side_step = DRONE_START[1] - min(place.y_m for _, place in truth.drone())
    hover, landing = score_hover(truth.track, begin, end), score_landing(truth.track)
    print(
        f"TRUE HOVER FLIGHT: {told([hover])}, height {min(heights):.3f} to {max(heights):.3f} m; "
        f"side step {side_step:.3f} m; landing {told(landing)}"
    )
    assert hover.ok
    assert 0.85 <= side_step <= 1.15
    assert all(check.ok for check in landing)
