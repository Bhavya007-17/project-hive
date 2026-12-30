"""The rules of the floor, each at its limit and just beside it, and the questions that `check_on_map` asks."""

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
MARGINS = Margins(build.margins())  # M-box-gap 0.65, band 2, M-box-clear 0.5, M-walls 4, M-outline 0.15
RULES = ["count", "spacing", "clearance", "walls", "outlines_differ"]


def boxes():
    """The six boxes of the recorded mission."""
    return copy.deepcopy(LINES[66]["body"]["answer"]["objects"])


def box(name, x, y, sigma=0.02, points=50):
    made = boxes()[0]
    made["pose"] |= {"x_m": x, "y_m": y, "sigma_x_m": sigma, "sigma_y_m": sigma}
    return made | {"name": name, "lidar_points": points}


def on_map(objects=None, free=None, wall=2.4, outline=0.21):
    objects = boxes() if objects is None else objects
    found = arena.on_map(objects, [0.62] * len(objects) if free is None else free, MARGINS, area_wall_m=wall, outline_m=outline)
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

@pytest.mark.parametrize("number", [1, 2, 5, 6, 7, 20])
def test_any_number_of_boxes_fits(number):
    ring = [math.tau * i / number for i in range(number)]
    found = on_map([box(f"box_{i}", 10 + 5 * math.cos(turn), 5 * math.sin(turn)) for i, turn in enumerate(ring)])
    assert (found["count"]["verdict"], found["spacing"]["verdict"], found["verdict"]) == ("proved", "proved", "proved")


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


# ---- rows

@pytest.mark.parametrize("middle", [(2, 3), (2.1, 3), (2, 3.1)])
def test_three_boxes_in_a_row_may_stand_there_when_they_are_far_enough_apart(middle):
    """Boxes stand anywhere. Only the distances count."""
    found = on_map([box("box_1", 1, 3), box("box_2", *middle), box("box_3", 3, 3)])
    assert (found["verdict"], found["spacing"]["value"]) == ("proved", pytest.approx(0.9 if middle == (2.1, 3) else 1.0, abs=0.01))


def test_a_row_of_boxes_that_stand_too_close_still_fails():
    found = on_map([box(f"box_{i}", 1 + 0.5 * i, 3) for i in range(3)])
    assert (found["verdict"], found["spacing"]["verdict"]) == ("failed", "failed")


# ---- outlines

@pytest.mark.parametrize(("outline", "verdict"), [(0.16, "proved"), (0.15, "proved"), (0.149, "failed"), (None, "unproven")])
def test_outlines(outline, verdict):
    assert on_map(outline=outline)["outlines_differ"]["verdict"] == verdict


def test_a_map_without_boxes_proves_nothing():
    found = on_map([], wall=None, outline=None)
    assert {rule: found[rule]["verdict"] for rule in RULES} == dict.fromkeys(RULES, "unproven")
    assert found["verdict"] == "unproven"


def test_one_failed_rule_fails_the_floor_and_one_unproven_rule_leaves_it_open():
    assert on_map(outline=0.1)["verdict"] == "failed"
    assert on_map(outline=None)["verdict"] == "unproven"
    assert on_map(outline=None, wall=5)["verdict"] == "failed"


# ---- in the picture

def match_(**over):
    return copy.deepcopy(LINES[131]["body"]["answer"]["match"]) | over


def in_picture(match, before=True):
    report = LINES[68]["body"]["message"] if before else None
    found = arena.from_match(match, report, MARGINS)
    pages.check(arena.report("m12", 1798114152.2, "picture", found, ["o508"]), "hive.arena_report/v1")
    assert [entry["rule"] for entry in found] == RULES
    return {entry["rule"]: entry["verdict"] for entry in found}


def test_the_picture_of_the_good_mission_fits():
    assert set(in_picture(match_()).values()) == {"proved"}


@pytest.mark.parametrize("number", [2, 3, 7])
def test_the_picture_need_not_show_every_box(number):
    assert set(in_picture(match_(boxes_in_picture=number)).values()) == {"proved"}


def without_gap(**over):
    return {key: value for key, value in match_(**over).items() if key not in ("smallest_gap_m", "sigma_gap_m", "pattern")}


@pytest.mark.parametrize("number", [1, 2])
@pytest.mark.parametrize("verdict", ["proved", "unproven", "failed"])
def test_a_picture_that_measures_no_gap_leaves_the_spacing_of_the_map(verdict, number):
    before = copy.deepcopy(LINES[68]["body"]["message"])
    before["rules"][1] = {"rule": "spacing", "verdict": verdict, "value": 0.71} | ({} if verdict == "proved" else {"words": "Too close."})
    found = {entry["rule"]: entry for entry in arena.from_match(without_gap(boxes_in_picture=number), before, MARGINS)}
    assert found["spacing"] == before["rules"][1]


def test_a_gap_that_neither_the_map_nor_the_picture_measured_stays_open():
    found = {entry["rule"]: entry for entry in arena.from_match(without_gap(), None, MARGINS)}
    assert (found["spacing"]["verdict"], found["spacing"]["words"]) == ("unproven", "Nobody knows yet how far the boxes are apart.")


def test_a_small_gap_in_the_picture_counts_although_nobody_knows_its_error():
    alone = {key: value for key, value in match_(smallest_gap_m=0.4).items() if key != "sigma_gap_m"}
    assert in_picture(alone)["spacing"] == "unproven"


@pytest.mark.parametrize(("gap", "verdict"), [(0.65, "proved"), (0.649, "unproven"), (0.61, "unproven"), (0.609, "failed")])
def test_the_picture_measures_its_own_spacing(gap, verdict):
    assert in_picture(match_(smallest_gap_m=gap, sigma_gap_m=0.02))["spacing"] == verdict


def test_without_a_report_before_the_picture_alone_does_not_prove_the_floor():
    found = in_picture(match_(), before=False)
    assert found["spacing"] == "proved"
    assert found["count"] == found["walls"] == found["clearance"] == found["outlines_differ"] == "unproven"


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


def map_ctx(nearest=0.62, wall=2.4, seen_share=1.0, footprints=True):
    """The recorded floor."""
    ctx = build.make_ctx(MissionView(mission_id="m12", state="executing"))
    for robot_id, size in (("rover-01", (0.67, 0.5)), ("mule-01", (0.46, 0.46)), ("drone-01", None)):
        package = with_footprint(robot_id, *size) if size and footprints else build.package(robot_id)
        pages.check(package, "hive.package/v1")
        ctx.fleet.robots[robot_id] = RobotNow(robot_id, package=package)
    ctx.fleet.robots["rover-01"].pose = {"pose": {"x_m": 1.5, "y_m": 0.0}, "observation_id": ""}
    ctx.world.answers = {
        "query": [{"objects": boxes(), "find_status": "found"}],
        "coverage": lambda request: {"nearest_m": wall if request["zone"] else nearest, "seen_share": seen_share},
    }
    return ctx


def asked(ctx, service):
    return [request for _, name, request in ctx.world.calls if name == service]


async def test_the_map_check_asks_what_the_script_asks():
    ctx = map_ctx()
    page = await arena.check_on_map(ctx.check())
    pages.check(page, "hive.arena_report/v1")
    assert page["verdict"] == "proved", page
    recorded = LINES[68]["body"]["message"]
    assert page["observation_ids"] == recorded["observation_ids"]
    assert [r.get("value") for r in page["rules"]] == pytest.approx([r.get("value") for r in recorded["rules"]], abs=0.02)
    assert asked(ctx, "query") == [LINES[66]["body"]["request"]]
    assert [request for request in asked(ctx, "coverage") if request["zone"]] == [LINES[67]["body"]["request"]]


async def test_what_only_the_drone_has_seen_is_no_second_box_on_the_map():
    """After the search the world holds the red thing under a name of its own until the match says which box it is."""
    ctx = map_ctx()
    red = box("box_18", 2.4, -0.62, points=0)
    ctx.world.answers["query"] = [{"objects": [*boxes(), red], "find_status": "found"}]
    page = await arena.check_on_map(ctx.check())
    assert page["verdict"] == "proved", page


async def test_packages_without_an_outline_leave_the_rule_open():
    page = await arena.check_on_map(map_ctx(footprints=False).check())
    assert (page["verdict"], page["rules"][4]["verdict"]) == ("unproven", "unproven")


@pytest.mark.parametrize(("seen_share", "verdict"), [(0.95, "failed"), (0.94, "unproven")])
async def test_no_wall_is_a_fault_only_on_a_mapped_area(seen_share, verdict):
    page = await arena.check_on_map(map_ctx(wall=math.nan, seen_share=seen_share).check())
    assert page["rules"][3]["verdict"] == verdict


async def test_a_thing_beside_a_box_leaves_no_room():
    ctx = map_ctx()
    ctx.world.answers["coverage"] = lambda request: {"nearest_m": 2.4, "seen_share": 1.0, "inside": [] if request["zone"] else ["unknown_thing"]}
    assert (await arena.check_on_map(ctx.check()))["rules"][2]["verdict"] == "failed"


@pytest.mark.parametrize("spoil", [lambda seen, answer: seen[2].update(length_m=math.nan),
                                   lambda seen, answer: answer.update(nearest_m=math.inf)])
async def test_a_box_without_a_size_or_with_an_endless_free_room_leaves_the_clearance_open(spoil):
    ctx = map_ctx()
    seen, answer = boxes(), {"nearest_m": 2.4, "seen_share": 1.0}
    spoil(seen, answer)
    ctx.world.answers |= {"query": [{"objects": seen, "find_status": "found"}], "coverage": lambda request: dict(answer)}
    assert (await arena.check_on_map(ctx.check()))["rules"][2]["verdict"] == "unproven"
    assert all(math.isfinite(corner["x"]) for request in asked(ctx, "coverage") for corner in request["corners"])


async def test_a_world_that_has_seen_nothing_gives_no_report():
    ctx = build.make_ctx(MissionView(mission_id="m12", state="executing"))
    with pytest.raises(WorldDown):
        await arena.check_on_map(ctx.check())
