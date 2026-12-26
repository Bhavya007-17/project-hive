"""The seven rules of the floor: on the map before the drone flies, and again in the picture that ties red to a box.

Every distance here is between two centers, except the ones to walls and other things, which shared perception measures
from the edge of the box or of the search area.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from itertools import combinations

from . import rules, worldq
from .ctx import CheckCtx
from .errors import WorldDown
from .margins import Margins
from .types import Fleet

SEARCH_AREA = "search_area"  # contracts/mission/mission.jsonl, the zone of the map task
WORDS_MAX = 200  # contracts/executive/arena_report.schema.json


def distance(a: dict, b: dict) -> float:
    """Between two places. Five digits take away what the subtraction adds: 1.65 minus 1 gives 0.6499999999999999."""
    return round(math.hypot(a["x_m"] - b["x_m"], a["y_m"] - b["y_m"]), 5)


def _rule(rule: str, verdict: str, words: str = "", value: float | None = None, about: Iterable[str] = ()) -> dict:
    made: dict = {"rule": rule, "verdict": verdict}
    if value is not None and math.isfinite(value):
        made["value"] = round(value, 3)
    if verdict != "proved":
        if about := list(about):
            made["about"] = about
        made["words"] = words[:WORDS_MAX]
    return made


def verdict_of(entries: Iterable[dict]) -> str:
    """Failed when one is failed, else unproven when one is unproven, else proved."""
    found = {entry["verdict"] for entry in entries}
    return next((v for v in ("failed", "unproven") if v in found), "proved" if found else "unproven")


# ---- one function for each rule

def _count(boxes: list[dict], least: float) -> dict:
    if not boxes:
        return _rule("count", "unproven", "The map shows no box yet.")
    names = [box["name"] for box in boxes]
    if twice := sorted({name for name in names if names.count(name) > 1}):
        # Two records of one box are not two boxes, and nobody knows which of the two is right.
        return _rule("count", "unproven", f"The map names {', '.join(twice)} more than once.", about=twice)
    thin = [box["name"] for box in boxes if box["lidar_points"] < least]
    clear = len(boxes) - len(thin)
    if clear == rules.ARENA_BOXES:
        return _rule("count", "proved")
    seen = f" {', '.join(thin)} got fewer than {least:.0f} LiDAR points." if thin else ""
    return _rule("count", "failed", f"The floor needs {rules.ARENA_BOXES} boxes, the map shows {clear}.{seen}", clear, thin)


def _judge_gap(gap: float, sigma: float, margins: Margins) -> str:
    need = margins.number("M-box-gap")
    if gap >= need:
        return "proved"
    return "failed" if gap < round(need - margins.number("M-box-gap-band") * sigma, 5) else "unproven"


def _gap_rule(verdict: str, gap: float, about: Iterable[str], margins: Margins) -> dict:
    about = list(about)
    if verdict == "failed":
        pair = " and ".join(about) or "the two nearest boxes"
        words = f"Move {pair} apart: {margins.number('M-box-gap'):.2f} m between their centers."
    else:
        words = "Too close to be sure: move the two boxes apart."
    return _rule("spacing", verdict, words, gap, about)


def _spread(a: dict, b: dict) -> float:
    """The error of the distance of two places, along the line between them. An error that nobody names is endless."""
    apart = math.hypot(a["x_m"] - b["x_m"], a["y_m"] - b["y_m"])
    # At one and the same spot no line runs between the two, so the error of every direction counts.
    along = ((a["x_m"] - b["x_m"]) / apart, (a["y_m"] - b["y_m"]) / apart) if apart else (1.0, 1.0)
    return math.hypot(*(part * place.get(f"sigma_{axis}_m", math.inf) for place in (a, b)
                        for part, axis in zip(along, "xy", strict=True) if part))


def _spacing(boxes: list[dict], margins: Margins) -> dict:
    if len(boxes) < 2:
        return _rule("spacing", "unproven", "The map shows fewer than two boxes.")
    pairs = []
    for a, b in combinations(boxes, 2):
        gap = distance(a["pose"], b["pose"])
        pairs.append((_judge_gap(gap, _spread(a["pose"], b["pose"]), margins), gap, (a["name"], b["name"])))
    worst, gap, names = min(pairs, key=lambda pair: (("failed", "unproven", "proved").index(pair[0]), pair[1]))
    return _gap_rule(worst, gap, names, margins)


def _clearance(boxes: list[dict], walls_m: list[float], need: float) -> dict:
    if not boxes or len(walls_m) != len(boxes) or any(math.isnan(w) for w in walls_m):
        return _rule("clearance", "unproven", "Nobody knows yet how far every box is from the walls and other things.")
    least = min(walls_m)
    near = [box["name"] for box, apart in zip(boxes, walls_m, strict=True) if apart < need]
    words = f"Move {' and '.join(near)} away from the wall or thing beside it: {need:.2f} m must stay free."
    return _rule("clearance", "failed" if near else "proved", words, least, near)


def _walls(area_wall_m: float | None, most: float) -> dict:
    if area_wall_m is None or math.isnan(area_wall_m):
        return _rule("walls", "unproven", "The map does not show yet how far the walls are from the search area.")
    words = f"No wall or fixed thing stands within {most:.0f} m of the search area. The rover needs one to know its place."
    return _rule("walls", "proved" if area_wall_m <= most else "failed", words, area_wall_m)


def _off_line(point: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
    length = math.dist(a, b)
    if length == 0:
        return math.inf
    return round(abs((b[0] - a[0]) * (point[1] - a[1]) - (b[1] - a[1]) * (point[0] - a[0])) / length, 5)


def _no_grid(boxes: list[dict], margins: Margins, robot_places: list[tuple[float, float]]) -> dict:
    """Two kinds of rows look alike from another side: three boxes with even gaps, and a row that points at the rover."""
    if len(boxes) < 3:
        return _rule("no_grid", "unproven", "The map shows fewer than three boxes.")
    wide, even = margins.number("M-grid"), margins.number("M-grid-gap")
    places = {box["name"]: (box["pose"]["x_m"], box["pose"]["y_m"]) for box in boxes}
    for names in combinations(places, 3):
        # The two that are farthest apart are the ends of the row.
        first, last = max(combinations(names, 2), key=lambda pair: math.dist(places[pair[0]], places[pair[1]]))
        middle = next(name for name in names if name not in (first, last))
        a, m, b = places[first], places[middle], places[last]
        if _off_line(m, a, b) > wide:
            continue
        if round(abs(math.dist(a, m) - math.dist(m, b)), 5) <= even:
            return _rule("no_grid", "failed", f"Move {middle}: {first}, {middle} and {last} stand in an even row.",
                         about=(first, middle, last))
        if any(_off_line(robot, a, b) <= wide for robot in robot_places):
            return _rule("no_grid", "failed", f"Move {middle}: {first}, {middle} and {last} stand in a row that points at the rover.",
                         about=(first, middle, last))
    return _rule("no_grid", "proved")


def _outlines(outline_m: float | None, need: float) -> dict:
    if outline_m is None:
        return _rule("outlines_differ", "unproven", "The packages of the rover and the mule do not both give an outline.")
    words = f"Seen from above, the rover and the mule must differ by {need:.2f} m in length or width."
    return _rule("outlines_differ", "proved" if outline_m >= need else "failed", words, outline_m)


# ---- the two reports

def on_map(objects: list[dict], walls_m: list[float], margins: Margins, one_view: bool | None,
           robot_places: list[tuple[float, float]], *, area_wall_m: float | None = None,
           outline_m: float | None = None) -> list[dict]:
    """The seven rules on the map. `walls_m` holds, for each object in turn, the free distance to the next wall or thing.

    `one_view` is None when nobody could say. `robot_places` are the places the rover comes from. `area_wall_m` is the
    distance from the search area to the next wall, infinite when a mapped area has none, None when it is not known.
    """
    seen = {True: ("proved", ""), False: ("failed", "The drone finds no place that shows all boxes and the rover. Move the boxes closer."),
            None: ("unproven", "Shared perception could not say whether one picture shows all boxes and the rover.")}[one_view]
    return [_count(objects, margins.number("M-pts-min")), _spacing(objects, margins),
            _clearance(objects, walls_m, margins.number("M-box-clear")), _walls(area_wall_m, margins.number("M-walls")),
            _no_grid(objects, margins, robot_places), _rule("one_view", *seen), _outlines(outline_m, margins.number("M-outline"))]


def from_match(match: dict, report_before: dict | None, objects: list[dict], margins: Margins) -> list[dict]:
    """The rules in the picture of a match: count and spacing as the picture shows them, the rest from the report before."""
    before = {entry["rule"]: entry for entry in (report_before or {}).get("rules", ())}
    boxes, gap = match.get("boxes_in_picture"), match.get("smallest_gap_m")
    need = rules.ARENA_BOXES
    if boxes is None:
        count = _rule("count", "unproven", "The match does not say how many boxes the picture shows.")
        view = _rule("one_view", "unproven", "The match does not say how many boxes the picture shows.")
    else:
        count = _rule("count", "proved" if boxes == need else "failed", f"The picture shows {boxes} boxes, the floor needs {need}.")
        view = _rule("one_view", "proved" if boxes >= need else "unproven", f"The picture shows only {boxes} of {need} boxes.")
    if gap is None or "sigma_gap_m" not in match:
        spacing = _rule("spacing", "unproven", "The picture does not show how far the boxes are apart.")
    else:
        spacing = _gap_rule(_judge_gap(gap, match["sigma_gap_m"], margins), gap, (), margins)
    fresh = {entry["rule"]: entry for entry in on_map(objects, [], margins, None, [])}
    found = {**fresh, **before, "count": count, "spacing": spacing, "one_view": view}
    return [found[name] for name in ("count", "spacing", "clearance", "walls", "no_grid", "one_view", "outlines_differ")]


def report(mission_id: str, made_at: float, tested_in: str, rules_: list[dict], observation_ids: list[str]) -> dict:
    return {"schema": "hive.arena_report/v1", "mission_id": mission_id, "made_at": made_at, "tested_in": tested_in,
            "rules_id": rules.ARENA_RULES, "verdict": verdict_of(rules_), "rules": rules_, "observation_ids": observation_ids}


def in_picture(c: CheckCtx, attempt_id: str) -> dict | None:
    """The report that belongs to the match this attempt has read; None when it read none. For the row `arena_checked`.

    A bound match is tested in its picture after every read. One that is not bound only after a look sent for the match;
    the search flight itself is no such look.
    """
    attempt, match = c.state.attempts.get(attempt_id), c.mem.last_match
    if not match or not attempt or c.mem.replies.get(f"match:{match['match_id']}") != attempt_id:
        return None
    if attempt.kind != "observe" and match["result"] != "bound":
        return None
    number = int(match["match_id"][1:])
    seen = [o["observation_id"] for o in c.mem.observations.values()
            if o["observer"] == match["color_seen_by"] and o["captured_at"] == match["captured_at"] and int(o["observation_id"][1:]) < number]
    first = [match["red_observation_id"]] if match.get("red_observation_id") else []
    ids = list(dict.fromkeys(first + sorted(seen, key=lambda o: int(o[1:])))) or [match["match_id"]]
    return report(c.state.mission_id or "", c.now, "picture", from_match(match, c.state.arena, [], c.margins), ids)


# ---- asking shared perception

def robot_with(fleet: Fleet, body: str) -> str | None:
    """The robot with this body, by the list package:body."""
    return next((r.robot_id for r in fleet.robots.values() if r.package and r.package["body"] == body), None)


def _outline(fleet: Fleet, robot_id: str | None) -> tuple[float, float] | None:
    """Width and length of a robot, from the footprint in its package."""
    robot = fleet.robots.get(robot_id or "")
    corners = next((f["value"] for f in ((robot and robot.package) or {}).get("facts", ())
                    if f["kind"] == "footprint" and isinstance(f.get("value"), list)), None)
    if not corners:
        return None
    sides = sorted(max(p[axis] for p in corners) - min(p[axis] for p in corners) for axis in (0, 1))
    return sides[0], sides[1]


def outline_gap(fleet: Fleet) -> float | None:
    """How far the outlines of rover and mule differ, in length or in width."""
    pair = [_outline(fleet, robot_with(fleet, body)) for body in ("wheeled_base_with_arm", "wheeled_base")]
    if pair[0] is None or pair[1] is None:
        return None
    return round(max(abs(a - b) for a, b in zip(*pair, strict=True)), 5)


def _square(box: dict) -> list[dict]:
    """The floor under a box, whatever way it is turned."""
    half = math.hypot(box["length_m"], box["width_m"]) / 2
    x, y = box["pose"]["x_m"], box["pose"]["y_m"]
    return [{"x": x + dx * half, "y": y + dy * half, "z": 0.0} for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]


async def _free_around(c: CheckCtx, box: dict, names: list[str]) -> float:
    corners = _square(box)
    if not all(math.isfinite(corner[axis]) for corner in corners for axis in "xy"):
        return math.nan  # a box without a measured size has no floor to ask about
    reply = await worldq.coverage(c.world, corners=corners, except_names=names)
    if reply["answer"]["code"] != "ok" or reply["nearest_m"] is None:
        return math.nan
    if reply["inside"]:
        return 0.0
    return reply["nearest_m"] if math.isfinite(reply["nearest_m"]) else math.nan  # endless is no measured distance


async def _area_wall(c: CheckCtx) -> float | None:
    reply = await worldq.coverage(c.world, zone=SEARCH_AREA)
    if reply["answer"]["code"] != "ok":
        return None
    if reply["nearest_m"] is None or math.isnan(reply["nearest_m"]):
        return math.inf if reply["seen_share"] >= c.margins.number("M-coverage") else None
    return reply["nearest_m"]


async def _one_view(c: CheckCtx, names: list[str], max_count: int) -> bool | None:
    drone, rover = robot_with(c.fleet, "multirotor"), robot_with(c.fleet, "wheeled_base_with_arm")
    if not names or not drone or not rover:
        return None
    least = int(c.margins.number("M-px-min"))
    reply = await worldq.propose(c.world, drone, "hover_view", [rover, *names], stream="color", min_expected=least, max_count=max_count)
    if reply["answer"]["code"] not in ("ok", "no_pose"):
        return None
    return any(len(place["expected"]) > len(names) and min(place["expected"]) >= least for place in reply["places"])


async def check_on_map(c: CheckCtx) -> dict:
    """Asks shared perception for the boxes, the walls and a hover place, and tests the seven rules."""
    _, boxes = await worldq.find_boxes(c.world, c.margins.number("M-age-box"))
    names = [box["name"] for box in boxes]
    rover = robot_with(c.fleet, "wheeled_base_with_arm")
    pose = (c.fleet.robots[rover].pose or await worldq.robot_pose(c.world, rover, c.margins.number("M-age-telemetry"))) if rover else None
    places = [(pose["pose"]["x_m"], pose["pose"]["y_m"])] if pose else []
    view = await _one_view(c, names, 1)
    walls_m = [await _free_around(c, box, names) for box in boxes]
    known = {"area_wall_m": await _area_wall(c), "outline_m": outline_gap(c.fleet)}
    found = on_map(boxes, walls_m, c.margins, view, places, **known)
    if view is False and {entry["rule"] for entry in found if entry["verdict"] != "proved"} == {"one_view"}:
        # The floor is fine, only the first hover place is not: the next places may be.
        found = on_map(boxes, walls_m, c.margins, await _one_view(c, names, 3), places, **known)
    seen = [max(ids, key=lambda o: int(o[1:])) for box in boxes if (ids := [o for b in box["beliefs"] for o in b["observation_ids"]])]
    if not seen:
        seen = sorted(c.mem.observations, key=lambda o: int(o[1:]))[-1:] or ([pose["observation_id"]] if pose and pose["observation_id"] else [])
    if not seen:
        raise WorldDown("Shared perception has seen nothing yet, so the floor cannot be checked.")
    return report(c.state.mission_id or "", c.now, "map", found, seen)
