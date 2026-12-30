"""A robot that stands in the way gets the right to move, steps aside and gives it back. One robot moves at any time."""

import pytest

from hive_common import pages
from hive_exec import aside, ending, engine, flow, fold, leases, resume, rules, suspend, track, view
from hive_exec.testing import build
from hive_exec.types import RobotNow

RUN = "rt-90ab"
STILL = {"v_mps": 0, "w_radps": 0}
FETCHED = ("t1", "t2", "t3", "t4", "t5", "t6", "t7", "t8", "t9")  # the box is on the deck, so the mule carries it next
CARRY = "m12.r3.t10.a1"
BUDGET = "M-budget-reorder"


async def carrying(**over):
    """The mule carries the box home and has the right to move. The rover stands idle."""
    ctx = build.make_ctx()
    ctx.mem.executive_epoch = "exec-1"
    ctx.state.plan = build.plan()
    ctx.state.tasks = fold.merged(ctx.state, ctx.state.plan)
    ctx.state.target, ctx.state.allow = "box_17", ("next_stage",)
    for task_id in FETCHED:
        ctx.state.tasks[task_id].state = "done"
    mono = ctx.clock.mono()
    for robot_id in ("mule-01", "rover-01", "drone-01"):
        package = build.package(robot_id)
        for skill in package["skills"]:
            skill["state"] = "tested"
        ctx.fleet.robots[robot_id] = RobotNow(
            robot_id, record=build.record(robot_id), package=package, heartbeat=build.heartbeat(robot_id), heartbeat_mono=mono,
            gateway=build.gateway(robot_id, measured=STILL), still_mono=mono - 10, runtime_epoch=RUN, stream_open=True)
    ctx.fleet.app_streams, ctx.fleet.app_gone_mono = 1, None
    task = ctx.state.tasks["t10"].task
    goal = build.goal(attempt_id=CARRY, robot_id="mule-01", kind="task", success=task["success"], pre=[], hold=[])
    ids = {"attempt_id": CARRY, "task_id": "t10", "robot_id": "mule-01"}
    ctx.write("dispatch_intent", "Sent.", message=goal, **ids)
    ctx.write("agent_event", "Taken.", message=build.status(CARRY, "working", robot_id="mule-01", at=ctx.clock.now()), **ids)
    await leases.give(ctx, CARRY)
    await settle(ctx)
    ctx.agents.calls.clear()
    ctx.rows.clear()
    return ctx


async def settle(ctx) -> None:
    """What the engine does after an event."""
    for _ in range(12):
        step = flow.next_step(ctx.state, ctx.fleet, ctx.mem, ctx.margins, ctx.clock.now(), ctx.clock.mono())
        assert len([g for g in ctx.state.grants.values() if g.resource == "motion" and g.state != "back"]) <= 1
        if step is None:
            return
        module, name, *more = engine.STEPS[type(step)]
        await getattr(engine.part(module), name)(ctx, *vars(step).values(), *more)
    raise AssertionError(f"The steps do not end: {step}")


async def beat(ctx, robot_id: str, yield_state: str = "none", *grants: str, **over) -> None:
    ctx.clock.set(ctx.clock.t + 1)
    page = build.heartbeat(robot_id, at=ctx.clock.now(), yield_state=yield_state, grants_held=list(grants), **over)
    await track.on_beat(ctx, robot_id, pages.check(page))
    await settle(ctx)


async def blocked(ctx) -> None:
    """The rover is in the way of the mule, and both say so."""
    await beat(ctx, "mule-01", "paused", "motion-1")
    await beat(ctx, "rover-01", "asked_to_move")


async def stepping(ctx) -> None:
    """The rover has the right to step aside, as motion-2."""
    await blocked(ctx)
    await beat(ctx, "mule-01", "paused")
    assert held(ctx) == ("motion-2", "yield:rover-01")
    ctx.rows.clear()
    ctx.agents.calls.clear()


def held(ctx) -> tuple[str, str] | None:
    motion = ctx.state.held("motion")
    return (motion.grant_id, motion.holder) if motion else None


def events(ctx) -> list[str]:
    return [row["event"] for row in ctx.rows]


def sent(ctx, name: str) -> list:
    return [call[1:] for call in ctx.agents.calls if call[0] == name]


async def test_the_right_goes_to_the_robot_in_the_way_and_back():
    ctx = await carrying()
    await blocked(ctx)
    assert events(ctx) == ["recovery", "revoke"]
    assert sent(ctx, "revoke") == [("mule-01", "motion-1")] and sent(ctx, "put_grant") == []  # the mule may still have it
    assert ctx.state.attempts[CARRY].state == "working" and sent(ctx, "cancel") == []

    await beat(ctx, "mule-01", "paused")
    given = sent(ctx, "put_grant")
    assert [(robot, page["grant_id"], page["holder"], page["robot_id"]) for robot, page in given] == [
        ("rover-01", "motion-2", "yield:rover-01", "rover-01")]
    await beat(ctx, "rover-01", "asked_to_move", "motion-2")
    assert held(ctx) == ("motion-2", "yield:rover-01")

    await beat(ctx, "rover-01", "none", "motion-2")
    assert sent(ctx, "revoke")[-1] == ("rover-01", "motion-2")
    assert len(sent(ctx, "put_grant")) == 1  # not before the rover has given it back
    await beat(ctx, "rover-01")
    assert held(ctx) == ("motion-3", CARRY)
    assert events(ctx) == ["recovery", "revoke", "released", "grant", "revoke", "released", "grant"]
    assert ctx.state.state == "executing"


async def test_it_costs_one_change_inside_the_approval():
    ctx = await carrying()
    before = ctx.state.budgets[BUDGET]
    await stepping(ctx)
    assert ctx.state.budgets[BUDGET] == before - 1
    ctx = await carrying()
    await blocked(ctx)
    row = ctx.rows[0]
    assert (row["event"], row["decided_by"], row["class"], row["robot_id"]) == ("recovery", "envelope", "busy", "rover-01")
    assert "mule-01" in row["words"]


async def test_a_robot_that_never_gets_out_of_the_way_ends_the_waiting():
    ctx = await carrying()
    await stepping(ctx)
    last = ctx.state.held("motion").given_at + rules.ASIDE_S
    while ctx.clock.now() + 2 < last:
        await beat(ctx, "mule-01", "paused")
        await beat(ctx, "rover-01", "asked_to_move", "motion-2")
    assert events(ctx) == [] and held(ctx) == ("motion-2", "yield:rover-01")

    ctx.clock.set(last)
    await beat(ctx, "rover-01", "asked_to_move", "motion-2")
    assert events(ctx) == ["revoke", "cancel_intent"] and ctx.rows[1]["reason"] == "PATH_BLOCKED"
    assert sent(ctx, "revoke") == [("rover-01", "motion-2")]
    await beat(ctx, "rover-01", "asked_to_move")
    assert held(ctx) is None and sent(ctx, "put_grant") == []  # nobody moves until the mule says how its attempt ended


async def test_without_budget_the_attempt_ends_like_a_stuck_one():
    ctx = await carrying()
    ctx.state.budgets[BUDGET] = 0
    await blocked(ctx)
    assert events(ctx) == ["cancel_intent"] and ctx.rows[0]["reason"] == "PATH_BLOCKED"
    assert held(ctx) == ("motion-1", CARRY)
    await beat(ctx, "rover-01", "asked_to_move")
    assert events(ctx) == ["cancel_intent"]


def _latched(ctx):
    ctx.fleet.robots["rover-01"].gateway["latched"] = True


def _by_hand(ctx):
    ctx.fleet.robots["rover-01"].gateway["mode"] = "manual"


def _drone(ctx):
    ctx.fleet.robots["rover-01"].gateway = build.gateway("drone-01") | {"robot_id": "rover-01"}


def _no_app(ctx):
    ctx.fleet.app_streams = 0


def _no_stream(ctx):
    ctx.fleet.robots["rover-01"].stream_open = False


def _works(ctx):
    ctx.write("dispatch_intent", "Sent.", message=build.goal(attempt_id="m12.r3.t8.a1", robot_id="rover-01"),
              attempt_id="m12.r3.t8.a1", task_id="t8", robot_id="rover-01")


def _person(ctx):
    ctx.state.tasks["t7"].state = "running"


def _deck(ctx):
    ctx.write("grant", "The deck.", grant_id="mule_deck-1", robot_id="rover-01", attempt_id=CARRY, task_id="t10", message={
        "schema": "hive.grant/v1", "grant_id": "mule_deck-1", "resource": "mule_deck", "robot_id": "rover-01", "holder": CARRY})


def _box_in_the_jaws(ctx):
    ctx.state.tasks["t9"].state = "waiting"  # gripped, and not set down yet


@pytest.mark.parametrize("change", [_latched, _by_hand, _drone, _no_app, _no_stream, _works, _person, _deck, _box_in_the_jaws])
async def test_a_robot_that_must_not_move_gets_nothing(change):
    ctx = await carrying()
    ctx.fleet.robots["mule-01"].heartbeat = build.heartbeat("mule-01", yield_state="paused", grants_held=["motion-1"])
    ctx.fleet.robots["rover-01"].heartbeat = build.heartbeat("rover-01", yield_state="asked_to_move")
    assert _next(ctx) == "rover-01"
    change(ctx)
    assert _next(ctx) is None


def _next(ctx) -> str | None:
    return aside.next_robot(ctx.state, ctx.fleet, ctx.mem, ctx.margins, ctx.clock.mono())


async def test_an_old_heartbeat_moves_nobody():
    ctx = await carrying()
    ctx.fleet.robots["mule-01"].heartbeat = build.heartbeat("mule-01", yield_state="paused", grants_held=["motion-1"])
    ctx.fleet.robots["rover-01"].heartbeat = build.heartbeat("rover-01", yield_state="asked_to_move")
    ctx.fleet.robots["rover-01"].heartbeat_mono -= ctx.margins.number("M-agent-silent", "rover-01")
    assert _next(ctx) is None


@pytest.mark.parametrize("mule, rover", [("none", "asked_to_move"), ("paused", "none"), ("stuck", "asked_to_move")])
async def test_both_robots_have_to_say_it(mule, rover):
    ctx = await carrying()
    ctx.fleet.robots["mule-01"].heartbeat = build.heartbeat("mule-01", yield_state=mule, grants_held=["motion-1"])
    ctx.fleet.robots["rover-01"].heartbeat = build.heartbeat("rover-01", yield_state=rover)
    assert _next(ctx) is None


async def test_a_robot_that_has_already_moved_gets_no_right():
    """It was carried away while the mule gave its right back."""
    ctx = await carrying()
    await blocked(ctx)
    await beat(ctx, "rover-01")
    await beat(ctx, "mule-01", "paused")
    assert held(ctx) == ("motion-2", CARRY)


# ---- the right is a right to move like every other one

async def renewals(ctx) -> int:
    ctx.agents.calls.clear()
    await leases.Renewer(ctx).tick()
    return len(sent(ctx, "put_grant"))


async def test_the_app_and_the_log_show_who_may_move():
    ctx = await carrying()
    await blocked(ctx)
    await beat(ctx, "mule-01", "paused")
    page = pages.check(view.mission_state(ctx.state, with_plan=True))
    (motion,) = [grant for grant in page["grants"] if grant["resource"] == "motion"]
    assert (motion["robot_id"], motion["holder"]) == ("rover-01", "yield:rover-01")
    assert events(ctx) == ["recovery", "revoke", "released", "grant"]
    for row in ctx.rows:
        pages.check(row)


async def test_the_right_is_renewed_only_while_the_robot_asks():
    ctx = await carrying()
    await stepping(ctx)
    assert await renewals(ctx) == 1
    rover = ctx.fleet.robots["rover-01"]
    rover.heartbeat = rover.heartbeat | {"yield_state": "none"}
    assert await renewals(ctx) == 0


@pytest.mark.parametrize("change", [_latched, _by_hand, _no_app, _no_stream, _person])
async def test_the_right_is_not_renewed_when_the_robot_must_stop(change):
    ctx = await carrying()
    await stepping(ctx)
    change(ctx)
    assert await renewals(ctx) == 0


async def test_a_suspension_takes_the_right_back_and_nobody_gets_one():
    ctx = await carrying()
    await stepping(ctx)
    await suspend.suspend(ctx, "lead_hold")
    assert ("rover-01", "motion-2") in sent(ctx, "revoke")
    ctx.agents.calls.clear()
    await beat(ctx, "rover-01", "asked_to_move")
    assert held(ctx) is None and sent(ctx, "put_grant") == []


async def test_stop_all_takes_the_right_back():
    ctx = await carrying()
    await stepping(ctx)
    for robot_id in list(ctx.fleet.robots):
        await track.on_gateway(ctx, robot_id, pages.check(build.gateway(robot_id, latched=True, cause="stop_all", measured=STILL)))
    assert ctx.state.state == "suspended"
    assert ("rover-01", "motion-2") in sent(ctx, "revoke")


async def test_the_end_of_the_mission_takes_the_right_back():
    ctx = await carrying()
    await stepping(ctx)
    await ending.begin(ctx, "object_not_found")
    await ending.go_on(ctx)
    assert ("rover-01", "motion-2") in sent(ctx, "revoke")


async def test_a_robot_that_falls_silent_while_it_steps_aside_suspends_the_mission():
    """Also when the plan does not name it: it may still move."""
    ctx = await carrying()
    await stepping(ctx)
    versions = ctx.state.plan["versions"]
    versions["packages"] = [package for package in versions["packages"] if package["robot_id"] != "rover-01"]
    await beat(ctx, "drone-01")
    ctx.clock.set(ctx.clock.t + ctx.margins.number("M-agent-silent", "rover-01"))
    ctx.fleet.robots["mule-01"].heartbeat_mono = ctx.fleet.robots["drone-01"].heartbeat_mono = ctx.clock.mono()
    await track.on_tick(ctx)
    row = next(row for row in ctx.rows if row["event"] == "suspended")
    assert (row["cause"], row["robot_id"]) == ("agent_silent", "rover-01")


@pytest.mark.parametrize("stop", ["latched", "silent"])
async def test_a_robot_that_a_person_places_later_is_still_watched_while_it_steps_aside(stop):
    """The person step makes up for a robot that waits, not for one that may move."""
    ctx = await carrying()
    await stepping(ctx)
    later = ctx.state.tasks["t7"]
    later.state, later.task = "waiting", later.task | {"after": ["t10"], "person": later.task["person"] | {"about": ["rover-01"]}}
    assert resume.covered(ctx.state, "rover-01")
    if stop == "latched":
        await track.on_gateway(ctx, "rover-01", pages.check(build.gateway("rover-01", latched=True, cause="robot_stop", measured=STILL)))
    else:
        ctx.clock.set(ctx.clock.t + ctx.margins.number("M-agent-silent", "rover-01"))
        ctx.fleet.robots["mule-01"].heartbeat_mono = ctx.fleet.robots["drone-01"].heartbeat_mono = ctx.clock.mono()
        await track.on_tick(ctx)
    assert ctx.state.state == "suspended" and ("rover-01", "motion-2") in sent(ctx, "revoke")


async def test_after_a_restart_the_right_is_still_known_and_taken_back():
    ctx = await carrying()
    await stepping(ctx)
    again = build.make_ctx(ctx.state)
    again.fleet, again.margins = ctx.fleet, ctx.margins
    again.write("suspended", "The Executive restarted.", cause="executive_restart")
    await suspend.clean_up(again, "rover-01")
    assert ("rover-01", "motion-2") in sent(again, "revoke")


async def test_the_carrier_gets_one_new_right_and_not_a_second_one():
    ctx = await carrying()
    await stepping(ctx)
    await beat(ctx, "rover-01", "none", "motion-2")
    await beat(ctx, "rover-01")
    assert held(ctx) == ("motion-3", CARRY)
    ctx.state.grants["motion-3"].state = "back"  # the mule arrived and gave the right back itself
    await settle(ctx)
    assert held(ctx) is None
