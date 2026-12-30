"""The seven rules of the floor, each at its limit and just beside it, and the questions that `check_on_map` asks."""

import copy
import json
import math

import pytest
from hive_common import pages

from hive_exec import arena
from hive_exec.errors import WorldDown
from hive_exec.margins import Margins
from hive_exec.testing import build
from hive_exec.types import AttemptRec, MissionView, RobotNow

LINES = {line["n"]: line for line in map(json.loads, (pages.FOLDER / "mission" / "mission.jsonl").read_text("utf-8").splitlines())}
MARGINS = Margins(build.margins())  # M-box-gap 0.65, band 2, M-box-clear 0.5, M-walls 4, M-grid 0.1, M-grid-gap 0.1, M-outline 0.15
RULES = ["count", "spacing", "clearance", "walls", "no_grid", "one_view", "outlines_differ"]


def boxes():
    """The six boxes of the recorded mission."""
    return copy.deepcopy(LINES[66]["body"]["answer"]["objects"])


def box(name, x, y, sigma=0.02, points=50):
    made = boxes()[0]
    made["pose"] |= {"x_m": x, "y_m": y, "sigma_x_m": sigma, "sigma_y_m": sigma}
    return made | {"name": name, "lidar_points": points}


def on_map(objects=None, free=None, view=True, rover=((0.0, 0.0),), wall=2.4, outline=0.21):
    objects = boxes() if objects is None else objects
    found = arena.on_map(objects, [0.62] * len(objects) if free is None else free, MARGINS, view, list(rover), area_wall_m=wall, outline_m=outline)
    page = arena.report("m12", 1798114052.9, "map", found, ["o328"])
    pages.check(page, "hive.arena_report/v1")
    assert [entry["rule"] for entry in found] == RULES
    return {entry["rule"]: entry for entry in found} | {"verdict": page["verdict"]}


def test_the_floor_of_the_good_mission_fits():
    found = on_map()
    assert found["verdict"] == "proved"
    recorded = {entry["rule"]: entry for entry in LINES[68]["body"]["message"]["rules"]}
    for rule in RULES:
        assert found[rule]["verdict"] == "proved"
        assert ("value" in found[rule]) == ("value" in recorded[rule])
        assert found[rule].get("value", 0) == pytest.approx(recorded[rule].get("value", 0), abs=0.02)


# ---- count

@pytest.mark.parametrize(("number", "verdict"), [(5, "failed"), (6, "proved"), (7, "failed")])
def test_count(number, verdict):
    assert on_map([box(f"box_{i}", i * 1.3, (i * i) % 5) for i in range(number)])["count"]["verdict"] == verdict


@pytest.mark.parametrize(("points", "verdict"), [(29, "failed"), (30, "proved"), (31, "proved")])
def test_a_box_counts_from_thirty_points_on(points, verdict):
    seen = boxes()
    seen[2]["lidar_points"] = points
    count = on_map(seen)["count"]
    assert count["verdict"] == verdict
    if verdict == "failed":
        assert count["about"] == ["box_14"]
        assert "box_14" in count["words"]


def test_a_box_that_the_map_names_twice_is_not_counted_twice():
    seen = boxes()
    assert on_map([*seen[:5], seen[4]])["count"]["verdict"] == "unproven"  # five boxes in six records
    assert on_map([*seen, seen[5]])["count"]["verdict"] == "unproven"


# ---- spacing

@pytest.mark.parametrize(("gap", "sigma", "verdict"), [
    (0.66, 0.0, "proved"), (0.65, 0.0, "proved"), (0.649, 0.0, "failed"),  # an exact map has no unclear band
    (0.65, 0.02, "proved"), (0.649, 0.02, "unproven"), (0.594, 0.02, "unproven"), (0.593, 0.02, "failed"),  # 0.65 - 2 * 0.0283
])
def test_spacing(gap, sigma, verdict):
    found = on_map([box("box_14", 1.0, 1.0, sigma), box("box_17", 1.0 + gap, 1.0, sigma), box("box_12", 5, 5, sigma)])["spacing"]
    assert (found["verdict"], found["value"]) == (verdict, pytest.approx(gap))
    if verdict != "proved":
        assert found["about"] == ["box_14", "box_17"]


def test_a_gap_between_places_without_an_error_is_never_sure():
    pair = [box("box_14", 1.0, 1.0), box("box_17", 1.0, 1.2)]
    del pair[0]["pose"]["sigma_x_m"]  # the gap runs along y, so this one does not count
    assert on_map(pair)["spacing"]["verdict"] == "failed"
    del pair[0]["pose"]["sigma_y_m"]
    assert on_map(pair)["spacing"]["verdict"] == "unproven"


def test_two_boxes_at_one_spot_without_an_error_are_not_surely_too_close():
    pair = [box("box_14", 1.0, 1.0), box("box_17", 1.0, 1.0)]
    assert on_map(pair)["spacing"]["verdict"] == "failed"
    del pair[0]["pose"]["sigma_x_m"]  # no line runs between them, so every direction counts
    assert on_map(pair)["spacing"]["verdict"] == "unproven"


def test_the_words_of_the_spacing_tell_a_person_what_to_do():
    close = [box("box_14", 1, 1), box("box_17", 1.48, 1)]
    assert on_map(close)["spacing"]["words"] == "Move box_14 and box_17 apart: 0.65 m between their centers."
    unclear = [box("box_14", 1, 1), box("box_17", 1.62, 1)]
    assert on_map(unclear)["spacing"]["words"] == "Too close to be sure: move the two boxes apart."


def test_a_pair_that_is_surely_too_close_is_named_before_a_nearer_pair_that_is_unclear():
    vague, sure = 0.2, 0.001
    found = on_map([box("box_1", 0, 0, vague), box("box_2", 0.5, 0, vague), box("box_3", 5, 5, sure), box("box_4", 5.6, 5, sure)])["spacing"]
    assert (found["verdict"], found["about"]) == ("failed", ["box_3", "box_4"])


# ---- clearance and walls

@pytest.mark.parametrize(("free", "verdict"), [(0.51, "proved"), (0.5, "proved"), (0.499, "failed")])
def test_clearance(free, verdict):
    found = on_map(free=[2, 2, free, 2, 2, 2])["clearance"]
    assert (found["verdict"], found["value"]) == (verdict, free)
    if verdict == "failed":
        assert found["about"] == ["box_14"]


@pytest.mark.parametrize("free", [[], [2, 2, math.nan, 2, 2, 2]])
def test_clearance_without_data_is_unproven(free):
    assert on_map(free=free)["clearance"]["verdict"] == "unproven"


@pytest.mark.parametrize(("wall", "verdict"), [(3.99, "proved"), (4.0, "proved"), (4.01, "failed"), (math.inf, "failed"), (None, "unproven")])
def test_walls(wall, verdict):
    found = on_map(wall=wall)["walls"]
    assert found["verdict"] == verdict
    assert ("value" in found) == (wall is not None and math.isfinite(wall))


# ---- no grid

@pytest.mark.parametrize(("aside", "verdict"), [(0.09, "failed"), (0.1, "failed"), (0.11, "proved")])
def test_three_boxes_with_even_gaps_are_a_grid_when_the_middle_one_is_on_the_line(aside, verdict):
    row = [box("box_1", 1, 3), box("box_2", 2, 3 + aside), box("box_3", 3, 3)]
    assert on_map(row)["no_grid"]["verdict"] == verdict


@pytest.mark.parametrize(("shift", "verdict"), [(0.04, "failed"), (0.05, "failed"), (0.06, "proved")])
def test_gaps_count_as_even_up_to_the_margin(shift, verdict):
    row = [box("box_1", 1, 3), box("box_2", 2 + shift, 3), box("box_3", 3, 3)]  # the gaps differ by twice the shift
    found = on_map(row)["no_grid"]
    assert found["verdict"] == verdict
    if verdict == "failed":
        assert found["about"] == ["box_1", "box_2", "box_3"]


@pytest.mark.parametrize(("rover", "verdict"), [((0, 3), "failed"), ((0, 3.1), "failed"), ((0, 3.11), "proved"), ((0, 0), "proved")])
def test_an_uneven_row_that_points_at_the_rover_is_a_grid_too(rover, verdict):
    row = [box("box_1", 1, 3), box("box_2", 2.4, 3), box("box_3", 3.2, 3)]
    assert on_map(row, rover=[rover])["no_grid"]["verdict"] == verdict


# ---- view and outlines

@pytest.mark.parametrize(("view", "verdict"), [(True, "proved"), (False, "failed"), (None, "unproven")])
def test_one_view(view, verdict):
    assert on_map(view=view)["one_view"]["verdict"] == verdict


@pytest.mark.parametrize(("outline", "verdict"), [(0.16, "proved"), (0.15, "proved"), (0.149, "failed"), (None, "unproven")])
def test_outlines(outline, verdict):
    assert on_map(outline=outline)["outlines_differ"]["verdict"] == verdict


def test_a_map_without_boxes_proves_nothing():
    found = on_map([], view=None, wall=None, outline=None)
    assert {rule: found[rule]["verdict"] for rule in RULES} == dict.fromkeys(RULES, "unproven")
    assert found["verdict"] == "unproven"


def test_one_failed_rule_fails_the_floor_and_one_unproven_rule_leaves_it_open():
    assert on_map(view=False)["verdict"] == "failed"
    assert on_map(view=None)["verdict"] == "unproven"
    assert on_map(view=None, outline=0.1)["verdict"] == "failed"


# ---- in the picture

def match_(**over):
    return copy.deepcopy(LINES[131]["body"]["answer"]["match"]) | over


def in_picture(match, before=True):
    report = LINES[68]["body"]["message"] if before else None
    found = arena.from_match(match, report, [], MARGINS)
    pages.check(arena.report("m12", 1798114152.2, "picture", found, ["o508"]), "hive.arena_report/v1")
    assert [entry["rule"] for entry in found] == RULES
    return {entry["rule"]: entry["verdict"] for entry in found}


def test_the_picture_of_the_good_mission_fits():
    assert set(in_picture(match_()).values()) == {"proved"}


@pytest.mark.parametrize(("number", "count", "view"), [(5, "failed", "unproven"), (6, "proved", "proved"), (7, "failed", "proved")])
def test_the_picture_counts_its_own_boxes(number, count, view):
    found = in_picture(match_(boxes_in_picture=number))
    assert (found["count"], found["one_view"]) == (count, view)


@pytest.mark.parametrize(("gap", "verdict"), [(0.65, "proved"), (0.649, "unproven"), (0.61, "unproven"), (0.609, "failed")])
def test_the_picture_measures_its_own_spacing(gap, verdict):
    assert in_picture(match_(smallest_gap_m=gap, sigma_gap_m=0.02))["spacing"] == verdict


def test_without_a_report_before_the_picture_alone_does_not_prove_the_floor():
    found = in_picture(match_(), before=False)
    assert found["count"] == "proved"
    assert found["walls"] == found["clearance"] == found["outlines_differ"] == "unproven"


def picture_ctx(kind="observe", read_by="m12.r1.t4.a1"):
    ctx = build.make_ctx(MissionView(mission_id="m12", state="executing", arena=LINES[68]["body"]["message"]))
    ctx.state.attempts["m12.r1.t4.a1"] = AttemptRec("m12.r1.t4.a1", "t4", "drone-01", 1, kind, LINES[120]["body"], 0.0)
    ctx.mem.last_match = match_()
    ctx.mem.replies["match:o510"] = read_by
    for number, captured_at in ((508, 1798114150.1), (509, 1798114150.1), (507, 1798114149.0), (511, 1798114150.1)):
        ctx.mem.observations[f"o{number}"] = {"observation_id": f"o{number}", "observer": "drone-01", "captured_at": captured_at}
    return ctx


def test_the_report_of_the_picture_names_the_looks_of_that_picture():
    page = arena.in_picture(picture_ctx().check(), "m12.r1.t4.a1")
    pages.check(page, "hive.arena_report/v1")
    recorded = LINES[132]["body"]["message"]
    assert page["observation_ids"] == recorded["observation_ids"] == ["o508", "o509"]
    assert (page["tested_in"], page["verdict"]) == ("picture", "proved")


def test_a_match_that_another_attempt_read_tests_no_floor():
    assert arena.in_picture(picture_ctx(read_by="m12.r1.t3.a1").check(), "m12.r1.t4.a1") is None


def test_the_search_flight_tests_the_floor_only_for_a_match_that_is_bound():
    """A bound match gets its row `arena_checked` after the search too; one that is not bound only after a look."""
    ctx = picture_ctx(kind="task")
    page = arena.in_picture(ctx.check(), "m12.r1.t4.a1")
    pages.check(page, "hive.arena_report/v1")
    assert (page["tested_in"], page["verdict"]) == ("picture", "proved")
    ctx.mem.last_match = ctx.mem.last_match | {"result": "ambiguous"}
    assert arena.in_picture(ctx.check(), "m12.r1.t4.a1") is None
    ctx.state.attempts["m12.r1.t4.a1"].kind = "observe"
    assert arena.in_picture(ctx.check(), "m12.r1.t4.a1")["tested_in"] == "picture"


# ---- asking

def with_footprint(robot_id, length, width):
    package = build.package(robot_id)
    corners = [[x * length / 2, y * width / 2] for x, y in ((1, 1), (1, -1), (-1, -1), (-1, 1))]
    fact = next(f for f in build.package("drone-01")["facts"] if f["kind"] == "footprint") | {"value": corners}
    return package | {"facts": [*package["facts"], fact]}


def map_ctx(places, nearest=0.62, wall=2.4, seen_share=1.0, footprints=True):
    """The recorded floor. `places` is the answer to every propose_pose: a list for each call."""
    ctx = build.make_ctx(MissionView(mission_id="m12", state="executing"))
    for robot_id, size in (("rover-01", (0.67, 0.5)), ("mule-01", (0.46, 0.46)), ("drone-01", None)):
        package = with_footprint(robot_id, *size) if size and footprints else build.package(robot_id)
        pages.check(package, "hive.package/v1")
        ctx.fleet.robots[robot_id] = RobotNow(robot_id, package=package)
    ctx.fleet.robots["rover-01"].pose = {"pose": {"x_m": 1.5, "y_m": 0.0}, "observation_id": ""}
    ctx.world.answers = {
        "query": [{"objects": boxes(), "find_status": "found"}],
        "propose_pose": [{"answer": {"code": "ok" if found else "no_pose"}, "places": found} for found in places],
        "coverage": lambda request: {"nearest_m": wall if request["zone"] else nearest, "seen_share": seen_share},
    }
    return ctx


GOOD_PLACE = LINES[67]["body"]["answer"]["places"][0]


def asked(ctx, service):
    return [request for _, name, request in ctx.world.calls if name == service]


async def test_the_map_check_asks_what_the_script_asks():
    ctx = map_ctx([[GOOD_PLACE]])
    page = await arena.check_on_map(ctx.check())
    pages.check(page, "hive.arena_report/v1")
    assert page["verdict"] == "proved", page
    recorded = LINES[68]["body"]["message"]
    assert page["observation_ids"] == recorded["observation_ids"]
    assert [r.get("value") for r in page["rules"]] == pytest.approx([r.get("value") for r in recorded["rules"]], abs=0.02)
    assert asked(ctx, "query") == [LINES[66]["body"]["request"]]
    assert asked(ctx, "propose_pose") == [LINES[67]["body"]["request"]]


async def test_a_floor_that_only_lacks_the_view_asks_for_the_next_hover_places():
    ctx = map_ctx([[], [GOOD_PLACE]])
    page = await arena.check_on_map(ctx.check())
    assert page["verdict"] == "proved"
    assert [request["max_count"] for request in asked(ctx, "propose_pose")] == [1, 3]


async def test_a_hover_place_that_shows_one_box_too_small_is_no_view():
    small = GOOD_PLACE | {"expected": [35, 17, 22, 11, 24, 21, 14]}  # M-px-min is 12
    page = await arena.check_on_map(map_ctx([[small], [small]]).check())
    assert (page["verdict"], page["rules"][5]["verdict"]) == ("failed", "failed")


async def test_a_floor_with_another_fault_does_not_ask_again():
    ctx = map_ctx([[], [GOOD_PLACE]], nearest=0.3)
    page = await arena.check_on_map(ctx.check())
    assert page["verdict"] == "failed"
    assert len(asked(ctx, "propose_pose")) == 1


async def test_packages_without_an_outline_leave_the_rule_open():
    page = await arena.check_on_map(map_ctx([[GOOD_PLACE]], footprints=False).check())
    assert (page["verdict"], page["rules"][6]["verdict"]) == ("unproven", "unproven")


@pytest.mark.parametrize(("seen_share", "verdict"), [(0.95, "failed"), (0.94, "unproven")])
async def test_no_wall_is_a_fault_only_on_a_mapped_area(seen_share, verdict):
    page = await arena.check_on_map(map_ctx([[GOOD_PLACE]], wall=math.nan, seen_share=seen_share).check())
    assert page["rules"][3]["verdict"] == verdict


async def test_a_thing_beside_a_box_leaves_no_room():
    ctx = map_ctx([[GOOD_PLACE]])
    ctx.world.answers["coverage"] = lambda request: {"nearest_m": 2.4, "seen_share": 1.0, "inside": [] if request["zone"] else ["unknown_thing"]}
    assert (await arena.check_on_map(ctx.check()))["rules"][2]["verdict"] == "failed"


@pytest.mark.parametrize("spoil", [lambda seen, answer: seen[2].update(length_m=math.nan),
                                   lambda seen, answer: answer.update(nearest_m=math.inf)])
async def test_a_box_without_a_size_or_with_an_endless_free_room_leaves_the_clearance_open(spoil):
    ctx = map_ctx([[GOOD_PLACE]])
    seen, answer = boxes(), {"nearest_m": 2.4, "seen_share": 1.0}
    spoil(seen, answer)
    ctx.world.answers |= {"query": [{"objects": seen, "find_status": "found"}], "coverage": lambda request: dict(answer)}
    assert (await arena.check_on_map(ctx.check()))["rules"][2]["verdict"] == "unproven"
    assert all(math.isfinite(corner["x"]) for request in asked(ctx, "coverage") for corner in request["corners"])


async def test_a_world_that_has_seen_nothing_gives_no_report():
    ctx = build.make_ctx(MissionView(mission_id="m12", state="executing"))
    with pytest.raises(WorldDown):
        await arena.check_on_map(ctx.check())
