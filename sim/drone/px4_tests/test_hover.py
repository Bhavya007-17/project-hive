"""The flight of TASK.md, measured with Gazebo's true places and Gazebo's clock."""

import re
import subprocess

from truth import Truth

from hive_sim_arena.rooms import PAD_CENTER_M


def test_hovers_20_s_at_2_25_m_and_lands_on_the_pad(simulation):
    truth = Truth()
    result = subprocess.run(
        ["ros2", "run", "hive_sim_drone", "hover_flight"], capture_output=True, text=True, timeout=300
    )
    print(result.stdout[-2500:], result.stderr[-1500:])
    assert result.returncode == 0
    begin, end = (float(re.search(rf"HOVER {word} ([\d.]+)", result.stdout)[1]) for word in ("BEGIN", "END"))
    hover = truth.between(begin, end)
    assert end - begin >= 20.0 and len(hover) > 200
    heights = [row[3] for row in hover]
    print(f"TRUE HEIGHT for {end - begin:.2f} s: {min(heights):.3f} to {max(heights):.3f} m, {len(hover)} places")
    assert all(abs(height - 2.25) <= 0.2 for height in heights)
    to_the_side = min(row[2] for row in truth.track)
    print(f"TRUE SIDE STEP: {PAD_CENTER_M[1] - to_the_side:.3f} m")
    assert 0.85 <= PAD_CENTER_M[1] - to_the_side <= 1.15
    _, x, y, z, tilt = truth.now()
    print(
        f"TRUE LANDING: x {x - PAD_CENTER_M[0]:+.3f} y {y - PAD_CENTER_M[1]:+.3f} from the middle, z {z:.3f}, tilt {tilt:.3f}"
    )
    assert abs(x - PAD_CENTER_M[0]) < 0.35 and abs(y - PAD_CENTER_M[1]) < 0.35 and z < 0.2 and tilt < 0.1
