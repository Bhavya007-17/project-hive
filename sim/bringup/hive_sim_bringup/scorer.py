"""Did the red box reach the home square? The rules, as plain functions on true positions.

They are the checks in_zone, on and still of contracts/executive/lists.json, with the start values of their margins.
The floor is flat, so the deck is taken as level and the box as standing on one of its sides.
"""

import cmath
import math
from typing import NamedTuple

from hive_sim_arena.rooms import BOX_SIZE_M, HOME_SIZE_M

RED_BOX = "red_box"
MULE = "mule_01"

DECK_HEIGHT_M = 0.2179  # both as in mule_description, a test compares them
DECK_SIZE_M = 0.508

ON_GAP_M = 0.03  # M-on
ON_OVERLAP = 0.9  # M-on-overlap
STILL_MPS = 0.005  # M-still
STILL_RADPS = 0.017  # M-still-yaw
STILL_TIME_S = 1.0  # M-still-time


class Place(NamedTuple):
    """The middle of a box, or the point on the floor under the middle of a robot, in the world frame."""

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


def highest_speeds(track):
    """Highest speed (m/s) and turning speed (rad/s) in the last second of a track.

    A track is a list of (time in seconds, Place), oldest first. Too short a track is an error, not a "still".
    """
    start_s = track[-1][0] - STILL_TIME_S if track else 0.0
    if not track or track[0][0] > start_s:
        raise ValueError(f"the track must be at least {STILL_TIME_S} s long")
    speeds, turns = [], []
    for (t0, a), (t1, b) in zip(track, track[1:]):
        if t1 <= t0:
            raise ValueError(f"time does not go forward: {t0} s, then {t1} s")
        if t1 > start_s:
            speeds.append(math.dist(a[:3], b[:3]) / (t1 - t0))
            turns.append(abs(math.remainder(b.yaw_rad - a.yaw_rad, math.tau)) / (t1 - t0))
    return max(speeds), max(turns)


def score(track):
    """The checks at the end of a run. The red box is delivered when all of them are ok.

    The track is a list of (time in seconds, {model name: Place}), oldest first.
    """
    for time_s, places in track:
        if missing := {RED_BOX, MULE} - places.keys():
            raise ValueError(f"no position of {', '.join(sorted(missing))} at {time_s} s")
    checks = []
    for name in (RED_BOX, MULE):
        speed, turn = highest_speeds([(time_s, places[name]) for time_s, places in track])
        text = f"at most {speed:.4f} m/s and {turn:.4f} rad/s in the last {STILL_TIME_S} s"
        checks.append(Check(f"{name} stands still", speed < STILL_MPS and turn < STILL_RADPS, text))
    box, mule = track[-1][1][RED_BOX], track[-1][1][MULE]
    where = f"middle at x {box.x_m:.3f} m, y {box.y_m:.3f} m"
    deck = f"gap {gap_to_deck_m(box, mule):.4f} m, {share_over_deck(box, mule):.0%} over the deck"
    return [
        Check(f"{RED_BOX} is in the home square", in_home(box), where),
        Check(f"{RED_BOX} is on the mule's deck", on_deck(box, mule), deck),
        *checks,
    ]
