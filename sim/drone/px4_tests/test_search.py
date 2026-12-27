"""The search flight, measured with Gazebo's true places: every box was in the down camera's view, and the drone landed."""

import asyncio
import math

from hive_sim_arena.rooms import BOX_SIZE_M, WALL_X_M, WALL_Y_M, make_room
from hive_sim_bringup.scorer import score_landing
from truth import Truth, told

from hive_sim_drone import search_flight
from hive_sim_drone.drone import DOWN_CAMERA_BELOW_BASE_M
from hive_sim_drone.flight import Flight
from hive_sim_drone.search_points import VIEW_ACROSS_RAD

SEED = 1  # the launch file's own default
PICTURE = (728, 544)
BOX_REACH_M = 0.09  # from the middle of a box to its corner, rounded up


def seen(place, box):
    """The whole box was in the view of a camera that hangs straight down. A tilted drone does not count."""
    across = (place.z_m - DOWN_CAMERA_BELOW_BASE_M - BOX_SIZE_M) * math.tan(VIEW_ACROSS_RAD / 2)
    along = across * PICTURE[1] / PICTURE[0]
    ahead, left = abs(box["x_m"] - place.x_m), abs(box["y_m"] - place.y_m)
    return place.tilt_rad < 0.05 and ahead < along - BOX_REACH_M and left < across - BOX_REACH_M


def test_search_flight(simulation):
    async def fly():
        async with Flight() as flight:
            await search_flight.plan(flight)
            print(f"the simulation ran at {flight.simulator_speed():.2f} of real time")
            return flight

    with Truth() as truth:
        flight = asyncio.run(fly())
    high = [(when, place) for when, place in truth.drone() if place.z_m > 2.0]
    views = {box["name"]: sum(seen(place, box) for _, place in high) for box in make_room(SEED)["boxes"]}
    # Half a second between two places, so that the times of single messages do not count
    fastest = max(math.dist(a[:2], b[:2]) / (t1 - t0) for (t0, a), (t1, b) in zip(high, high[30:], strict=False))
    to_a_wall = min(
        min(p.x_m - WALL_X_M[0], WALL_X_M[1] - p.x_m, p.y_m - WALL_Y_M[0], WALL_Y_M[1] - p.y_m) for _, p in high
    )
    landing = score_landing(truth.track)
    print(
        f"TRUE SEARCH FLIGHT: boxes in view {views}; at most {fastest:.2f} m/s; at least {to_a_wall:.2f} m from a wall; "
        f"own estimate at most {furthest_off(flight.track, truth.drone())}; landing {told(landing)}"
    )
    assert len(views) == 6 and all(views.values())
    assert fastest < 1.0 and to_a_wall > 0.5
    assert all(check.ok for check in landing)


def furthest_off(believed, true):
    """Where PX4's own estimate was furthest from the true place at the time its report came in, and what it was off."""
    worst, last = (-1.0, ""), 0
    for when, place in believed:
        while last + 1 < len(true) and true[last + 1][0] <= when:
            last += 1
        (now, real), (before, earlier) = true[last], true[max(0, last - 10)]
        speed = math.dist(real[:3], earlier[:3]) / (now - before) if now > before else 0.0
        off = math.dist(place, real[:3])
        text = f"{off:.3f} m off ({math.dist(place[:2], real[:2]):.3f} m sideways, {place[2] - real.z_m:+.3f} m in height, "
        text += f"at {when:.1f} s, flying {speed:.2f} m/s at {real.z_m:.2f} m)"
        worst = max(worst, (off, text))
    return worst[1]
