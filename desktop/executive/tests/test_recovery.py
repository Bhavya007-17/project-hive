"""What follows from each reason code, with and without budget."""

import sys
from dataclasses import replace
from pathlib import Path

import pytest
from hive_common import pages

from hive_exec import recovery
from hive_exec.testing import build

sys.path.append(str(Path(__file__).parent))  # pytest's import mode "importlib" does not add it
from test_fold import script_rows
from test_repair import at_plan, failed_state

CODES = pages.values("executive:reason_code")
ENDS = "Write a message, or press End."


def decide(state, task_id, *, other_robot=False):
    rec = state.tasks[task_id]
    return recovery.decide(state, rec, state.attempts.get(rec.attempt_id or ""), other_robot)


@pytest.mark.parametrize("reason", CODES)
def test_every_code_has_a_class_and_an_action(reason):
    entry = recovery.classify(reason)
    assert entry["class"] == pages.entry("executive:reason_code", reason)["class"]
    assert entry["action"] in ("look", "replan", "reorder", "ask", "end", "suspend")


def test_an_unknown_code_asks_the_lead():
    entry = recovery.classify("GREMLINS")
    assert (entry["class"], entry["action"]) == ("hive_fault", "ask")
    out = decide(failed_state("t12", "GREMLINS"), "t12")
    assert (out.reason, out.klass, out.action, out.envelope_class) == ("GREMLINS", "hive_fault", "ask", None)
    assert out.words.endswith(ENDS)


@pytest.mark.parametrize("reason", CODES)
@pytest.mark.parametrize("task_id", ["t1", "t3", "t4", "t12", "t13", "t14", "t15", "t16", "t18", "t19"])
def test_every_outcome_can_be_written_as_a_row(reason, task_id):
    for left in (0, 1):
        state = failed_state(task_id, reason)
        state.budgets = dict.fromkeys(state.budgets, left)
        for other in (True, False):
            out = decide(state, task_id, other_robot=other)
            page = build.row(1, "recovery", words=out.words, task_id=task_id, reason=reason, decided_by="code", **{"class": out.klass})
            pages.check(page, "hive.log_event/v1")
            assert out.words.endswith(ENDS) == (out.action == "ask"), out.words
            assert (out.envelope_class is None) or left  # without budget no class is named


@pytest.mark.parametrize(("task_id", "reason", "action", "klass", "margin"), [
    ("t14", "OBJECT_LOST", "replan", "repeat_after_look", "M-budget-look-repeat"),
    ("t3", "BATTERY_LOW", "look", "repeat_after_look", "M-budget-look-repeat"),
    ("t12", "PATH_BLOCKED", "replan", "repeat_after_look", "M-budget-look-repeat"),
    ("t15", "TIMEOUT", "look", "extra_look", "M-budget-look-again"),
    ("t15", "HANDOFF_BROKEN", "look", "extra_look", "M-budget-look-again"),
    ("t18", "PROOF_FAILED", "look", "extra_look", "M-budget-look-again"),
    ("t12", "busy", "reorder", "reorder", "M-budget-reorder")])
def test_with_budget_code_goes_on_and_without_it_asks(task_id, reason, action, klass, margin):
    state = failed_state(task_id, reason)
    out = decide(state, task_id)
    assert (out.action, out.envelope_class) == (action, klass)
    state.budgets[margin] = 0
    out = decide(state, task_id)
    assert (out.action, out.envelope_class) == ("ask", None)
    assert out.words.endswith(ENDS)


EMPTY = "mule-01/deck is empty in the newest look of drone-01 (color)."


@pytest.mark.parametrize(("on", "in_zone", "color", "action"), [
    (("unproven", EMPTY), "unproven", "proved", "replan"),
    (("failed", "box_17 is on box_3, not on mule-01/deck."), "unproven", "proved", "replan"),
    (("proved", ""), "unproven", "proved", "replan"),  # the mule stands outside the square
    (("proved", ""), "failed", "proved", "replan"),
    (("proved", ""), "proved", "unproven", "ask"),
    (("unproven", "No robot has seen box_17 on mule-01/deck since then."), "unproven", "unproven", "ask"),
    (("unproven", "The look is too old."), "proved", "proved", "ask")])
def test_the_last_look_goes_to_the_planner_when_it_shows_something_else_and_to_the_lead_when_it_shows_nothing(on, in_zone, color, action):
    state = failed_state("t18", "PROOF_FAILED")
    verdicts = {"on": on, "in_zone": (in_zone, "Not seen."), "color": (color, "Not seen.")}
    checks = [{"check": {"pred": pred}, "verdict": verdict, "words": words, "anchor_at": 5.0} for pred, (verdict, words) in verdicts.items()]
    state.tasks["t18"].proof = {"attempt_id": state.tasks["t18"].attempt_id, "verdict": "unproven", "checks": checks}
    assert decide(state, "t18").action == "look"  # one more look comes first
    state.budgets["M-budget-look-again"] = 0
    assert (decide(state, "t18").action, decide(state, "t18").klass) == (action, "unknown_outcome")


def test_the_words_of_the_script():
    for name, task_id in (("grip-fails", "t14"), ("battery-low", "t3"), ("box-not-on-deck", "t15")):
        state, _ = at_plan(name)
        rows, _ = script_rows(name)
        row = next(r for r in rows if r["event"] == "recovery" and r["task_id"] == task_id)
        out = decide(state, task_id)
        assert (out.words, out.reason, out.klass) == (row["words"], row["reason"], row["class"])


def test_a_floor_that_does_not_fit_says_what_is_wrong():
    state = failed_state("t3", "PRECONDITION_MISSING")
    state.arena = build.example("executive", "arena_report--boxes-too-close")
    out = decide(state, "t3")
    assert (out.action, out.envelope_class) == ("replan", None)
    assert next(r["words"] for r in state.arena["rules"] if r["verdict"] != "proved") in out.words
    state.tasks["t3"].reason = "BATTERY_LOW"  # what the picture says about the floor does not hide another failure
    assert decide(state, "t3").envelope_class == "repeat_after_look"


def test_no_red_box_ends_the_mission():
    out = decide(failed_state("t3", "OBJECT_NOT_FOUND"), "t3")
    assert (out.action, out.words) == ("end", "No red box after two rounds. The drone lands, then the mission ends.")
    assert decide(failed_state("t12", "OBJECT_NOT_FOUND"), "t12").action == "replan"  # the drive did not search


def test_another_robot_takes_over_or_the_lead_is_asked():
    state = failed_state("t13", "SKILL_PAUSED")
    assert decide(state, "t13", other_robot=True).action == "replan"
    out = decide(state, "t13")
    assert out.action == "ask"
    assert out.words == f"The mule may not dock any more. No other robot can take its place. {ENDS}"


@pytest.mark.parametrize("reason", ["SAFETY_STOP", "MANUAL_OVERRIDE", "NO_SAFE_STATE", "LINK_LOST", "MODEL_OUTAGE", "MOTOR_FAULT", "RECORD_FAILED",
                                    "package_mismatch", "stale_session", "ATTEMPT_UNKNOWN"])
def test_what_suspends(reason):
    assert decide(failed_state("t12", reason), "t12").action == "suspend"


@pytest.mark.parametrize("reason", ["PLANNER_FAILED", "CONTEXT_TOO_BIG"])
def test_a_planner_that_failed_asks(reason):
    assert decide(failed_state("t12", reason), "t12").action == "ask"


def test_a_robot_that_was_stuck_twice_asks():
    state = failed_state("t12", "PATH_BLOCKED")
    attempt = state.attempts[state.tasks["t12"].attempt_id]
    attempt.state, attempt.reason, attempt.cancel_reason = "canceled", None, "PATH_BLOCKED"
    assert decide(state, "t12").action == "ask"


def test_the_same_failure_after_the_repeat_asks():
    state = failed_state("t14", "OBJECT_LOST")
    first = state.attempts[state.tasks["t14"].attempt_id]
    second = replace(first, attempt_id="m12.r2.t14.a1", plan_version=2)
    state.attempts[second.attempt_id], state.tasks["t14"].attempt_id = second, second.attempt_id
    assert state.budgets["M-budget-look-repeat"] > 0
    assert decide(state, "t14").action == "ask"
    state.tasks["t14"].reason = second.reason = "PATH_BLOCKED"
    assert decide(state, "t14").action == "replan"  # another reason is a new failure


def test_no_more_looks_after_the_rover_pointed():
    state = failed_state("t4", "PROOF_FAILED")
    state.tasks["t7"].state, state.tasks["t7"].reason = "failed", "PROOF_FAILED"
    assert decide(state, "t7").action == "ask"


def test_the_box_is_nowhere_after_the_look_at_the_deck():
    state = failed_state("t21", "PROOF_FAILED", "box-not-on-deck")
    out = decide(state, "t21")
    assert (out.action, out.klass) == ("ask", "unknown_outcome")
    assert out.words.startswith("The rover let go of box_17, but neither the rover nor the drone sees it on the deck.")


def test_a_long_sentence_keeps_the_question():
    words = recovery.question("Something long. " * 40)
    assert len(words) <= 300 and words.endswith(ENDS)
    assert words.removesuffix(ENDS).replace("Something long. ", "") == ""  # whole sentences only
    assert recovery.question("x" * 400).endswith(f"x... {ENDS}") and len(recovery.question("x" * 400)) <= 300
    assert recovery.question("One.", "Two.") == f"One. Two. {ENDS}"


def test_a_confirming_look_that_did_not_run_is_not_called_unsure():
    state = failed_state("t4", "PROOF_FAILED")
    state.tasks["t7"].state, state.tasks["t7"].reason = "failed", "busy"
    out = decide(state, "t7")
    assert (out.action, out.envelope_class) == ("reorder", "reorder")  # the drone was busy: nobody looked at anything yet
    state.tasks["t7"].reason = "BATTERY_LOW"
    assert "looked at both" not in decide(state, "t7").words
