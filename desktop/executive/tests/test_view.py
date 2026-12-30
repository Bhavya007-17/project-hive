"""What the app gets: always a valid hive.mission_state/v1, with everything it needs to draw the mission after a reload."""

import pytest
from hive_common import pages
from .test_fold import BOUND, BUDGETS, KNOWN, STILL, UNSURE, Mission, finish, script_rows, task

from hive_exec import fold, handups, view
from hive_exec.errors import Refused
from hive_exec.testing import build


def shown(state, with_plan=True):
    page = view.mission_state(state, with_plan=with_plan)
    pages.check(page, "hive.mission_state/v1")
    return page


def test_no_mission():
    assert shown(fold.start(BUDGETS)) == {"schema": "hive.mission_state/v1", "last_event": 0, "grants": []}


@pytest.mark.parametrize("with_plan", [True, False])
def test_every_state_of_the_good_mission_is_a_valid_page(with_plan):
    state = fold.start(BUDGETS)
    for row in script_rows()[0]:
        fold.fold(state, row)
        page = shown(state, with_plan)
        assert {"hand_ups", "budgets_left", "grants"} <= page.keys()
        assert ("plan" in page) == (row["seq"] == 2 or with_plan and row["seq"] > 1)


def test_a_new_mission_shows_no_tasks_and_no_plan():
    page = shown(Mission().state)
    assert (page["state"], page["hand_ups"]) == ("planning", [])
    assert not {"tasks", "plan", "suspend_cause", "ask", "end"} & page.keys()
    assert page["budgets_left"] == [{"margin": "M-budget-look-again", "left": 1}, {"margin": "M-budget-look-repeat", "left": 2}]


def test_a_plan_that_waits_is_shown_and_gone_after_a_rejection():
    m = Mission()
    plan = m.propose(task("t1")).proposed
    page = shown(m.state)
    assert (page["plan"], page["tasks"], m.state.tasks) == (plan, [{"task_id": "t1", "state": "waiting"}], {})
    m.decide("reject")
    assert not {"plan", "tasks"} & view.mission_state(m.state, with_plan=True).keys()
    page = shown(m.row("ending"))
    assert page["state"] == "ending"
    assert not {"plan", "tasks"} & page.keys()


def test_a_changed_plan_shows_the_merged_list_until_it_is_rejected():
    m = Mission(task("t1", BOUND), task("t2"))
    finish(m, "t1", "unproven")
    m.propose(task("t3"))
    page = shown(m.state)
    assert [t["task_id"] for t in page["tasks"]] == ["t1", "t3"]
    assert page["plan"]["plan_version"] == 2
    assert m.tasks() == {"t1": "failed", "t2": "waiting"}
    assert not m.state.tasks["t1"].recovered
    m.decide("reject")
    page = shown(m.state)
    assert [t["task_id"] for t in page["tasks"]] == ["t1", "t2"]
    assert page["plan"]["plan_version"] == 1


def test_the_short_answer_leaves_out_what_is_big():
    m = Mission(task("t1", BOUND))
    m.row("arena_checked", message=build.example("executive", "arena_report--fine-on-map"))
    finish(m, "t1", "failed")
    full, short = shown(m.state), shown(m.state, with_plan=False)
    assert full["tasks"][0].pop("proof")["verdict"] == "failed"
    assert full.pop("arena")["verdict"] == "proved"
    assert full.pop("plan")["plan_version"] == 1
    assert full == short


def test_the_agents_proof_is_shown_when_the_executive_has_none():
    m = Mission(task("t1"))
    m.proof(m.send("t1", "submitted", "working"), (STILL, "proved"))
    assert shown(m.state)["tasks"][0]["proof"]["checks"][0]["check"] == STILL


def test_a_person_step_shows_no_attempt():
    m = Mission(task("t1", KNOWN, kind="person"))
    m.row("person_step", task_id="t1")
    m.proof("m12.r1.t1.a1", (KNOWN, "proved"))
    line = shown(m.state, with_plan=False)["tasks"][0]
    assert line == {"task_id": "t1", "state": "done"}


def test_only_questions_for_the_lead_are_hand_ups():
    m = Mission(task("t1"))
    attempt_id = m.send("t1", "submitted")
    m.status(attempt_id, "input_required", hand_up=build.example("executive", "hand_up--waits-for-deck"))
    assert shown(m.state)["hand_ups"] == []
    m.status(attempt_id, "input_required", "UNRESOLVED_UNCERTAINTY", hand_up=UNSURE)
    assert shown(m.state)["hand_ups"] == [{"attempt_id": attempt_id, "robot_id": "rover-01", "hand_up": UNSURE}]
    m.row("answered", decided_by="lead", message=build.example("executive", "answer--lead-allows-one-try") | {"attempt_id": attempt_id})
    assert shown(m.state)["hand_ups"] == []


@pytest.mark.parametrize("canceled", [False, True])
@pytest.mark.parametrize("kind", pages.values("executive:hand_up_kind"))
def test_a_question_is_shown_exactly_while_the_lead_can_answer_it(kind, canceled):
    m = Mission(task("t1"))
    attempt_id = m.send("t1", "submitted")
    m.status(attempt_id, "input_required", "UNRESOLVED_UNCERTAINTY", hand_up=UNSURE | {"kind": kind})
    if canceled:
        cancel = {"schema": "hive.cancel/v1", "cancel_id": "can-1", "attempt_id": attempt_id, "words": "Stop."}
        m.row("cancel_intent", message=cancel, attempt_id=attempt_id, task_id="t1", robot_id="rover-01")
    try:
        handups.check_lead_answer(m.state, attempt_id, {"kind": "give_up", "answered_by": "lead"})
        open_ = [attempt_id]
    except Refused:
        open_ = []
    assert [h["attempt_id"] for h in shown(m.state)["hand_ups"]] == open_
    assert bool(open_) == (kind in ("retriable", "unsure") and not canceled)


def test_a_mission_that_ended_asks_nothing():
    m = Mission(task("t1"))
    m.status(m.send("t1", "submitted"), "input_required", "UNRESOLVED_UNCERTAINTY", hand_up=UNSURE)
    m.row("ending")
    m.row("ended", end_reason="ended_by_lead", points=build.example("executive", "log_event--ended")["points"])
    assert shown(m.state)["hand_ups"] == []


def test_suspended_shows_cause_robot_and_unknown_attempts():
    m = Mission(task("t1"))
    m.send("t1", "submitted", "working")
    m.row("suspended", cause="agent_down", robot_id="rover-01")
    page = shown(m.state)
    assert (page["suspend_cause"], page["suspend_robot_id"]) == ("agent_down", "rover-01")
    assert page["tasks"][0]["attempt_state"] == "unknown"
    m.row("resume_requested", operator_name="Sam")
    assert not {"suspend_cause", "suspend_robot_id"} & shown(m.state).keys()


def test_grants_stay_until_they_are_back():
    m = Mission(task("t1"))
    page = {"schema": "hive.grant/v1", "grant_id": "motion-1", "resource": "motion", "robot_id": "rover-01", "holder": m.send("t1"), "expires_mono_s": 903.0}
    m.row("grant", grant_id="motion-1", message=page)
    assert shown(m.state)["grants"] == [page]
    m.row("revoke", grant_id="motion-1")
    assert shown(m.state)["grants"] == [page]
    m.row("released", grant_id="motion-1")
    assert shown(m.state)["grants"] == []


def test_question():
    question = build.example("executive", "question--which-box")
    m = Mission()
    assert shown(m.row("question_asked", message=question))["question"] == question
    assert "question" not in shown(m.row("question_answered", message=build.example("executive", "question_answer--red")))


def test_summary_of_a_running_and_an_ended_mission():
    rows, _ = script_rows()
    running, ended = view.summary(rows[:-1]), view.summary(rows)
    for page in (running, ended):
        pages.check(page, "hive.mission_summary/v1")
    assert running == {"schema": "hive.mission_summary/v1", "mission_id": "m12", "words": "Bring the red box to home base.", "started_at": rows[0]["at"]}
    assert ended == running | {"ended_at": rows[-1]["at"], "end_reason": "done"}
