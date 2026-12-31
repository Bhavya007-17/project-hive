"""Rights: one at a time, back only by a heartbeat, renewed only while a person can stop the robot."""

from types import SimpleNamespace

import pytest

from hive_common import pages
from hive_exec import flow, fold, ids, leases, suspend
from hive_exec.errors import NotFound, Refused
from hive_exec.testing import build
from hive_exec.types import MissionView, RobotNow

RUN = "rt-90ab"  # runtime_epoch of the example heartbeat
ACT = {"act_id": "a1", "operator_name": "Sam"}
STILL = {"v_mps": 0, "w_radps": 0}


def mission(*done: str):
    """The red box mission with these tasks done. Every robot is connected and rests, and the app is open."""
    ctx = build.make_ctx()
    ctx.state.plan = build.plan()
    ctx.state.tasks = fold.merged(ctx.state, ctx.state.plan)
    ctx.state.target = "box_17"
    for task_id in done:
        ctx.state.tasks[task_id].state = "done"
    mono = ctx.clock.mono()
    for robot_id in ("mule-01", "rover-01", "drone-01"):
        ctx.fleet.robots[robot_id] = RobotNow(
            robot_id, heartbeat=build.heartbeat(robot_id), heartbeat_mono=mono, gateway=build.gateway(robot_id, measured=STILL),
            still_mono=mono - 10, runtime_epoch=RUN, stream_open=True)
    ctx.fleet.app_streams, ctx.fleet.app_gone_mono = 1, None
    return ctx


def start(ctx, task_id: str, state: str = "working", number: int = 1, **over) -> str:
    """The goal of a task is sent and its agent has answered."""
    task = ctx.state.tasks[task_id].task
    attempt_id = f"m12.r3.{task_id}.a{number}"
    goal = build.goal(attempt_id=attempt_id, robot_id=task["robot_id"], kind=task["kind"], success=task["success"], needs=task.get("needs", ["motion"]),
                      pre=[], hold=[])
    ids = {"attempt_id": attempt_id, "task_id": task_id, "robot_id": task["robot_id"]}
    ctx.write("dispatch_intent", "Sent.", message=goal, **ids)
    ctx.write("agent_event", "Taken.", message=build.status(attempt_id, state, robot_id=task["robot_id"], at=ctx.clock.now(), **over), **ids)
    return attempt_id


async def beat(ctx, robot_id: str, *grants: str, **over) -> None:
    robot = ctx.fleet.robots[robot_id]
    robot.heartbeat = pages.check(build.heartbeat(robot_id, at=ctx.clock.now(), grants_held=list(grants), **over))
    await leases.on_beat(ctx, robot_id)


def events(ctx) -> list[str]:
    return [row["event"] for row in ctx.rows]


def puts(ctx) -> list[dict]:
    return [call[2] for call in ctx.agents.calls if call[0] == "put_grant"]


async def test_the_next_right_to_move_waits_for_the_heartbeat_without_the_last_one():
    ctx = mission("t1", "t2")
    first = start(ctx, "t3")
    await leases.give(ctx, first)
    await beat(ctx, "drone-01", "motion-1")
    second = start(ctx, "t4")
    await leases.give(ctx, second)
    assert [page["grant_id"] for page in puts(ctx)] == ["motion-1"]

    ctx.clock.set(1)
    await beat(ctx, "drone-01")
    assert ctx.rows[-1]["event"] == "released"
    assert ctx.rows[-1]["words"] == "motion-1 is back from drone-01"
    await leases.give(ctx, second)
    assert [(page["grant_id"], page["holder"]) for page in puts(ctx)] == [("motion-1", first), ("motion-2", second)]
    assert puts(ctx)[1]["expires_mono_s"] == ctx.clock.mono() + 3


async def test_a_place_gets_motion_first_and_then_the_deck():
    ctx = mission("t1", "t2", "t8")
    attempt = start(ctx, "t9", "submitted")
    await leases.give(ctx, attempt)
    assert [page["resource"] for page in puts(ctx)] == ["motion", "mule_deck"]
    assert "expires_mono_s" not in puts(ctx)[1]
    assert [r["event"] for r in ctx.rows if "message" in r][-2:] == ["grant", "grant"]


async def test_no_deck_right_while_the_mule_rolls():
    ctx = mission("t1", "t2", "t8")
    ctx.fleet.robots["mule-01"].gateway["measured"] = {"v_mps": 0.2, "w_radps": 0}
    await leases.give(ctx, start(ctx, "t9", "submitted"))
    assert [page["resource"] for page in puts(ctx)] == ["motion"]
    assert "GiveGrants:m12.r3.t9.a1" in ctx.mem.tried


async def test_a_young_heartbeat_without_the_right_is_no_return():
    ctx = mission("t1", "t2")
    await leases.give(ctx, start(ctx, "t3"))
    ctx.clock.set(1)
    await beat(ctx, "drone-01")  # it was on its way when the right came
    assert "released" not in events(ctx)
    ctx.clock.set(3.1)
    await beat(ctx, "drone-01")
    assert events(ctx)[-1] == "released"


async def test_a_young_heartbeat_that_is_read_late_is_no_return_either():
    """The stream stood for a while. What counts is when the agent made the heartbeat, not when it is read."""
    ctx = mission("t1", "t2")
    await leases.give(ctx, start(ctx, "t3"))
    young = pages.check(build.heartbeat("drone-01", at=ctx.clock.now() + 0.1))  # it was on its way when the right came
    ctx.clock.set(3.1)
    ctx.fleet.robots["drone-01"].heartbeat = young
    await leases.on_beat(ctx, "drone-01")
    assert "released" not in events(ctx) and ctx.state.held("motion").grant_id == "motion-1"


async def test_a_right_that_only_its_renewal_brought_is_not_back_by_a_heartbeat_from_just_before():
    """The first call got lost. The settle time counts from the last call that could bring the right."""
    ctx = mission("t1", "t2")
    ctx.agents.break_("drone-01")
    await leases.give(ctx, start(ctx, "t3"))
    ctx.agents.fix("drone-01")
    ctx.clock.set(2.5)
    await leases.Renewer(ctx).tick()
    await beat(ctx, "drone-01")  # the agent made it just before the renewal came
    assert "released" not in events(ctx) and ctx.state.held("motion").grant_id == "motion-1"
    ctx.clock.set(3)
    await beat(ctx, "drone-01", "motion-1")
    ctx.clock.set(4)
    await beat(ctx, "drone-01")
    assert events(ctx)[-1] == "released"


async def test_a_heartbeat_from_before_the_right_is_no_return():
    ctx = mission("t1", "t2")
    ctx.clock.set(5)
    await leases.give(ctx, start(ctx, "t3"))
    await leases.revoke(ctx, "motion-1", "Back, please.")
    robot = ctx.fleet.robots["drone-01"]
    robot.heartbeat = build.heartbeat("drone-01", at=ctx.clock.now() - 1)
    await leases.on_beat(ctx, "drone-01")
    assert "released" not in events(ctx)


async def test_a_new_run_that_does_not_list_the_right_frees_nothing():
    ctx = mission("t1", "t2")
    await leases.give(ctx, start(ctx, "t3"))
    await beat(ctx, "drone-01", "motion-1")
    ctx.clock.set(20)
    await beat(ctx, "drone-01", runtime_epoch="rt-0002")
    assert ctx.state.held("motion").grant_id == "motion-1"

    ctx.fleet.robots["drone-01"].hello_grants = frozenset(["motion-1"])  # another new run knows of it, so its word counts
    await beat(ctx, "drone-01", runtime_epoch="rt-0003")
    assert ctx.state.held("motion") is None


async def test_after_a_restart_of_the_executive_an_old_run_still_counts():
    ctx = mission("t1", "t2")
    await leases.give(ctx, start(ctx, "t3"))
    ctx.mem.replies.clear()
    hello = build.example("executive", "hello--reconnected") | {"robot_id": "drone-01", "runtime_epoch": RUN}
    leases.note_run(ctx, "drone-01", hello | {"started_at": ctx.clock.now() - 100})
    ctx.clock.set(20)
    await beat(ctx, "drone-01")
    assert ctx.state.held("motion") is None


async def test_the_deck_right_keeps_its_id_over_a_suspension_and_gets_the_new_holder():
    ctx = mission("t1", "t2", "t8")
    old = start(ctx, "t9", "submitted")
    await leases.give(ctx, old)
    ctx.write("suspended", "Stop.", cause="stop_all")
    await leases.revoke(ctx, "motion-1", "Back, please.")
    ctx.clock.set(1)
    await beat(ctx, "rover-01", "mule_deck-1")
    ctx.write("agent_event", "Stopped.", message=build.status(old, "canceled", at=ctx.clock.now()), attempt_id=old, task_id="t9",
              robot_id="rover-01")
    ctx.state.state, ctx.state.agents_suspended = "executing", False
    new = start(ctx, "t9", "submitted", number=2)
    await leases.give(ctx, new)
    assert [(p["grant_id"], p["holder"]) for p in puts(ctx)[-2:]] == [("motion-2", new), ("mule_deck-1", new)]
    assert ctx.state.held("mule_deck").holder == new


async def test_a_deck_right_given_again_is_not_back_by_a_heartbeat_that_was_on_its_way():
    ctx = mission("t1", "t2", "t8")
    old = start(ctx, "t9", "submitted")
    await leases.give(ctx, old)
    await beat(ctx, "rover-01", "motion-1", "mule_deck-1")
    ctx.write("suspended", "Stop.", cause="stop_all")
    await leases.revoke(ctx, "motion-1", "Back, please.")
    ctx.clock.set(1)
    await beat(ctx, "rover-01", "mule_deck-1")
    ctx.write("agent_event", "Stopped.", message=build.status(old, "canceled", at=ctx.clock.now()), attempt_id=old, task_id="t9",
              robot_id="rover-01")
    rover = ctx.fleet.robots["rover-01"]
    rover.runtime_epoch, rover.hello_grants = "rt-0002", frozenset()  # its agent started again and lists nothing
    ctx.state.state, ctx.state.agents_suspended = "executing", False
    new = start(ctx, "t9", "submitted", number=2)
    ctx.clock.set(40)
    await leases.give(ctx, new)

    ctx.clock.set(40.5)
    await beat(ctx, "rover-01", "motion-2", runtime_epoch="rt-0002")  # sent before the deck right arrived
    assert ctx.state.held("mule_deck").holder == new
    assert events(ctx)[-1] == "grant"

    ctx.clock.set(41)
    await beat(ctx, "rover-01", "motion-2", "mule_deck-1", runtime_epoch="rt-0002")
    ctx.clock.set(42)
    await beat(ctx, "rover-01", "motion-2", runtime_epoch="rt-0002")
    assert (events(ctx)[-1], ctx.state.held("mule_deck")) == ("released", None)


async def test_no_right_to_move_while_a_person_is_on_the_floor():
    ctx = mission("t1")
    ctx.state.tasks["t2"].state = "running"
    attempt = start(ctx, "t8")
    await leases.give(ctx, attempt)
    assert puts(ctx) == []
    ctx.state.tasks["t2"].state = "done"
    await leases.give(ctx, attempt)
    assert puts(ctx)[0]["resource"] == "motion"


@pytest.mark.parametrize("change", ["latched", "no app", "suspended", "composer"])
async def test_no_right_to_move_when_nobody_could_stop_the_robot_or_it_is_stopped(change):
    ctx = mission("t1", "t2")
    attempt = start(ctx, "t3")
    if change == "composer":  # its motion tests are not over
        ctx.mem.composer_grant = {"grant_id": "motion-1", "robot_id": "mule-01", "expires_mono_s": ctx.clock.mono() + 3}
    elif change == "latched":
        ctx.fleet.robots["drone-01"].gateway |= {"latched": True, "cause": "robot_stop"}
    elif change == "no app":
        ctx.fleet.app_streams = 0
    else:
        ctx.state.agents_suspended = True
    await leases.give(ctx, attempt)
    assert puts(ctx) == []


async def test_the_last_landing_gets_the_right_to_move_without_an_open_app():
    ctx = mission("t1", "t2", "t3")
    landing = start(ctx, "t5")
    ctx.fleet.app_streams = 0
    await leases.give(ctx, landing)
    assert puts(ctx) == [], "a landing in the middle of the mission still needs one"
    ctx.write("ending", "Sam ends the mission.", end_reason="ended_by_lead", robot_id="drone-01", task_id="t5")
    await leases.give(ctx, landing)
    assert [page["resource"] for page in puts(ctx)] == ["motion"]


async def test_an_agent_that_waits_for_the_right_also_gets_the_answer():
    ctx = mission("t1", "t2")
    asked = build.example("executive", "status--asks")["hand_up"] | {"kind": "awaiting_grant"}
    attempt = start(ctx, "t3", "input_required", hand_up=asked)
    await leases.give(ctx, attempt)
    sent = [call for call in ctx.agents.calls if call[0] in ("put_grant", "answer")]
    assert [call[0] for call in sent] == ["put_grant", "answer"]
    assert (sent[1][2]["kind"], sent[1][2]["grant_id"]) == ("grant_ref", "motion-1")


async def test_a_right_that_the_agent_did_not_take_stays_in_the_log():
    ctx = mission("t1", "t2")
    ctx.agents.break_("drone-01")
    await leases.give(ctx, start(ctx, "t3"))
    assert events(ctx)[-1] == "grant"
    assert ctx.state.held("motion").grant_id == "motion-1"


async def test_a_revoke_that_was_lost_is_sent_again_at_the_next_heartbeat():
    ctx = mission("t1", "t2")
    await leases.give(ctx, start(ctx, "t3"))
    ctx.agents.break_("drone-01")
    await leases.revoke(ctx, "motion-1", "Back, please.")
    ctx.agents.fix("drone-01")
    ctx.clock.set(1)
    await beat(ctx, "drone-01", "motion-1")
    await beat(ctx, "drone-01", "motion-1")
    assert [call[0] for call in ctx.agents.calls].count("revoke") == 2
    assert events(ctx).count("revoke") == 1


async def test_a_revoke_that_was_lost_makes_no_return_of_a_heartbeat_from_before_the_right_came():
    """The right reached the agent and the revoke did not. A heartbeat that the agent made before it had the right proves nothing."""
    ctx = mission("t1", "t2")
    await leases.give(ctx, start(ctx, "t3"))
    young = pages.check(build.heartbeat("drone-01", at=ctx.clock.now() + 0.1))  # it was on its way when the right came
    ctx.agents.break_("drone-01")
    await leases.revoke(ctx, "motion-1", "Back, please.")
    ctx.agents.fix("drone-01")
    ctx.clock.set(0.5)
    ctx.fleet.robots["drone-01"].heartbeat = young
    await leases.on_beat(ctx, "drone-01")
    assert "released" not in events(ctx) and ctx.state.held("motion").grant_id == "motion-1"
    ctx.clock.set(1)
    await beat(ctx, "drone-01", "motion-1")  # the agent has the right, so the revoke goes out again
    ctx.clock.set(2)
    await beat(ctx, "drone-01")
    assert events(ctx)[-1] == "released"


# ---- the renewer

async def test_the_renewer_sends_a_new_end_every_second_and_writes_nothing():
    ctx = mission("t1", "t2")
    await leases.give(ctx, start(ctx, "t3"))
    renewer, rows = leases.Renewer(ctx), len(ctx.rows)
    assert renewer.every_s == 1
    ctx.clock.set(1)
    await renewer.tick()
    assert puts(ctx)[-1]["expires_mono_s"] == ctx.clock.mono() + 3
    assert puts(ctx)[-1] | {"expires_mono_s": 0} == puts(ctx)[0] | {"expires_mono_s": 0}
    assert len(ctx.rows) == rows
    assert ctx.state.held("motion").expires_mono_s == ctx.clock.mono() + 3  # the state page shows the end that holds now


@pytest.mark.parametrize("change", ["latched", "no app", "revoked", "suspended", "attempt over", "ended"])
async def test_the_renewer_stops_by_itself(change):
    ctx = mission("t1", "t2")
    attempt_id = start(ctx, "t3")
    await leases.give(ctx, attempt_id)
    if change == "attempt over":
        ctx.write("agent_event", "Done.", message=build.status(attempt_id, "completed", robot_id="drone-01", at=ctx.clock.now()),
                  attempt_id=attempt_id, task_id="t3", robot_id="drone-01")
    elif change == "ended":
        ctx.state.state = "ended"
    elif change == "latched":
        ctx.fleet.robots["drone-01"].gateway |= {"latched": True, "cause": "robot_stop"}
    elif change == "no app":
        ctx.fleet.app_streams = 0
    elif change == "revoked":
        await leases.revoke(ctx, "motion-1", "Back, please.")
    else:
        ctx.write("suspended", "Stop.", cause="lead_hold")
    await leases.Renewer(ctx).tick()
    assert len(puts(ctx)) == 1


@pytest.mark.parametrize("apps", [1, 0])
async def test_the_right_of_the_last_landing_is_renewed_until_the_checklist_begins(apps):
    ctx = mission("t1", "t2", "t3")
    await leases.give(ctx, start(ctx, "t5"))
    ctx.write("ending", "Sam ends the mission.", end_reason="ended_by_lead", robot_id="drone-01", task_id="t5")
    ctx.fleet.app_streams = apps
    await leases.Renewer(ctx).tick()
    assert len(puts(ctx)) == 2
    ctx.mem.waits[flow.CHECKLIST] = ctx.clock.mono()
    await leases.Renewer(ctx).tick()
    assert len(puts(ctx)) == 2


async def test_a_failed_renewal_changes_nothing():
    ctx = mission("t1", "t2")
    await leases.give(ctx, start(ctx, "t3"))
    before, rows = ctx.state.held("motion"), len(ctx.rows)
    end = before.expires_mono_s
    ctx.agents.break_("drone-01")
    ctx.clock.set(1)
    await leases.Renewer(ctx).tick()
    assert ctx.state.held("motion") == before
    assert before.expires_mono_s == end
    assert len(ctx.rows) == rows


async def test_a_right_that_is_revoked_while_its_renewal_is_on_the_way_is_revoked_again():
    ctx = mission("t1", "t2")
    await leases.give(ctx, start(ctx, "t3"))
    put_grant = ctx.agents.put_grant

    async def late(robot_id: str, page: dict) -> None:
        await leases.revoke(ctx, "motion-1", "Back, please.")  # the loop takes it back before the renewal has arrived
        await put_grant(robot_id, page)

    ctx.agents.put_grant = late
    await leases.Renewer(ctx).tick()
    assert [call[0] for call in ctx.agents.calls][-3:] == ["revoke", "put_grant", "revoke"]


async def test_a_right_that_came_back_while_its_renewal_was_on_the_way_is_revoked_again():
    """The renewal overtook nothing: it reaches the agent last, and the next robot may have the right to move by then."""
    ctx = mission("t1", "t2")
    await leases.give(ctx, start(ctx, "t3"))
    put_grant = ctx.agents.put_grant

    async def late(robot_id: str, page: dict) -> None:
        await leases.revoke(ctx, "motion-1", "Back, please.")
        ctx.clock.set(1)
        await beat(ctx, "drone-01")
        assert ctx.state.held("motion") is None
        await put_grant(robot_id, page)

    ctx.agents.put_grant = late
    await leases.Renewer(ctx).tick()
    assert [call[0] for call in ctx.agents.calls][-3:] == ["revoke", "put_grant", "revoke"]


async def test_a_right_that_is_back_and_then_listed_again_is_revoked_again():
    """The Executive gave up a renewal after one second. It reached the agent later, when the right was back."""
    ctx = mission("t1", "t2")
    await leases.give(ctx, start(ctx, "t3"))
    ctx.clock.set(1)
    await beat(ctx, "drone-01", "motion-1")
    await leases.revoke(ctx, "motion-1", "Back, please.")
    ctx.clock.set(2)
    await beat(ctx, "drone-01")
    assert events(ctx)[-1] == "released"
    ctx.clock.set(3)
    await beat(ctx, "drone-01", "motion-1")
    await beat(ctx, "drone-01", "motion-1")
    assert [call for call in ctx.agents.calls if call[0] == "revoke"] == [("revoke", "drone-01", "motion-1")] * 2


# ---- the lead frees a right

async def held_by_rover(ctx) -> None:
    await leases.give(ctx, start(ctx, "t9", "submitted"))
    ctx.fleet.robots["rover-01"].stream_open = False


@pytest.mark.parametrize("gateway", [
    {"measured": STILL}, {"measured": {"v_mps": 0.3, "w_radps": 0}, "e_stop": "on"},
    {"measured": {"v_mps": 0.3, "w_radps": 0}, "link": {"state": "lost", "age_s": 9}}])
async def test_the_lead_frees_a_right_of_a_robot_that_cannot_move(gateway):
    ctx = mission("t1", "t2", "t8")
    await held_by_rover(ctx)
    robot = ctx.fleet.robots["rover-01"]
    robot.gateway = pages.check(build.gateway("rover-01", latched=True, cause="physical_stop", **gateway))
    robot.still_mono = ctx.clock.mono() - 5 if gateway["measured"] == STILL else None
    await leases.on_release(ctx, "motion", ACT)
    assert ctx.state.held("motion") is None
    assert (ctx.rows[-1]["event"], ctx.rows[-1]["operator_name"]) == ("released", "Sam")


@pytest.mark.parametrize("over, still_for", [({}, 5), ({"latched": True, "cause": "robot_stop"}, 0.2)])
async def test_a_right_of_a_robot_that_may_still_move_is_not_freed(over, still_for):
    ctx = mission("t1", "t2", "t8")
    await held_by_rover(ctx)
    robot = ctx.fleet.robots["rover-01"]
    robot.gateway, robot.still_mono = build.gateway("rover-01", measured=STILL, **over), ctx.clock.mono() - still_for
    with pytest.raises(Refused) as refused:
        await leases.on_release(ctx, "motion", ACT)
    assert refused.value.refusal == "not_safe_to_free"
    assert ctx.state.held("motion")


async def test_a_right_of_a_flying_drone_is_never_freed():
    ctx = mission("t1", "t2")
    await leases.give(ctx, start(ctx, "t3"))
    gateway = ctx.fleet.robots["drone-01"].gateway
    gateway |= {"latched": True, "cause": "robot_stop"}
    gateway["drone"]["landed_state"] = "in_air"
    with pytest.raises(Refused) as refused:
        await leases.on_release(ctx, "motion", ACT)
    assert refused.value.refusal == "drone_in_air"
    gateway["drone"]["landed_state"] = "on_ground"
    await leases.on_release(ctx, "motion", ACT)
    assert ctx.state.held("motion") is None


async def test_the_deck_is_freed_only_when_the_mule_rests_too():
    ctx = mission("t1", "t2", "t8")
    await held_by_rover(ctx)
    ctx.fleet.robots["mule-01"].still_mono = None
    with pytest.raises(Refused) as refused:
        await leases.on_release(ctx, "mule_deck", ACT)
    assert refused.value.refusal == "not_safe_to_free"
    ctx.fleet.robots["mule-01"].still_mono = ctx.clock.mono() - 2
    await leases.on_release(ctx, "mule_deck", ACT)
    assert ctx.state.held("mule_deck") is None
    with pytest.raises(Refused) as refused:
        await leases.on_release(ctx, "mule_deck", ACT)
    assert refused.value.refusal == "wrong_state"


# ---- the Composer

ASK = {"robot_id": "mule-01"}


async def test_the_composer_gets_no_right_while_a_mission_is_open():
    ctx = mission("t1")
    with pytest.raises(Refused) as refused:
        await leases.on_composer_ask(ctx, ASK)
    assert refused.value.refusal == "mission_running"
    ctx.state.tasks["t2"].state = "running"
    with pytest.raises(Refused) as refused:
        await leases.on_composer_ask(ctx, ASK)
    assert refused.value.refusal == "person_on_floor"


async def test_the_composer_waits_until_the_last_right_of_an_ended_mission_has_run_out():
    ctx = mission("t1", "t2")
    await leases.give(ctx, start(ctx, "t3"))
    ctx.state.state, ctx.state.ended_at = "ended", ctx.clock.now()
    ctx.clock.set(2.9)
    with pytest.raises(Refused) as refused:
        await leases.on_composer_ask(ctx, ASK)
    assert refused.value.refusal == "mission_running"
    ctx.clock.set(3)
    assert (await leases.on_composer_ask(ctx, ASK))["grant_id"] == "motion-2"


async def test_the_right_of_the_composer_runs_out_after_three_seconds():
    ctx = build.make_ctx(MissionView())
    page = pages.check(await leases.on_composer_ask(ctx, ASK))
    assert (page["grant_id"], page["holder"]) == ("motion-1", "composer:calibration:mule-01")
    with pytest.raises(Refused) as refused:
        await leases.on_composer_ask(ctx, {"robot_id": "rover-01"})
    assert refused.value.refusal == "calibration_running"

    ctx.clock.set(2)
    renewed = await leases.on_composer_renew(ctx, "motion-1")
    assert renewed["expires_mono_s"] == ctx.clock.mono() + 3
    ctx.clock.set(4.9)
    leases.drop_run_out(ctx)
    assert ctx.mem.composer_grant
    ctx.clock.set(5)
    with pytest.raises(NotFound):
        await leases.on_composer_renew(ctx, "motion-1")
    assert (await leases.on_composer_ask(ctx, {"robot_id": "rover-01"}))["grant_id"] == "motion-2"


async def test_after_a_restart_no_id_comes_again(tmp_path, monkeypatch):
    """An agent remembers the ids it has seen, and the rights of the Composer stand in no log."""
    (tmp_path / "m11").mkdir()
    rights, cancels, answers = set(), set(), set()
    for started_at in (1798113600.4, 1798113700.9):  # two runs of the Executive
        monkeypatch.setattr(ids, "time", SimpleNamespace(time=lambda at=started_at: at))
        ctx = build.make_ctx(MissionView(), ids=ids.RealIds(tmp_path))
        for _ in range(2):
            rights.add(pages.check(await leases.on_composer_ask(ctx, ASK))["grant_id"])
            ctx.mem.composer_grant = None
        for attempt_id in ("m12.r1.t1.a1", "m12.r1.t2.a1"):
            cancels.add(suspend.cancel_page(ctx, attempt_id, "The mission ends.")["cancel_id"])
            answer = build.example("executive", "answer--lead-allows-one-try") | {"answer_id": ctx.ids.short("ans")}
            answers.add(pages.check(answer)["answer_id"])
    assert (len(rights), len(cancels), len(answers)) == (4, 4, 4)


async def test_the_composer_gives_its_right_back():
    ctx = build.make_ctx(MissionView())
    await leases.on_composer_ask(ctx, ASK)
    ctx.agents.break_("mule-01")
    await leases.on_composer_back(ctx, "motion-1")
    assert ctx.mem.composer_grant  # the robot did not hear it and may still move
    ctx.agents.fix("mule-01")
    await leases.on_composer_back(ctx, "motion-1")
    assert ctx.mem.composer_grant is None
    assert ctx.rows == []
