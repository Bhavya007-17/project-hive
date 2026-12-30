"""Did the red box reach the home square, and did the drone hover and land? Plain functions on true positions.

A position is a Place of hive_sim_arena.true_places. The first question has a command, for the simulation that runs now:
    ros2 run hive_sim_bringup score

The rules are the checks in_zone, on and still of contracts/executive/lists.json, with the start values of their
margins, and the drone's numbers of task s9 (site/data/tasks.json). The lists have no limit for a tilt, so that one is ours.
"""

import cmath
import math
import time
from typing import NamedTuple

from hive_sim_arena.rooms import BOX_SIZE_M, DRONE_START, HOME_SIZE_M
from hive_sim_arena.true_places import TruePlaces
from hive_sim_drone.drone import HEIGHT_ON_GROUND_M, WORK_HEIGHT_M
from hive_sim_drone.drone import NAME as DRONE

RED_BOX = "red_box"
MULE = "mule_01"

DECK_HEIGHT_M = 0.2179  # both as in mule_description, a test compares them
DECK_SIZE_M = 0.508

ON_GAP_M = 0.03  # M-on
ON_OVERLAP = 0.9  # M-on-overlap
STILL_MPS = 0.005  # M-still
STILL_RADPS = 0.017  # M-still-yaw
STILL_TIME_S = 1.0  # M-still-time
STILL_GAP_S = 0.1  # guess: places further apart could hide a box that rocks
FLAT_RAD = 0.1  # guess: about 6 degrees. A box that leans on the edge of the deck or on the gripper is tilted more
WATCH_S = STILL_TIME_S + 0.2  # guess: a little more than the scorer needs
PATIENCE_S = 60.0  # guess, real seconds: the simulation may run slower than the clock on the wall

HOVER_TIME_S = 20.0  # these three from task s9
HOVER_ERROR_M = 0.2
LANDING_ERROR_M = 0.3
HOVER_GAP_S = 0.5  # guess: at 0.4 m/s the drone gets at most 0.1 m away and back in this time


class Check(NamedTuple):
    name: str
    ok: bool
    text: str


def in_home(place):
    """The middle is inside the home square."""
    return abs(place.x_m) <= HOME_SIZE_M / 2 and abs(place.y_m) <= HOME_SIZE_M / 2


def gap_to_deck_m(box, mule):
    """From the top of the deck up to the bottom of the box."""
    return box.z_m - BOX_SIZE_M / 2 - (mule.z_m + DECK_HEIGHT_M)


def share_over_deck(box, mule):
    """Share of the box's outline that lies over the deck, 0 to 1."""
    middle = complex(box.x_m - mule.x_m, box.y_m - mule.y_m) * cmath.rect(1, -mule.yaw_rad)
    turn = box.yaw_rad - mule.yaw_rad
    outline = [middle + cmath.rect(BOX_SIZE_M / math.sqrt(2), turn + math.pi / 4 + i * math.pi / 2) for i in range(4)]
    for _ in range(4):  # cut at one side of the deck, then turn the next side to the same place
        outline = [point * 1j for point in _up_to(outline, DECK_SIZE_M / 2)]
    area = sum((a.conjugate() * b).imag for a, b in zip(outline, outline[1:] + outline[:1])) / 2
    return area / BOX_SIZE_M**2


def _up_to(outline, limit_m):
    """The part of an outline whose x is not above the limit."""
    kept = []
    for a, b in zip(outline, outline[1:] + outline[:1]):
        if a.real <= limit_m:
            kept.append(a)
        if (a.real <= limit_m) != (b.real <= limit_m):
            kept.append(a + (b - a) * (limit_m - a.real) / (b.real - a.real))
    return kept


def on_deck(box, mule):
    flat = all(place.tilt_rad <= FLAT_RAD for place in (box, mule))
    return flat and abs(gap_to_deck_m(box, mule)) <= ON_GAP_M and share_over_deck(box, mule) >= ON_OVERLAP


def _track_of(name, track):
    """One thing alone, out of a list of (time in seconds, {model name: Place}), oldest first."""
    alone = []
    for time_s, places in track:
        if name not in places:
            raise ValueError(f"no position of {name} at {time_s} s")
        if alone and time_s <= alone[-1][0]:
            raise ValueError(f"time does not go forward: {alone[-1][0]} s, then {time_s} s")
        alone.append((time_s, places[name]))
    return alone


def _refuse_gaps(times, longest_s):
    gap = max(round(b - a, 3) for a, b in zip(times, times[1:]))  # Gazebo's clock ticks in milliseconds
    if gap > longest_s:
        raise ValueError(f"no position for {gap:.2f} s, at most {longest_s} s are allowed")


def highest_speeds(track):
    """Highest speed (m/s) and turning or tilting speed (rad/s) in the last second of a track.

    A track is a list of (time in seconds, Place), oldest first. Too short a track or a gap in it is an error, not a
    "still".
    """
    start_s = track[-1][0] - STILL_TIME_S if track else 0.0
    if not track or track[0][0] > start_s:
        raise ValueError(f"the track must be at least {STILL_TIME_S} s long")
    steps = [(a, b) for a, b in zip(track, track[1:]) if b[0] > start_s]
    _refuse_gaps([steps[0][0][0], *(b[0] for _, b in steps)], STILL_GAP_S)
    speeds, turns = [], []
    for (t0, a), (t1, b) in steps:
        speeds.append(math.dist(a[:3], b[:3]) / (t1 - t0))
        turned = abs(math.remainder(b.yaw_rad - a.yaw_rad, math.tau))
        turns.append(max(turned, abs(b.tilt_rad - a.tilt_rad)) / (t1 - t0))
    return max(speeds), max(turns)


def _stands_still(name, track):
    speed, turn = highest_speeds(_track_of(name, track))
    text = f"at most {speed:.4f} m/s and {turn:.4f} rad/s in the last {STILL_TIME_S} s"
    return Check(f"{name} stands still", speed < STILL_MPS and turn < STILL_RADPS, text)


def score(track):
    """The checks at the end of a run. The red box is delivered when all of them are ok.

    The track is a list of (time in seconds, {model name: Place}), oldest first.
    """
    still = [_stands_still(name, track) for name in (RED_BOX, MULE)]
    box, mule = track[-1][1][RED_BOX], track[-1][1][MULE]
    where = f"middle at x {box.x_m:.3f} m, y {box.y_m:.3f} m"
    deck = f"gap {gap_to_deck_m(box, mule):.4f} m, {share_over_deck(box, mule):.0%} over the deck, "
    deck += f"box tilted by {box.tilt_rad:.3f} rad, mule by {mule.tilt_rad:.3f} rad"
    return [
        Check(f"{RED_BOX} is in the home square", in_home(box), where),
        Check(f"{RED_BOX} is on the mule's deck", on_deck(box, mule), deck),
        *still,
    ]


def score_landing(track):
    """The checks at the end of a flight. The drone has landed where it started when all are ok. Track as in score."""
    still = _stands_still(DRONE, track)
    drone = track[-1][1][DRONE]
    off = math.dist(drone[:2], DRONE_START[:2])
    gap = drone.z_m - HEIGHT_ON_GROUND_M
    return [
        Check(f"{DRONE} is where it started", off <= LANDING_ERROR_M, f"{off:.3f} m from its start"),
        Check(
            f"{DRONE} stands on the ground",
            abs(gap) <= ON_GAP_M and drone.tilt_rad <= FLAT_RAD,
            f"gap {gap:.4f} m, tilted by {drone.tilt_rad:.3f} rad",
        ),
        still,
    ]


def score_hover(track, begin_s, end_s):
    """Did the drone keep its height from begin_s to end_s? The hover flight prints both times. Track as in score.

    The task has a limit for the height only, so the way to the side is told but not judged.
    """
    track = _track_of(DRONE, track)
    if not track or track[0][0] > begin_s or track[-1][0] < end_s:
        raise ValueError(f"the positions do not cover {begin_s} s to {end_s} s")
    hover = [(time_s, place) for time_s, place in track if begin_s <= time_s <= end_s]
    _refuse_gaps([begin_s, *(time_s for time_s, _ in hover), end_s], HOVER_GAP_S)
    length = round(end_s - begin_s, 3)
    error = max(abs(place.z_m - WORK_HEIGHT_M) for _, place in hover)
    side = max(math.dist(place[:2], hover[0][1][:2]) for _, place in hover)
    text = f"{length:.3f} s, at most {error:.3f} m from {WORK_HEIGHT_M} m and {side:.2f} m to the side"
    return Check(f"{DRONE} keeps its height", length >= HOVER_TIME_S and error <= HOVER_ERROR_M, text)


def watch(patience_s):
    """A track for score, from the simulation that runs now."""
    track, end_s = [], time.monotonic() + patience_s
    with TruePlaces(on_places=lambda at_s, places: track.append((at_s, places))):
        while not track or track[-1][0] - track[0][0] < WATCH_S:
            if time.monotonic() > end_s:
                raise RuntimeError(
                    f"Gazebo sent less than {WATCH_S} s of true places in {patience_s:.0f} s. Does the simulation run, "
                    "and has this terminal the same GZ_PARTITION?"
                )
            time.sleep(0.05)
    return track


def main(patience_s=PATIENCE_S):
    """Ends with 0 when the red box is delivered, with 1 when it is not, and with 2 when that cannot be said."""
    try:
        checks = score(watch(patience_s))
    except (RuntimeError, ValueError) as problem:
        print(f"no verdict: {problem}")
        return 2
    for check in checks:
        print(f"{'ok' if check.ok else 'NOT OK'}: {check.name}, {check.text}")
    delivered = all(check.ok for check in checks)
    print(f"{RED_BOX}: {'delivered' if delivered else 'NOT DELIVERED'}")
    return 0 if delivered else 1
