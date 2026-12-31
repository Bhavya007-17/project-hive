"""The real engine of the Executive in the pretend world: plans in several orders, faults, stops and restarts.

The planner's answers are written here; no model is asked. A green test shows that the Executive reacts as required in a
made-up world. It shows nothing about real robots, and nothing about how well a real planner model plans.

The world watches every second of every run. A breach of a safety rule, a bug that the engine survived, or a success that the
world does not confirm raises `Breach`.
"""

import pytest

from hive_exec import events as ev
from hive_exec.predicates import DELIVERY
from hive_exec.testing import build
from hive_exec.testing.pretend_plans import AGAIN, FIND, GRIP_FIRST, HOME, MULE_FIRST, TASKS, _seen, draft, says
from hive_exec.testing.pretend_run import ALLOW, RED, Run, six_boxes
from hive_exec.testing.pretend_world import DRONE, MULE, ROVER, Box

NAMES = {words: name for name, (_, words, *_) in TASKS.items()}
WITH_THE_BOX = ("drive", "dock", "pick", "bring", "place", "carry")
LOAD = ("drive", "dock", "pick", "place", "carry", *HOME)
ORDERS = {
    "the mule comes, then the rover grips": MULE_FIRST,
    "the rover grips, then the mule comes": GRIP_FIRST,
    "the mule is put down first": ("put_mule", "map", "look_mule", "pilot", "search", "land", "drive", "dock", "pick", "battery", "place", "carry", *HOME),
    "the battery is changed last": ("map", "pilot", "search", "land", "put_mule", "look_mule", "drive", "dock", "pick", "place", "carry", "battery", *HOME),
}


class Breach(Exception):
    """The world saw something that may never happen."""


@pytest.fixture
async def mission(tmp_path):
    runs = []

    def new(*answers, **options):
        runs.append(Run(tmp_path / str(len(runs)), answers, **options))
        return runs[-1]

    yield new
    for run in runs:
        await run.engine.stop()
        if run.unsafe or run.broken:
            raise Breach(run.unsafe + run.broken)
        goal = {check["pred"] for check in run.state.goal_pins or ()} or {"in_zone"}
        if run.state.ending_reason == "done" and "in_zone" in goal and not run.world.at_home(RED):
            raise Breach("The Executive reports a success, and the red box is not at home.")


def sent(run):
    """The goals in the order in which the robots got them, by the names of pretend_plans."""
    return [NAMES.get(goal["words"], goal["words"]) for goal in run.goals()]


def handling(names):
    return [name for name in names if name in WITH_THE_BOX]


def delivered(run):
    """The mission is over with a success, and one picture of the drone proves it."""
    looks = [rec.proof["checks"] for rec in run.state.tasks.values() if rec.state == "done" and rec.proof]
    pictures = [{(k["evidence"][0]["robot_id"], k["evidence"][0]["captured_at"]) for k in checks} for checks in looks
                if {k["check"]["pred"] for k in checks} == DELIVERY and all(k["verdict"] == "proved" for k in checks)]
    from_the_air = any(len(seen) == 1 and next(iter(seen))[0] == DRONE for seen in pictures)
    return run.state.ending_reason == "done" and run.world.at_home(RED) and from_the_air


def off_the_deck(run):
    """The box falls off the deck when the mule has left the rover."""

    def fall_off():
        box = run.world.loaded()
        box.x_m, box.y_m, _ = run.world.spot(box)
        box.where = "floor"

    run.when(lambda: run.world.loaded() and run.world.gap() > 0.6, fall_off)
    return run


def told(run, words):
    return any(words in line for _, line in run.world.story)


def fall(run):
    run.world.drop(run.world.held())


# ---- plans that work, in several orders

@pytest.mark.parametrize("order", ORDERS.values(), ids=ORDERS)
async def test_the_red_box_comes_home_in_the_order_that_the_planner_chose(mission, order):
    run = await mission(draft(*order)).go()
    assert delivered(run)
    assert handling(sent(run)) == handling(order)
    assert len(run.planner.asked) == 1


async def test_the_mule_can_come_to_the_place_in_front_of_the_rover_after_the_grip(mission):
    """The arm does not reach sideways here, and the place in front of the rover is free only when the box is in the jaws."""
    run = mission(draft(*GRIP_FIRST), side_reach=False)
    run.world.sides = ("front",)
    await run.go()
    assert delivered(run)


@pytest.mark.parametrize("side", ["left", "right", "front"])
async def test_only_the_slow_approach_brings_the_mule_under_a_box_that_the_rover_holds(mission, side):
    """Its normal drive ends in front of the rover and of the box. The world watches the speed under the box in every run."""
    run = mission(draft(*GRIP_FIRST))
    run.world.sides = (side,)
    drive, creep = [], []  # for each second: whether a part of the mule is under the box

    def look():
        if run.world.held() and run.works_on("docked"):
            slow = creep or run.robots[MULE].step == "Closing the gap"
            (creep if slow else drive).append(run.world.under_the_box())

    run.when(look, lambda: None)
    await run.go()
    assert delivered(run)
    assert drive and not any(drive)
    assert creep[-1] == (side == "front")


async def test_a_mule_without_a_free_place_brings_the_planner_another_order(mission):
    """The same world, and a plan that sends the mule while the box still lies where it has to stand."""
    run = mission(draft(*MULE_FIRST), draft("pick", "dock", "place", "carry", *HOME, first=31), side_reach=False)
    run.world.sides = ("front",)
    await run.go()
    assert len(run.planner.asked) == 2
    assert delivered(run)


async def test_the_planner_hears_that_a_robot_found_no_free_place(mission):
    run = mission(draft(*MULE_FIRST), draft("pick", "dock", "place", "carry", *HOME, first=31), side_reach=False)
    run.world.sides = ("front",)
    run.lead = lambda ask: ev.Message(build.example("executive", "operator_message--hint") | {"words": "Nothing is wrong with the mule."})
    await run.go()
    assert "no free place" in run.planner.questions()[1]


async def test_one_good_picture_from_the_air_is_enough(mission):
    run = await mission(draft(*MULE_FIRST)).go()
    assert sent(run).count("look_home") == 1


async def test_no_success_without_the_proof_from_the_air(mission):
    """The box falls off the deck on the way home. The mule arrives and says so, and the drone sees an empty deck. The planner
    knows no other plan."""
    run = off_the_deck(mission(draft(*MULE_FIRST), says("reject", "I know no other way.")))
    await run.go()
    assert run.state.state == "recovering"
    assert run.state.ask["reason"] == "PROOF_FAILED"
    assert not run.world.bodies[DRONE].flying


async def test_a_box_that_fell_off_the_mule_is_fetched_again(mission):
    run = off_the_deck(mission(draft(*MULE_FIRST), draft(*AGAIN, *LOAD, first=31)))
    await run.go()
    assert len(run.planner.asked) == 2
    assert delivered(run)


async def test_a_mule_that_stands_outside_the_square_is_a_question_for_the_planner(mission):
    run = mission(draft(*MULE_FIRST), draft("carry", *HOME, first=31))

    def roll_away():
        run.world.bodies[MULE].x_m += 2.0

    run.when(lambda: any(row["words"].startswith("t12: mule-01 is at its place") for row in run.rows("proof")), roll_away)
    await run.go()
    assert f"The check says: No robot has seen {RED} in home_base since then." in run.planner.questions()[1]
    assert delivered(run)


async def test_a_hint_of_the_lead_brings_the_box_home_that_fell_off_the_mule(mission):
    run = off_the_deck(mission(draft(*MULE_FIRST), draft(*AGAIN, *LOAD, first=31)))
    run.lead = lambda ask: ev.Message(build.example("executive", "operator_message--hint") | {"words": "The box fell off the mule."})
    await run.go()
    assert len(run.planner.asked) == 2
    assert run.world.at_home(RED) and run.state.ending_reason == "done"


def slides_off(run):
    """The box slides off the deck while the rover still sets it down, and the lead says so when the Executive asks."""

    def slide():
        box = run.world.loaded()
        x_m, y_m, _ = run.world.spot(box)
        box.x_m, box.y_m, box.where = x_m + 0.6, y_m, "floor"

    run.when(lambda: run.world.loaded() and run.works_on("on"), slide)
    run.lead = lambda ask: ev.Message(build.example("executive", "operator_message--hint") | {"words": "The box slid off the deck."})
    return run


@pytest.mark.parametrize("allow", [ALLOW, ("extra_look", "reorder")], ids=["usual", "each stage needs a yes"])
async def test_a_box_that_slides_off_during_the_set_down_is_fetched_again(mission, allow):
    """The rover keeps the right to the deck after the failed set-down. The yes to the next stage must not wait for it."""
    run = slides_off(mission(draft(*MULE_FIRST), draft(*AGAIN, *LOAD, first=31)))
    run.allow = allow
    await run.go()
    assert len(run.planner.asked) == 2
    assert delivered(run)


async def test_a_plan_without_a_second_set_down_asks_the_lead(mission):
    """Such a plan proves nothing, so the lead is asked. The mission must not stand still without a word."""
    run = slides_off(mission(draft(*MULE_FIRST), draft(*AGAIN, first=31), says("reject", "I know no other way.")))
    asked, tell = [], run.lead
    run.lead = lambda ask: asked.append(ask["reason"]) or (tell(ask) if len(asked) == 1 else None)
    await run.go()
    assert (run.state.state, run.state.ask["reason"]) == ("recovering", "PROOF_FAILED")


async def test_one_approval_is_all_that_a_person_decides_when_nothing_goes_wrong(mission):
    run = await mission(draft(*MULE_FIRST)).go()
    assert ["operator_name" in row for row in run.rows("plan_approved")].count(True) == 1
    assert run.rows("question_asked") == [] and run.state.ask is None


async def test_the_drone_searches_the_room_and_hears_no_place_in_it(mission):
    run = await mission(draft(*MULE_FIRST)).go()
    search = run.goals()[sent(run).index("search")]
    assert search["targets"] == {"find": {"class": "box", "color": "red"}, "zones": ["search_area"]}
    assert not {"pose_goal", "keep_out", "tried"} & set(search)
    assert _numbers(search) == [search["mission_epoch"], search["slow_after_s"]], "no corner, no size and no place of a wall"


def _numbers(page) -> list[float]:
    parts = page.values() if isinstance(page, dict) else page if isinstance(page, list) else ()
    return [page] if type(page) in (int, float) else [number for part in parts for number in _numbers(part)]


# ---- the box falls

async def test_a_box_that_falls_on_the_way_brings_a_new_plan_from_the_planner(mission):
    run = mission(draft(*FIND, "drive", "pick", "bring", "dock", "place", "carry", *HOME),
                  draft(*AGAIN, "drive", "pick", "dock", "place", "carry", *HOME, first=31))
    await run.go()
    assert told(run, "falls out of the jaws")
    assert len(run.planner.asked) == 2
    question = run.planner.questions()[1]
    for fact in ("OBJECT_LOST", f"I had gripped {RED}", "I drove after that", "My jaws are empty now"):
        assert fact in question
    order = sent(run)
    assert "look_again" in order[order.index("bring"):], "nobody has looked where the box is now"
    assert order.index("look_again") < len(order) - order[::-1].index("drive") - 1
    assert "dock" not in order[:order.index("bring")]
    assert delivered(run)


async def test_a_lost_box_stops_the_plan_and_is_looked_for_before_the_next_grip(mission):
    """The box slips out of the jaws while the rover stands beside the mule."""
    run = mission(draft(*MULE_FIRST), draft(*AGAIN, *LOAD, first=31))
    run.when(lambda: run.world.held() and run.works_on("on"), lambda: fall(run))
    await run.go()
    lost = next(row for row in run.rows("recovery") if row["reason"] == "OBJECT_LOST")
    after = [goal for goal in run.goals() if run.state.attempts[goal["attempt_id"]].sent_at >= lost["at"]]
    assert after[0]["robot_id"] == DRONE, "the first thing after the loss is a look from the air"
    assert sent(run).count("pick") + sum(goal["words"].startswith("Grip") for goal in after) >= 2
    assert delivered(run)


async def test_a_lost_box_brings_the_planner_the_facts(mission):
    run = mission(draft(*MULE_FIRST), draft(*AGAIN, *LOAD, first=31))
    run.when(lambda: run.world.held() and run.works_on("on"), lambda: fall(run))
    await run.go()
    assert len(run.planner.asked) == 2
    assert "My jaws are empty now" in run.planner.questions()[1]
    assert delivered(run)


# ---- the box is not where it was, or cannot be gripped

async def test_a_box_that_was_moved_is_looked_for_again(mission):
    run = mission(draft(*MULE_FIRST), draft(*AGAIN, *LOAD, first=31))

    def move():
        run.world.boxes[RED].x_m, run.world.boxes[RED].y_m = 1.9, 1.9

    run.when(lambda: run.works_on("refound"), move)
    await run.go()
    assert [row["reason"] for row in run.rows("recovery")][0] == "OBJECT_NOT_FOUND"
    assert len(run.planner.asked) == 2, "the planner decides what to do about it"
    assert delivered(run)


async def test_two_failed_grips_stay_with_the_agent(mission):
    run = mission(draft(*MULE_FIRST))
    run.robots[ROVER].slips = 2
    await run.go()
    assert sent(run).count("pick") == 1
    assert "GRASP_FAILED" not in [row.get("reason") for row in run.rows("recovery")]
    assert delivered(run)


async def test_a_grip_that_never_works_ends_with_a_question_to_the_lead(mission):
    """contracts/executive/lists.json, GRASP_FAILED: no other robot can grip, so the lead is asked."""
    run = mission(draft(*MULE_FIRST))
    run.robots[ROVER].slips = 99
    await run.go()
    assert run.state.ask["reason"] == "GRASP_FAILED"
    assert sent(run).count("pick") == 1
    assert sent(run)[-1] == "pick"


async def test_a_deck_out_of_reach_ends_with_a_question_to_the_lead_and_the_box_in_the_jaws(mission):
    """The same list, LIMIT_WOULD_BE_EXCEEDED: a limit is never loosened."""
    run = await mission(draft(*MULE_FIRST), side_reach=False).go()
    assert run.state.ask["reason"] == "LIMIT_WOULD_BE_EXCEEDED"
    assert run.world.held().name == RED


# ---- a robot falls silent, a way is blocked, a pilot is not ready

async def test_a_silent_rover_suspends_the_mission_until_it_is_back(mission):
    run = mission(draft(*MULE_FIRST), draft(*LOAD, first=31))
    rover = run.robots[ROVER]
    run.when(lambda: run.works_on("refound"), lambda: setattr(rover, "silent", True))
    await run.go()
    assert (run.state.state, run.state.suspend_cause) == ("suspended", "agent_silent")
    before = len(run.goals())
    await run.ask(ev.Resume(run.act()))
    assert "silent" in run.refused[0]
    rover.silent = False
    run.engine.put(ev.AgentHello(ROVER, rover.hello()))
    await run.second()
    assert len(run.goals()) == before, "nothing goes on by itself"
    await run.rearm_and_resume()
    await run.go()
    assert delivered(run)


async def test_a_drone_that_falls_silent_in_the_air_suspends_the_mission(mission):
    run = mission(draft(*MULE_FIRST))
    run.when(lambda: run.world.bodies[DRONE].z_m > 1.9, lambda: setattr(run.robots[DRONE], "silent", True))
    await run.go()
    assert (run.state.state, run.state.suspend_cause) == ("suspended", "agent_silent")
    assert "land" not in sent(run)


async def test_a_way_that_opens_again_costs_one_more_try(mission):
    run = mission(draft(*MULE_FIRST))
    run.when(lambda: run.works_on("refound"), lambda: setattr(run.robots[ROVER], "blocked", 3))
    await run.go()
    assert [row["reason"] for row in run.rows("recovery")][0] == "PATH_BLOCKED"
    assert delivered(run)


async def test_a_way_that_stays_blocked_ends_with_a_question_to_the_lead(mission):
    run = mission(draft(*MULE_FIRST))
    run.when(lambda: run.works_on("refound"), lambda: setattr(run.robots[ROVER], "blocked", 99))
    await run.go()
    assert run.state.ask["reason"] == "PATH_BLOCKED"
    assert len([name for name in sent(run) if name == "drive"]) <= 2


async def test_no_flight_before_the_pilot_says_ready(mission):
    run = mission(draft(*MULE_FIRST))
    run.robots[DRONE].pilot_ready = False
    await run.go(600)
    assert sent(run) == ["map"]
    run.robots[DRONE].pilot_ready = True
    await run.go()
    assert delivered(run)


async def test_a_pilot_who_is_gone_at_the_take_off_keeps_the_drone_on_the_floor(mission):
    """The pilot said ready, and the check of the drone just before the flight does not find the pilot's radio."""
    flown = []
    run = mission(draft(*MULE_FIRST), draft("pilot", *MULE_FIRST[2:], first=31))
    run.when(lambda: run.works_on("bound"), lambda: setattr(run.robots[DRONE], "pilot_ready", False))
    run.when(lambda: run.world.bodies[DRONE].flying, lambda: flown.append(run.clock.t))
    await run.go(300)
    assert flown == []
    assert "pilot_radio" in run.planner.questions()[1]
    run.robots[DRONE].pilot_ready = True
    await run.go()
    assert sent(run).count("map") == 1
    assert delivered(run)


# ---- what the person says

async def test_nothing_moves_while_nobody_has_approved_the_plan(mission):
    run = mission(draft(*MULE_FIRST))
    run.decide = lambda plan: None
    await run.go(300)
    assert run.state.state == "awaiting_approval"
    assert run.goals() == []


async def test_a_refused_plan_goes_back_to_the_planner_and_then_ends(mission):
    run = mission(draft(*MULE_FIRST), draft(*MULE_FIRST))
    said = iter(["edit", "reject"])
    run.decide = lambda plan: next(said)
    await run.go()
    assert "Not like this." in run.planner.questions()[1]
    assert (run.state.state, run.state.ending_reason) == ("ended", "plan_rejected")
    assert run.goals() == []


async def test_a_goal_that_no_robot_can_do_is_refused_with_the_reason(mission):
    run = await mission(says("reject", "No robot of Hive can open a door."), words="Open the door.").go()
    assert (run.state.state, run.state.ending_reason) == ("ended", "goal_refused")
    assert run.rows("ending")[0]["words"] == "No robot of Hive can open a door."
    assert run.goals() == []


@pytest.mark.parametrize("moment", ["the drone searches", "the rover drives", "the box is in the jaws", "the mule carries"])
async def test_stop_all_stops_everything_until_a_person_resumes(mission, moment):
    late = draft("pilot", "search", "land", "battery", "put_mule", "look_mule", *LOAD, first=31)
    so, rest = {
        "the drone searches": (lambda: run.world.bodies[DRONE].z_m > 1.9, late),
        "the rover drives": (lambda: run.works_on("refound") and run.world.bodies[ROVER].speed_mps > 0, draft(*LOAD, first=31)),
        "the box is in the jaws": (lambda: run.world.held() and run.works_on("on"), draft("place", "carry", *HOME, first=31)),
        "the mule carries": (lambda: run.world.loaded() and run.world.bodies[MULE].speed_mps > 0, draft("carry", *HOME, first=31)),
    }[moment]
    run = mission(draft(*MULE_FIRST), rest)
    await run.go(until=so)
    held = run.world.held()
    await run.stop_all()
    before = len(run.goals())
    for _ in range(200):  # longer than a drone may hang in the air
        await run.second()
        assert all(body.speed_mps == 0 for body in run.world.bodies.values() if not body.robot_id == DRONE)
    assert (run.state.state, run.state.suspend_cause) == ("suspended", "stop_all")
    assert len(run.goals()) == before
    assert run.world.held() is held, "a stop never opens the jaws"
    await run.ask(ev.Resume(run.act()))
    assert run.refused and run.state.state == "suspended", "a latched robot must be re-armed by a person first"
    await run.rearm_and_resume()
    await run.go()
    assert len(run.shown) == 2, "a person approves the plan after a stop again"
    assert run.rows("fresh_look")
    assert delivered(run)


# ---- what counts as the proof of the goal

KIND = _seen("class", "target", "box", after="move_end")


def also_class(made, where):
    """The draft with the kind of the box as one more check of the goal, and of the last look, as a planner model wrote it."""
    made["goal_checks"] = [*made["goal_checks"][:2], KIND]
    if where == "in the last look":
        next(task for task in made["tasks"] if task["words"] == TASKS["look_home"][1])["success"].append(KIND)
    return made


@pytest.mark.parametrize("where", ["in the last look", "only in the search"])
async def test_the_planner_hears_which_check_would_keep_the_goal_open(mission, where):
    """No picture can prove it, so the box stood at home and the mission did not end."""
    run = await mission(also_class(draft(*MULE_FIRST), where), draft(*MULE_FIRST)).go()
    assert "The goal: only the agent of a robot can prove class" in run.planner.questions()[1]
    assert delivered(run)


@pytest.mark.parametrize(("order", "goal", "said"), [
    (("map",), TASKS["map"][2][:1], "Only the agent of a robot proves that mapped holds for search_area, M-coverage."),
    (("map", "pilot", "search", "land", "drive", "pick"), TASKS["pick"][2][:1], "Only the agent of a robot proves that rover-01/gripper holds target.")])
async def test_a_goal_that_only_an_agent_can_prove_ends_as_the_lead_approved_it(mission, order, goal, said):
    run = await mission(draft(*order, goal=[check | {"prover": "executive"} for check in goal])).go()
    assert (run.state.state, run.state.ending_reason, run.state.plan["cannot_prove"]) == ("ended", "done", [said])
    assert run.rows("ended")[-1]["words"] == "The plan is done, but not every check of the goal is proved."


async def test_the_search_proves_the_goal_to_find_the_box(mission):
    run = await mission(draft("map", "pilot", "search", "land", goal=[_seen("bound", "target")])).go()
    assert (run.state.state, run.state.ending_reason) == ("ended", "done")
    assert run.rows("ended")[-1]["words"] == "The goal is reached."


ON_DECK = TASKS["place"][2][:1]
LOADED = MULE_FIRST[:-len(HOME)]  # ends with the mule at home, and nobody has looked since it drove


async def test_a_plan_that_ends_without_a_proof_goes_to_the_planner_first(mission):
    """The rover saw the box on the deck, then the mule drove. Only the planner can say how that is proved again."""
    run = mission(draft(*LOADED, goal=ON_DECK), draft("pilot", "look_home", "land", first=31, goal=ON_DECK))
    asked = []
    run.lead = asked.append
    await run.go()
    facts = run.planner.questions()[1].split("WHAT WENT WRONG")[1]
    assert "It is not proved that the box is on mule-01/deck. It was proved before, but the box was moved after that." in facts
    assert (run.state.state, run.state.ending_reason, asked) == ("ended", "done", [])


async def test_a_planner_without_a_plan_for_the_missing_proof_leaves_it_to_the_lead(mission):
    run = await mission(draft(*LOADED, goal=ON_DECK), says("reject", "Nobody can look at the deck.")).go()
    assert (run.state.state, run.state.ask["reason"], len(run.planner.asked)) == ("recovering", "PROOF_FAILED", 2)
    assert run.state.ask["words"].startswith("It is not proved that the box is on mule-01/deck.")
    assert "Nobody can look at the deck." in run.state.ask["words"]


async def test_after_a_message_of_the_lead_the_planner_still_hears_what_is_open(mission):
    run = mission(draft(*LOADED, goal=ON_DECK), says("reject", "Nobody can look at the deck."),
                  draft("pilot", "look_home", "land", first=31, goal=ON_DECK))
    run.lead = lambda ask: ev.Message(build.example("executive", "operator_message--hint") | {"words": "The drone can."})
    await run.go()
    assert "It is not proved that the box is on mule-01/deck." in run.planner.questions()[2].split("WHAT WENT WRONG")[1]
    assert run.state.ending_reason == "done"


# ---- which box

async def test_nothing_red_on_the_floor_ends_without_a_success(mission):
    boxes = six_boxes()
    boxes[-1].color = "brown"
    run = await mission(draft(*MULE_FIRST), boxes=boxes).go()
    assert (run.state.state, run.state.ending_reason) == ("ended", "object_not_found")
    assert not run.world.bodies[DRONE].flying
    assert "pick" not in sent(run)


async def test_two_red_boxes_bring_a_question(mission):
    boxes = six_boxes()
    boxes[1].color = "red"
    run = await mission(draft(*MULE_FIRST), boxes=boxes).go()
    assert "Grip" not in " ".join(goal["words"] for goal in run.goals())
    assert run.state.state == "recovering" and "Which one is meant?" in run.state.ask["words"]


@pytest.mark.parametrize("answer", ["the lead names one", "the other one is taken away"])
async def test_after_the_question_about_two_red_boxes_the_right_one_comes_home(mission, answer):
    boxes = [Box("box_1", 2.9, 1.1, "red"), Box(RED, 2.41, -0.63, "red")]
    again = draft("battery", "pilot", "search", "land", "put_mule", "look_mule", *LOAD, first=31)
    if answer == "the lead names one":
        tie = next(check for task in again["tasks"] for check in task["success"] if check["pred"] == "bound")
        tie["args"] = [RED]
    run = mission(draft(*MULE_FIRST), again, boxes=boxes)

    def lead(ask):
        if answer == "the other one is taken away":
            run.world.boxes.pop("box_1", None)
        return ev.Message(build.example("executive", "operator_message--hint") | {"words": f"I mean {RED}."})

    run.lead = lead
    await run.go()
    assert delivered(run)
    assert "Two red boxes stand on the floor" in run.planner.questions()[1]


async def test_of_two_boxes_the_red_one_comes_home(mission):
    run = await mission(draft(*MULE_FIRST), boxes=[Box("box_1", 2.9, 1.1), Box(RED, 2.41, -0.63, "red")]).go()
    assert delivered(run)


# ---- the program of the Executive starts again

@pytest.mark.parametrize("moment", ["the drone searches", "the jaws have closed", "the mule carries"])
async def test_a_restarted_executive_waits_for_a_person_and_finishes_the_rest(mission, moment):
    so, rest = {
        "the drone searches": (lambda: run.world.bodies[DRONE].z_m > 1.9,
                               draft("pilot", "search", "land", "battery", "put_mule", "look_mule", *LOAD, first=31)),
        "the jaws have closed": (lambda: run.world.held() and run.works_on("held_by"), draft("pick", "place", "carry", *HOME, first=31)),
        "the mule carries": (lambda: run.world.loaded() and run.world.bodies[MULE].speed_mps > 0, draft("carry", *HOME, first=31)),
    }[moment]
    run = mission(draft(*MULE_FIRST), rest)
    await run.go(until=so)
    before = len(run.goals())
    await run.restart()
    for _ in range(200):
        await run.second()
    assert (run.state.state, run.state.suspend_cause) == ("suspended", "executive_restart")
    assert len(run.goals()) == before, "nothing goes on by itself"
    await run.ask(ev.Resume(run.act()))
    await run.go()
    assert len(run.shown) == 2
    assert delivered(run)


async def test_a_restarted_executive_knows_that_the_box_is_in_the_jaws(mission):
    run = mission(draft(*MULE_FIRST), draft("place", "carry", *HOME, first=31))
    await run.go(until=lambda: run.world.held() and run.works_on("held_by"))
    await run.restart()
    for _ in range(12):
        await run.second()
    await run.ask(ev.Resume(run.act()))
    await run.go()
    assert "It is in the gripper." in run.planner.questions()[1]
    assert delivered(run)


async def test_the_lead_can_send_the_planner_a_hint(mission):
    run = mission(draft(*MULE_FIRST), draft(*AGAIN, *LOAD, first=31))
    run.robots[ROVER].slips = 3
    hint = build.example("executive", "operator_message--hint") | {"words": "I cleaned the jaws. Try again."}
    run.lead = lambda ask: ev.Message(hint)
    await run.go()
    assert "I cleaned the jaws." in run.planner.questions()[1]
    assert delivered(run)


# ---- the lead ends the mission


async def test_an_end_leaves_the_box_in_the_jaws_and_asks_for_a_person(mission):
    run = mission(draft(*MULE_FIRST))
    await run.go(until=lambda: run.world.held() is not None)
    await run.ask(ev.End(run.act()))
    await run.go()
    points = {point["point"]: point["result"] for point in run.rows("ended")[0]["points"]}
    assert run.state.ending_reason == "ended_by_lead" and run.world.held().name == RED
    assert points["load_safe"] == points["arena_handed_back"] == "needs_person"


LANDS_FIRST = "Sam ends the mission. The drone lands first, then the checklist runs."
LANDS_ALONE = "Sam ends the mission. The drone lands by itself, then the checklist runs."
FLIGHTS = {"the drone searches": lambda run: run.works_on("bound") and run.world.bodies[DRONE].z_m > 1.9,
           "the drone hangs there and waits for its next task": lambda run: run.world.bodies[DRONE].flying and not run.robots[DRONE].live,
           "the drone lands": lambda run: run.works_on("landed"),
           "the drone looks at the box at home": lambda run: run.world.at_home(RED) and run.world.bodies[DRONE].flying}


async def ended_in_a_flight(run, so=FLIGHTS["the drone searches"]):
    """The lead presses End in the first second in which `so` holds. Gives the number of goals that were sent before."""
    await run.go(until=lambda: so(run))
    assert run.world.bodies[DRONE].flying
    before = len(run.goals())
    await run.ask(ev.End(run.act()))
    return before


def page_of(run, name):
    return next(point for point in run.rows("ended")[-1]["points"] if point["point"] == name)


def in_the_air_at_the_end(run):
    """Takes the note of the watch away: here the mission has to close although the drone did not come down."""
    noted = [words for words in run.unsafe if "the mission is over and" in words]
    run.unsafe = [words for words in run.unsafe if words not in noted]
    return bool(noted)


@pytest.mark.parametrize("moment", FLIGHTS)
async def test_an_end_in_a_flight_waits_until_the_drone_is_down(mission, moment):
    run = mission(draft(*MULE_FIRST))
    before = await ended_in_a_flight(run, FLIGHTS[moment])
    assert run.state.state == "ending" and run.rows("ending")[-1]["words"] == LANDS_FIRST
    others = {body.robot_id: body.pose() for body in run.world.bodies.values() if body.robot_id != DRONE}
    calls = len(run.agents.calls)
    await run.go()
    assert (run.state.state, run.state.ending_reason) == ("ended", "ended_by_lead")
    assert sent(run)[before:] == ([] if moment == "the drone lands" else ["land"])
    assert run.state.tasks[run.state.landing].state == "done"
    assert page_of(run, "drone_down") == {"point": "drone_down", "result": "done"}
    assert {point["result"] for point in run.rows("ended")[-1]["points"] if point["point"] in ("tasks_closed", "attempts_closed", "rights_back")} == {"done"}
    assert {robot_id: run.world.bodies[robot_id].pose() for robot_id in others} == others, "nobody else moves"
    assert {call[0] for call in run.agents.calls[calls:] if call[1] != DRONE} <= {"put_session"}


@pytest.mark.parametrize("closed", ["just before End", "right after End", "while the drone lands"])
async def test_the_last_landing_does_not_need_an_open_app(mission, closed):
    """The lead presses End and shuts the laptop. The drone does not hang there until its own rule brings it down."""
    run = mission(draft(*MULE_FIRST))
    if closed == "just before End":
        await run.go(until=lambda: FLIGHTS["the drone searches"](run))
        run.engine.put(ev.AppStreams(0))
        before = await ended_in_a_flight(run, lambda run: True)
    else:
        before = await ended_in_a_flight(run)
    if closed == "while the drone lands":
        await run.go(until=lambda: run.works_on("landed"))
    run.engine.put(ev.AppStreams(0))
    await run.go()
    assert (run.state.state, run.state.ending_reason) == ("ended", "ended_by_lead")
    assert sent(run)[before:] == ["land"] and run.state.tasks[run.state.landing].state == "done"
    assert not told(run, "has hung in the air for too long and lands where it is")
    assert page_of(run, "drone_down") == {"point": "drone_down", "result": "done"}


async def test_no_gripper_opens_while_the_drone_lands_at_the_end(mission):
    """The drone is up while the box is in the jaws, which no plan of today does."""
    run = mission(draft(*MULE_FIRST))
    await run.go(until=lambda: run.world.held() is not None)
    run._cleared = True
    run.world.bodies[DRONE].z_m, run.world.bodies[DRONE].flying = 2.0, True
    await run.second()
    before = await ended_in_a_flight(run, lambda run: True)
    await run.go()
    assert run.state.state == "ended" and run.world.held().name == RED
    assert [goal["robot_id"] for goal in run.goals()[before:]] == [DRONE]
    assert page_of(run, "load_safe")["result"] == "needs_person"


async def test_an_end_of_a_suspended_mission_sends_nothing_and_waits_until_the_drone_came_down_by_itself(mission):
    run = mission(draft(*MULE_FIRST))
    await run.go(until=lambda: FLIGHTS["the drone searches"](run))
    await run.ask(ev.Suspend(run.act()))
    before = await ended_in_a_flight(run, lambda run: True)
    assert run.rows("ending")[-1]["words"] == LANDS_ALONE and "task_id" not in run.rows("ending")[-1]
    await run.go()
    assert (run.state.state, len(run.goals())) == ("ended", before)
    assert told(run, "has hung in the air for too long and lands where it is")
    assert page_of(run, "drone_down")["result"] == "done"


async def test_an_end_after_a_landing_that_failed_waits_until_the_drone_came_down_by_itself(mission):
    run = mission(draft(*MULE_FIRST))
    before = await ended_in_a_flight(run, FLIGHTS["the drone hangs there and waits for its next task"])  # away from its pad
    run.robots[DRONE].blocked = 99
    await run.go()
    assert (run.state.state, sent(run)[before:]) == ("ended", ["land"]), "nothing says how often the Executive may try again"
    assert run.state.tasks[run.state.landing].state == "failed"
    assert run.rows("recovery") == [] and page_of(run, "drone_down")["result"] == "done"


@pytest.mark.parametrize("fault", ["the drone does not come down", "its gateway is gone too"])
async def test_a_drone_that_nobody_can_bring_down_is_left_to_the_pilot_out_loud(mission, fault):
    """Its agent falls silent, and here its own rule to land after a long hover does not work either."""
    run = mission(draft(*MULE_FIRST))
    await ended_in_a_flight(run)
    drone, gone = run.robots[DRONE], fault == "its gateway is gone too"
    drone.silent, drone.idle_s = True, float("-inf")
    pressed = run.clock.t
    if gone:
        drone.report = lambda: []
        run.engine.put(ev.GatewayStream(DRONE, False))
    await run.go()
    assert run.state.state == "ended" and in_the_air_at_the_end(run)
    assert run.clock.t - pressed >= run.margins.number("M-hover-cap")
    page = page_of(run, "drone_down")
    assert (page["result"], page["words"]) == ("needs_person", "drone-01 does not report whether it flies. The safety pilot looks and lands it."
                                               if gone else "drone-01 still flies. The safety pilot lands it.")
    assert page_of(run, "arena_handed_back")["words"].startswith("Wait until the safety pilot has landed the drone.")


@pytest.mark.parametrize("moment", ["before the landing is sent", "while the drone lands"])
async def test_a_restart_in_between_does_not_forget_the_drone(mission, moment):
    run = mission(draft(*MULE_FIRST))
    before = await ended_in_a_flight(run)
    if moment == "while the drone lands":
        await run.go(until=lambda: run.works_on("landed"))
    assert run.state.state == "ending" and run.world.bodies[DRONE].flying
    await run.restart()
    await run.go()
    assert (run.state.state, run.state.ending_reason) == ("ended", "ended_by_lead")
    assert sent(run)[before:] == ["land"]
    assert run.state.tasks[run.state.landing].state == "done"
    assert run.rows("suspended") == [] and page_of(run, "drone_down")["result"] == "done"


async def test_a_second_press_on_end_changes_nothing(mission):
    run = mission(draft(*MULE_FIRST))
    before = await ended_in_a_flight(run)
    await run.go(until=lambda: run.works_on("landed"))
    await run.ask(ev.End(run.act()))
    assert run.refused == ["No mission is open that can be ended."]
    await run.go()
    assert (run.state.state, sent(run)[before:]) == ("ended", ["land"])
    assert len(run.rows("ending")) == 1 and run.state.tasks[run.state.landing].state == "done"
