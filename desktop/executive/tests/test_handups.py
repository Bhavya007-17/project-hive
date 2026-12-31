"""The question of an agent: who answers it, one test for each kind of question, and the look by another robot."""

import sys
from pathlib import Path

import pytest
from hive_common import pages
from hive_common.model_types import ModelAnswer

from hive_exec import compile, dispatch, fold, handups
from hive_exec.errors import Refused, WorldDown
from hive_exec.events import HandUpModelDone
from hive_exec.testing import build

sys.path.append(str(Path(__file__).parent))  # pytest's import mode "importlib" does not add it
from test_cards import ZONES
from test_fold import BUDGETS, script_rows
from test_persons import later, make

DRIVE, PICK, PLACE = "m12.r1.t12.a1", "m12.r1.t14.a1", "m12.r1.t15.a1"
KINDS = [entry for entry in pages.values("executive:question_kind")]
KNOWN = [{"name": name, "source": "declared" if name.startswith("home_base") else "observed"} for name in sorted(ZONES)]


def fact(subject, prop="", value="", relation="", at=0.0, state="observed", by="drone-01", confidence=0.95):
    return {"subject": subject, "property": prop, "relation": relation, "value": value, "state": state, "confidence": confidence,
            "captured_at": at, "age_s": 0.0, "seen_by": [by], "observation_ids": ["o8860"], "derived_by": ""}


def world(ctx, *facts):
    """Shared perception believes these facts and nothing else."""
    def query(request):
        if request["question"] == "get_zone":
            return {"zones": KNOWN}
        if request["question"] != "find_object" or not request["name"]:
            return {}
        thing = {"name": request["name"], "object_class": "box", "beliefs": [f for f in facts if f["subject"] == request["name"]]}
        return {"objects": [thing], "find_status": "found"}

    ctx.world.answers["query"] = query


def asking(attempt_id, question, about=("box_17",), irreversible=True, kind="unsure"):
    """The good mission in which this attempt holds the right to move and then asks."""
    rows, _ = script_rows("good")
    at = max(i for i, r in enumerate(rows) if r["event"] == "grant" and r["message"]["holder"] == attempt_id and r["message"]["resource"] == "motion")
    ctx = make(fold.rebuild(rows[:at + 1], BUDGETS), rows[at]["at"] + 5)
    hand_up = {"kind": kind, "question": question, "words": "What now?", "about": list(about), "tried": [], "irreversible_next": irreversible}
    robot_id = ctx.state.attempts[attempt_id].robot_id
    ctx.write("agent_event", "It asks.", robot_id=robot_id, attempt_id=attempt_id,
              message=build.status(attempt_id, "input_required", robot_id=robot_id, at=ctx.clock.now(), hand_up=hand_up))
    assert ctx.state.attempts[attempt_id].hand_up == hand_up
    ctx.state.plan["versions"] |= {"margins_version": ctx.margins.version, "zones_hash": compile.zones_hash(KNOWN)}  # the approval holds
    world(ctx)
    return ctx


def answers(ctx):
    return [call[2] for call in ctx.agents.calls if call[0] == "answer"]


def open_for_the_lead(ctx, attempt_id):
    return ctx.state.attempts[attempt_id].hand_up is not None and f"handup:{attempt_id}" in ctx.mem.waits and not answers(ctx)


def test_every_question_of_the_list_is_covered():
    assert set(KINDS) == {"need_right", *handups._SETTLES, "where_next", "try_again", "judge_picture", "other"}


async def test_need_right_is_answered_with_the_right_itself():
    ctx = asking(PICK, "need_right")
    ctx.state.attempts[PICK].hand_up |= {"kind": "awaiting_grant", "resource": "mule_deck"}
    count = len(ctx.rows)
    await handups.settle(ctx, PICK)
    assert (len(ctx.rows), answers(ctx), ctx.mem.waits) == (count, [], {})


async def test_which_object_is_answered_by_a_fact_that_is_newer_than_the_question():
    ctx = asking(PICK, "which_object", about=("box_17", "box_19"))
    later(ctx, 6)
    now = ctx.clock.now()
    world(ctx, fact("box_17", "color", "red", at=now - 4), fact("box_19", "color", "not_red", at=now - 4))
    await handups.settle(ctx, PICK)
    [answer] = answers(ctx)
    assert (answer["kind"], answer["answered_by"]) == ("clarify", "code")
    assert answer["words"] == "box_17 is the red one. The drone saw it 4 s ago."
    assert answer["observation_ids"] == ["o8860"]
    row = ctx.rows[-1]
    assert (row["event"], row["decided_by"], row["message"]) == ("answered", "code", answer)
    assert ctx.state.attempts[PICK].hand_up is None


async def test_result_not_seen_is_answered_by_where_the_box_is():
    ctx = asking(PLACE, "result_not_seen")
    later(ctx, 3)
    world(ctx, fact("box_17", "color", "red", at=ctx.clock.now()), fact("box_17", relation="on", value="mule-01/deck", at=ctx.clock.now() - 1))
    await handups.settle(ctx, PLACE)
    [answer] = answers(ctx)
    assert answer["words"] == "box_17 is on mule-01/deck. The drone saw it 1 s ago."


@pytest.mark.parametrize("question", ["facts_disagree", "fact_too_weak", "cannot_see_it"])
async def test_one_sure_fact_settles_it_before_a_step_that_can_be_undone(question):
    ctx = asking(DRIVE, question, irreversible=False)
    world(ctx, fact("box_17", "color", "red", at=ctx.clock.now() - 1))
    await handups.settle(ctx, DRIVE)
    [answer] = answers(ctx)
    assert answer["words"].startswith("box_17 is red.")


async def test_where_next_goes_to_the_model_as_a_job():
    ctx = asking(DRIVE, "where_next", irreversible=False)
    ctx.models.answers = [ModelAnswer("answered", data={"kind": "clarify", "words": "Go around the left side."})]
    await handups.settle(ctx, DRIVE)
    assert (answers(ctx), ctx.models.calls) == ([], [])  # the loop does not wait for a model
    done = await ctx.jobs.pop(f"handup:{DRIVE}")
    assert isinstance(done, HandUpModelDone)
    assert (done.attempt_id, done.result) == (DRIVE, "answered")
    page = pages.check(done.answer, "hive.answer/v1")
    assert (page["answered_by"], page["words"]) == ("model", "Go around the left side.")
    [(_, ask)] = ctx.models.calls
    assert ask.job == "planner"
    assert all(isinstance(message["content"], str) for message in ask.messages)  # sentences, never a picture
    assert "What now?" in ask.messages[-1]["content"]


async def test_a_model_that_stays_silent_ends_the_job_after_its_one_repeat():
    ctx = asking(DRIVE, "where_next", irreversible=False)
    ctx.models.answers = [ModelAnswer("quiet", reason="No answer in 30 s.")] * 2
    await handups.settle(ctx, DRIVE)
    assert await ctx.jobs.pop(f"handup:{DRIVE}") == HandUpModelDone(DRIVE, "quiet")
    assert len(ctx.models.calls) == 2


async def test_a_silent_model_may_still_answer_the_repeat():
    ctx = build.make_ctx()
    ctx.models.answers = [ModelAnswer("quiet"), ModelAnswer("answered", data={"kind": "clarify", "words": "Go left."})]
    assert (await handups.by_model(ctx.models, "", {"kind": "unsure", "words": "Where next?"}))[0] == "answered"


@pytest.mark.parametrize("answer", [
    ModelAnswer("unreadable", text="hm"), ModelAnswer("refused"), ModelAnswer("answered", data={"kind": "ask_the_lead", "words": "I cannot tell."}),
    ModelAnswer("answered", data={"kind": "retry", "words": "Again."}), ModelAnswer("answered", data={"kind": "clarify", "words": " "}),
    ModelAnswer("answered", data=None)])
async def test_a_model_that_cannot_tell_passes_the_question_on(answer):
    ctx = build.make_ctx()
    ctx.models.answers = [answer]
    assert await handups.by_model(ctx.models, "", {"kind": "unsure", "words": "Where next?"}) == ("passed", None)


@pytest.mark.parametrize("question", ["try_again", "judge_picture", "other"])
async def test_these_questions_go_to_the_lead_at_once(question):
    ctx = asking(DRIVE, question, irreversible=False)
    world(ctx, fact("box_17", "color", "red", at=ctx.clock.now()))
    await handups.settle(ctx, DRIVE)
    assert open_for_the_lead(ctx, DRIVE)
    assert (ctx.jobs, ctx.mem.hand_looks) == ({}, {})
    assert not [call for call in ctx.world.calls if call[0] == "call"]


@pytest.mark.parametrize("question", KINDS)
async def test_before_a_grasp_no_model_is_asked(question):
    ctx = asking(PICK, question)
    await handups.settle(ctx, PICK)
    assert (ctx.jobs, ctx.models.calls) == ({}, [])


async def test_the_look_goes_to_the_drone_after_the_right_is_taken_back():
    ctx = asking(PICK, "which_object", about=("box_17", "box_19"))
    left = ctx.state.budgets["M-budget-look-again"]
    await handups.settle(ctx, PICK)
    events = [row["event"] for row in ctx.rows[1:]]
    assert events == ["revoke", "plan_proposed", "plan_approved"]
    assert [call[1] for call in ctx.agents.calls if call[0] == "revoke"] == ["rover-01"]
    plan = pages.check(ctx.rows[2]["message"], "hive.plan/v1")
    looks = [task for task in plan["tasks"] if task["kind"] == "observe" and ctx.state.tasks[task["task_id"]].state == "waiting"]
    assert {task["robot_id"] for task in looks} >= {"drone-01"}
    assert plan["change"]["class"] == "extra_look"
    assert ctx.state.budgets["M-budget-look-again"] == left - 1
    rec = ctx.state.tasks["t14"]
    assert (rec.state, rec.attempt_id) == ("running", PICK)  # the robot that asked keeps its attempt and waits
    assert answers(ctx) == []
    flight = ctx.mem.hand_looks[PICK]
    assert ctx.state.tasks[flight].task["success"][0]["pred"] == "landed"


async def test_the_search_area_that_the_mapping_lap_made_does_not_void_the_approval():
    ctx = asking(PICK, "which_object", about=("box_17", "box_19"))
    ctx.mem.zones = [zone for zone in KNOWN if zone["name"] != "search_area"]  # before the lap
    ctx.state.plan["versions"]["zones_hash"] = compile.zones_hash(ctx.mem.zones)
    await handups.settle(ctx, PICK)
    assert ctx.state.plan["plan_version"] == 2 and "search_area" in [zone["name"] for zone in ctx.mem.zones]
    assert dispatch.changed_inputs(ctx) == []


async def test_no_look_is_flown_once_a_person_changed_an_input_of_the_plan():
    ctx = asking(PICK, "which_object", about=("box_17", "box_19"))
    mule = ctx.fleet.robots["mule-01"]
    mule.package = mule.package | {"package_hash": "sha256:" + "1" * 64}
    await handups.settle(ctx, PICK)
    assert open_for_the_lead(ctx, PICK) and len(ctx.rows) == 1
    assert ctx.state.plan["plan_version"] == 1 and dispatch.changed_inputs(ctx) == ["a robot package"]


async def looked():
    ctx = asking(PICK, "which_object", about=("box_17", "box_19"))
    await handups.settle(ctx, PICK)
    later(ctx, 60)
    return ctx, ctx.state.tasks[ctx.mem.hand_looks[PICK]]


async def test_nothing_happens_while_the_drone_flies():
    ctx, _ = await looked()
    world(ctx, fact("box_17", "color", "red", at=ctx.clock.now()))
    count = len(ctx.rows)
    await handups.settle(ctx, PICK)
    assert (len(ctx.rows), answers(ctx)) == (count, [])


async def test_after_the_landing_the_new_fact_answers():
    ctx, landing = await looked()
    landing.state = "done"
    world(ctx, fact("box_17", "color", "red", at=ctx.clock.now() - 20))
    await handups.settle(ctx, PICK)
    assert answers(ctx)[0]["words"] == "box_17 is the red one. The drone saw it 20 s ago."
    assert ctx.mem.hand_looks == {}


@pytest.mark.parametrize("state", ["done", "failed"])
async def test_a_look_that_settles_nothing_leaves_it_to_the_lead(state):
    ctx, landing = await looked()
    landing.state = state
    count = len(ctx.rows)
    await handups.settle(ctx, PICK)
    assert open_for_the_lead(ctx, PICK)
    assert len(ctx.rows) == count  # no second look


@pytest.mark.parametrize("why", ["not_allowed", "no_budget", "no_drone"])
async def test_without_a_look_the_lead_is_asked(why):
    ctx = asking(PICK, "which_object")
    if why == "not_allowed":
        ctx.state.allow = ()
    elif why == "no_budget":
        ctx.state.budgets["M-budget-look-again"] = 0
    else:
        del ctx.fleet.robots["drone-01"]
    await handups.settle(ctx, PICK)
    assert open_for_the_lead(ctx, PICK)
    assert ctx.state.held("motion").state == "held"  # nothing was taken from the robot


async def test_a_look_whose_plan_does_not_pass_the_check_is_not_flown():
    ctx = asking(PICK, "which_object")
    known, home = ctx.world.answers["query"], [zone for zone in KNOWN if zone["name"] == "home_base"]
    ctx.state.plan["versions"]["zones_hash"] = compile.zones_hash(home)  # the approval holds, but the slots of the robots are missing
    ctx.world.answers["query"] = lambda request: {"zones": home} if request["question"] == "get_zone" else known(request)
    await handups.settle(ctx, PICK)
    assert open_for_the_lead(ctx, PICK) and len(ctx.rows) == 1
    assert ctx.state.held("motion").state == "held"


async def test_a_silent_world_leaves_the_question_for_the_next_try():
    ctx = asking(PICK, "which_object")
    ctx.world.down = True
    with pytest.raises(WorldDown):
        await handups.settle(ctx, PICK)
    assert (ctx.mem.waits, ctx.mem.hand_looks) == ({}, {})


@pytest.mark.parametrize(("facts", "irreversible", "is_answer"), [
    ([dict(at=-1)], False, True), ([dict(at=-1)], True, False), ([dict(at=1)], True, True), ([dict(at=-3000)], False, False),
    ([dict(at=1, state="contested")], False, False), ([dict(at=1, state="stale")], False, False), ([dict(at=1, state="predicted")], False, False),
    ([dict(at=1, confidence=0.5)], False, False), ([dict(at=1), dict(at=1)], False, False), ([], False, False)])
def test_what_code_accepts_as_the_fact(facts, irreversible, is_answer):
    ctx = asking(PICK, "which_object", irreversible=irreversible)
    attempt = ctx.state.attempts[PICK]
    made = [fact("box_17", "color", "red", **f | {"at": attempt.state_at + f["at"]}) for f in facts]
    answer = handups.by_code(attempt, made, ctx.margins, attempt.state_at + 2)
    assert (answer is not None) == is_answer


def lead(kind, **over):
    return {"schema": "hive.answer/v1", "answer_id": "ans-7", "attempt_id": PICK, "kind": kind, "answered_by": "lead", "operator_name": "Sam"} | over


@pytest.mark.parametrize("answer", [lead("retry", extra_tries=1), lead("retry", extra_tries=3), lead("give_up"), lead("clarify", words="The left one.")])
def test_what_the_lead_may_answer(answer):
    handups.check_lead_answer(asking(PICK, "try_again").state, PICK, pages.check(answer))


@pytest.mark.parametrize("answer", [
    lead("retry"), lead("retry", extra_tries=0), lead("retry", extra_tries=4), lead("clarify"), lead("grant_ref", grant_id="motion-3"),
    lead("give_up", answered_by="model")])
def test_what_the_lead_may_not_answer(answer):
    with pytest.raises(Refused) as refused:
        handups.check_lead_answer(asking(PICK, "try_again").state, PICK, answer)
    assert refused.value.refusal == "wrong_state"


@pytest.mark.parametrize("state", ["nothing asked", "failed", "awaiting_grant", "unknown attempt"])
def test_an_answer_without_a_question_is_refused(state):
    mission = asking(PICK, "try_again").state
    attempt = mission.attempts[PICK]
    if state == "nothing asked":
        attempt.hand_up = None
    elif state != "unknown attempt":
        attempt.hand_up["kind"] = state
    with pytest.raises(Refused) as refused:
        handups.check_lead_answer(mission, "m12.r1.t99.a1" if state == "unknown attempt" else PICK, lead("give_up"))
    assert refused.value.refusal == "wrong_state"


async def test_an_attempt_that_is_being_cancelled_asks_nothing_any_more():
    from hive_exec import dispatch

    ctx = asking(PICK, "try_again")
    await dispatch.cancel_attempt(ctx, PICK, "The mission ends.")
    with pytest.raises(Refused) as refused:
        handups.check_lead_answer(ctx.state, PICK, lead("give_up"))
    assert refused.value.refusal == "wrong_state"
    await handups.settle(ctx, PICK)
    assert (ctx.mem.waits, answers(ctx)) == ({}, [])


async def test_the_call_to_the_model_is_written_down_for_its_attempt():
    ctx = asking(DRIVE, "where_next", irreversible=False)
    ctx.models.answers = [ModelAnswer("answered", data={"kind": "clarify", "words": "Go around the left side."})]
    await handups.settle(ctx, DRIVE)
    await ctx.jobs.pop(f"handup:{DRIVE}")
    [(_, ask)] = ctx.models.calls
    assert (ask.calls_file, ask.attempt_id) == (ctx.settings.missions_dir / "m12" / "calls" / "executive.jsonl", DRIVE)
