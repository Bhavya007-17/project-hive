"""Did the red box reach the home square, and did the drone hover and land? Plain functions on true positions.

The rules are the checks in_zone, on and still of contracts/executive/lists.json, with the start values of their
margins, and the drone's numbers of sim/TASK.md. The floor is flat, so the deck is taken as level and the box as
standing on one of its sides.
"""

import cmath
import math
from typing import NamedTuple

from hive_sim_arena.rooms import BOX_SIZE_M, HOME_SIZE_M, PAD_CENTER_M, PAD_SIZE_M
from hive_sim_drone.drone import HEIGHT_ON_GROUND_M, WORK_HEIGHT_M
from hive_sim_drone.drone import NAME as DRONE

RED_BOX = "red_box"
MULE = "mule_01"

DECK_HEIGHT_M = 0.2179  # both as in mule_description, a test compares them
DECK_SIZE_M = 0.508
FOOT_M = 0.11  # from the middle of the drone to each foot, ahead and to the side, as in drone_description (tested)

ON_GAP_M = 0.03  # M-on
ON_OVERLAP = 0.9  # M-on-overlap
STILL_MPS = 0.005  # M-still
STILL_RADPS = 0.017  # M-still-yaw
STILL_TIME_S = 1.0  # M-still-time

HOVER_TIME_S = 20.0  # TASK.md
HOVER_ERROR_M = 0.2  # TASK.md
LONGEST_GAP_S = 0.5  # guess: at 0.4 m/s the drone gets at most 0.1 m away and back in this time


class Place(NamedTuple):
    """The middle of a box, the point on the floor under the middle of the mule, or the drone's base_link, in the world."""

    x_m: float
    y_m: float
    z_m: float
    yaw_rad: float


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
    return abs(gap_to_deck_m(box, mule)) <= ON_GAP_M and share_over_deck(box, mule) >= ON_OVERLAP


def feet_on_pad(drone):
    """All four feet are over the pad."""
    middle = complex(drone.x_m - PAD_CENTER_M[0], drone.y_m - PAD_CENTER_M[1])
    first = complex(FOOT_M, FOOT_M) * cmath.rect(1, drone.yaw_rad)
    feet = [middle + first * 1j**i for i in range(4)]
    return all(max(abs(foot.real), abs(foot.imag)) <= PAD_SIZE_M / 2 for foot in feet)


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


def highest_speeds(track):
    """Highest speed (m/s) and turning speed (rad/s) in the last second of a track.

    A track is a list of (time in seconds, Place), oldest first. Too short a track is an error, not a "still".
    """
    start_s = track[-1][0] - STILL_TIME_S if track else 0.0
    if not track or track[0][0] > start_s:
        raise ValueError(f"the track must be at least {STILL_TIME_S} s long")
    speeds, turns = [], []
    for (t0, a), (t1, b) in zip(track, track[1:]):
        if t1 > start_s:
            speeds.append(math.dist(a[:3], b[:3]) / (t1 - t0))
            turns.append(abs(math.remainder(b.yaw_rad - a.yaw_rad, math.tau)) / (t1 - t0))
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
    deck = f"gap {gap_to_deck_m(box, mule):.4f} m, {share_over_deck(box, mule):.0%} over the deck"
    return [
        Check(f"{RED_BOX} is in the home square", in_home(box), where),
        Check(f"{RED_BOX} is on the mule's deck", on_deck(box, mule), deck),
        *still,
    ]


def score_landing(track):
    """The checks at the end of a flight. The drone has landed on the pad when all of them are ok. Track as in score."""
    still = _stands_still(DRONE, track)
    drone = track[-1][1][DRONE]
    ahead, left = drone.x_m - PAD_CENTER_M[0], drone.y_m - PAD_CENTER_M[1]
    gap = drone.z_m - HEIGHT_ON_GROUND_M
    return [
        Check(
            f"{DRONE} has all feet on the pad", feet_on_pad(drone), f"x {ahead:+.3f} m, y {left:+.3f} m from its middle"
        ),
        Check(f"{DRONE} stands on the ground", abs(gap) <= ON_GAP_M, f"gap {gap:.4f} m"),
        still,
    ]


def score_hover(track, begin_s, end_s):
    """Did the drone keep its height from begin_s to end_s? The hover flight prints both times. Track as in score.

    TASK.md has a limit for the height only, so the way to the side is told but not judged.
    """
    track = _track_of(DRONE, track)
    if not track or track[0][0] > begin_s or track[-1][0] < end_s:
        raise ValueError(f"the positions do not cover {begin_s} s to {end_s} s")
    hover = [(time_s, place) for time_s, place in track if begin_s <= time_s <= end_s]
    times = [begin_s, *(time_s for time_s, _ in hover), end_s]
    if (gap := max(b - a for a, b in zip(times, times[1:]))) > LONGEST_GAP_S:
        raise ValueError(f"no position of {DRONE} for {gap:.2f} s")
    length = round(end_s - begin_s, 3)  # Gazebo's clock ticks in milliseconds
    error = max(abs(place.z_m - WORK_HEIGHT_M) for _, place in hover)
    side = max(math.dist(place[:2], hover[0][1][:2]) for _, place in hover)
    text = f"{length:.3f} s, at most {error:.3f} m from {WORK_HEIGHT_M} m and {side:.2f} m to the side"
    return Check(f"{DRONE} keeps its height", length >= HOVER_TIME_S and error <= HOVER_ERROR_M, text)
