"""The fold: one test for each kind of row, and the whole mission script folded row by row.

The other test files of the log import `script_rows`, `Mission` and `task` from here.
"""

import copy
import json
from functools import lru_cache

import pytest
from hive_common import pages

from hive_exec import fold, view
from hive_exec.testing import build

BUDGETS = {"M-budget-look-again": 1, "M-budget-look-repeat": 2, "M-budget-reorder": 3}


# The mission script as log rows. contracts/mission shows a row of its own only where no other line shows the same thing,
# so the rows in between are made here from the goals, statuses, proofs and rights that the script does show.


class _Script:
    def __init__(self):
        self.rows, self.states, self.holders, self.in_case = [], [], {}, False

    def add(self, m, event, **fields):
        self.rows.append(build.row(len(self.rows) + 1, event, at=1798113600.0 + m["t"], **fields))

    def read(self, m):
        body, page, way = m.get("body") or {}, m.get("schema"), m["carrier"]
        to_agent = m["from"].startswith("executive")
        if page == "hive.log_event/v1" and way == "GET /api/exec/events":
            assert body["seq"] == len(self.rows) + 1, f"the row {body['event']} {body['seq']} stands at place {len(self.rows) + 1}"
            self.rows.append(body)
        elif page == "hive.mission_state/v1" and body["last_event"]:
            if body["state"] == "awaiting_approval" and body["plan"]["plan_version"] == 1:
                self.add(m, "plan_proposed", message=body["plan"])
            self.states.append(body)
        elif page == "hive.approval/v1" and not self.in_case:
            self.add(m, "plan_approved", message=body, operator_name=body["operator_name"])
        elif page == "hive.gateway_answer/v1" and way.endswith("/rearm") and not self.in_case:
            robot_id = way.split("/")[3]
            if self.rows[-1]["event"] == "person_step" and robot_id == "drone-01":
                self.add(m, "stop_seen", robot_id=robot_id, cause="physical_stop")
            self.add(m, "rearm_seen", robot_id=robot_id, operator_name="Sam")
        elif way.startswith("POST /api/exec/mission/steps/") and page == "hive.operator_act/v1" and self.in_case:
            self.add(m, "person_step", task_id=way.split("/")[5], operator_name=body["operator_name"])
        elif page == "hive.goal/v1":
            self.add(m, "dispatch_intent", message=body)
        elif page == "hive.status/v1":
            self.add(m, "agent_event" if way == "GET /v1/events" else "dispatch_receipt", message=body)
        elif page == "hive.proof/v1" and way == "GET /v1/events":
            self.add(m, "proof", message=body)
        elif page == "hive.grant/v1" and to_agent and self.holders.get(body["grant_id"]) != body["holder"]:
            self.holders[body["grant_id"]] = body["holder"]
            self.add(m, "grant", message=body, grant_id=body["grant_id"])
        elif way.startswith("POST /v1/grants/") and way.endswith("/revoke") and to_agent:
            self.add(m, "revoke", grant_id=way.split("/")[3])
        elif page == "hive.cancel/v1":
            self.add(m, "cancel_intent", message=body)


def _cases():
    return json.loads((pages.FOLDER / "mission" / "cases.json").read_text("utf-8"))


CASES = [case["id"] for case in _cases()]


@lru_cache
def _script(name):
    script = _Script()
    case = next((c for c in _cases() if c["id"] == name), None)
    for line in (pages.FOLDER / "mission" / "mission.jsonl").read_text("utf-8").splitlines():
        if case is None or json.loads(line)["n"] <= case["after"]:
            script.read(json.loads(line))
    script.in_case = True
    for line in case["lines"] if case else []:
        script.read(line)
    return script.rows, script.states


def script_rows(name="good"):
    """The log rows and the state answers of the good mission or of one case."""
    return copy.deepcopy(_script(name))


def assert_shows(state, line):
    """The state shows everything that a state line of the script names."""
    mine = view.mission_state(state, with_plan=True)
    pages.check(mine, "hive.mission_state/v1")
    for field in ("last_event", "mission_id", "state", "suspend_cause", "suspend_robot_id", "hand_ups", "end", "question"):
        assert mine.get(field) == line.get(field), field
    want = [dict(task) for task in line.get("tasks", [])]
    got = [{k: v for k, v in task.items() if k != "proof"} for task in mine.get("tasks", [])]
    for ours, theirs in zip(got, want, strict=False):
        if "reason" not in theirs:  # the script leaves out the reason of some failed tasks
            assert "reason" not in ours or ours["state"] == "failed", ours
            ours.pop("reason", None)
    assert got == want
    no_end = [{k: v for k, v in grant.items() if k != "expires_mono_s"} for grant in line["grants"]]  # a renewal is no row
    assert [{k: v for k, v in grant.items() if k != "expires_mono_s"} for grant in mine["grants"]] == no_end
    left = {b["margin"]: b["left"] for b in mine["budgets_left"]}
    assert {b["margin"]: b["left"] for b in line["budgets_left"]}.items() <= left.items()
    assert ("ask" in mine) == ("ask" in line)
    if "ask" in line:
        assert mine["ask"] | {"words": ""} == line["ask"] | {"words": ""}
    if "plan" in line:
        assert mine["plan"] == line["plan"]


@pytest.mark.parametrize("name", ["good", *CASES])
def test_script(name):
    rows, states = script_rows(name)
    state = fold.start(BUDGETS)
    at = {line["last_event"]: line for line in states}
    for row in rows:
        pages.check(row, "hive.log_event/v1")
        fold.fold(state, row)
        if line := at.pop(row["seq"], None):
            assert_shows(state, line)
    assert not at
    assert fold.rebuild(rows, BUDGETS) == state


def test_good_mission_has_the_full_log():
    rows, _ = script_rows()
    assert len(rows) == 117
    assert [r["event"] for r in rows[101:]] == [
        "dispatch_intent", "dispatch_receipt", "grant", "agent_event", "agent_event", "released", "proof",
        "dispatch_intent", "dispatch_receipt", "grant", "agent_event", "proof", "agent_event", "released", "ending", "ended"]
    state = fold.rebuild(rows, BUDGETS)
    assert state.target == "box_17"
    assert state.ending_reason == "done"
    assert state.grant_count == {"motion": 12, "mule_deck": 1}


# Hand-made missions, one kind of row at a time.


def check(pred, *args, prover="executive", after="move_end", **fresh):
    return {"pred": pred, "args": list(args), "fresh": {"after": after, "max_age": "M-age-relation"} | fresh, "prover": prover}


STILL = check("still", "rover-01", prover="self")
KNOWN = check("pose_known", "rover-01", "M-sigma-pose", "M-sigma-yaw", after="goal_sent")
BOUND = check("bound", "target", after="hover_start")
LANDED = check("landed", "drone-01", "landing_pad", prover="self")


def task(task_id, *success, kind="task", robot_id="rover-01", **over):
    who = {"person": {"step": "pilot_ready"}} if kind == "person" else {"robot_id": robot_id}
    return {"task_id": task_id, "stage": 1, "kind": kind, "words": f"Task {task_id}."} | who | {"success": list(success) or [STILL]} | over


class Mission:
    """Writes checked rows and folds them, as the engine does."""

    def __init__(self, *tasks, allow=("extra_look", "repeat_after_look", "reorder")):
        self.state, self.rows, self.allow = fold.start(BUDGETS), [], list(allow)
        self.row("mission_created", message={"schema": "hive.mission_request/v1", "request_id": "req-1", "words": "Bring the red box.", "operator_name": "Sam"})
        if tasks:
            self.plan(*tasks)

    def row(self, event, **fields):
        row = build.row(len(self.rows) + 1, event, **fields)
        pages.check(row, "hive.log_event/v1")
        self.rows.append(row)
        fold.fold(self.state, row)
        return self.state

    def propose(self, *tasks, **over):
        version = self.state.plan["plan_version"] + 1 if self.state.plan else 1
        return self.row("plan_proposed", message=build.plan(list(tasks), mission_id="m12", plan_version=version, **over))

    def decide(self, decision="approve", by="Sam", event="plan_approved", **over):
        plan = self.state.proposed
        extra = {"allow": self.allow} if decision == "approve" else {"words": "Search the left side first."}
        return self.row(event, message={"schema": "hive.approval/v1", "plan_version": plan["plan_version"], "digest": plan["digest"],
                                        "decision": decision, "operator_name": by} | extra | over)

    def plan(self, *tasks, by="Sam", **over):
        self.propose(*tasks, **over)
        return self.decide(by=by)

    def send(self, task_id, *states, pre=(), kind="task"):
        """Sends a new attempt and reports the states; returns its id."""
        attempt_id = f"m12.r{self.state.plan['plan_version']}.{task_id}.a{self.state.next_attempt_number(task_id)}"
        robot_id = self.state.tasks[task_id].task["robot_id"]
        goal = build.goal(attempt_id=attempt_id, robot_id=robot_id, kind=kind, pre=list(pre))
        if kind == "observe":
            goal.pop("success")
        self.row("dispatch_intent", message=goal)
        for state in states:
            self.status(attempt_id, state)
        return attempt_id

    def status(self, attempt_id, state, reason=None, **over):
        over |= {"reason": reason} if reason else {}
        if state == "rejected":
            over["words"] = "Not now."
        robot_id = self.state.attempts[attempt_id].robot_id
        event = "dispatch_receipt" if state in ("submitted", "rejected") else "agent_event"
        return self.row(event, message=build.status(attempt_id, state, robot_id=robot_id, **over))

    def proof(self, attempt_id, *verdicts, robot_id="rover-01", **over):
        """verdicts: pairs of a check and its verdict."""
        found = [v for _, v in verdicts]
        verdict = "failed" if "failed" in found else "unproven" if "unproven" in found else "proved"
        seen = [{"observation_id": "o7", "robot_id": robot_id, "sensor": "lidar", "captured_at": 1798113600.0}]
        lines = [{"check": c, "verdict": v, "anchor_at": 1798113600.0, "evidence": seen} | ({} if v == "proved" else {"words": "Not seen."})
                 for c, v in verdicts]
        return self.row("proof", message={"schema": "hive.proof/v1", "attempt_id": attempt_id, "robot_id": robot_id,
                                          "verdict": verdict, "checks": lines} | over)

    def recover(self, task_id, reason="PROOF_FAILED", by="code", klass="unknown_outcome", **over):
        return self.row("recovery", task_id=task_id, reason=reason, decided_by=by, **{"class": klass}, **over)

    def tasks(self):
        return {task_id: rec.state for task_id, rec in self.state.tasks.items()}


UNSURE = build.example("executive", "hand_up--two-boxes")
FAILED = build.example("executive", "hand_up--grasp-failed")


def test_mission_created():
    state = Mission().state
    assert (state.mission_id, state.words, state.state, state.mission_epoch, state.last_event) == ("m12", "Bring the red box.", "planning", 1, 1)
    assert state.request["request_id"] == "req-1"
    assert state.started_at == build.row(1, "stop_seen")["at"]


def test_question_and_answer():
    m = Mission()
    question = build.example("executive", "question--which-box")
    m.row("question_asked", message=question)
    assert (m.state.state, m.state.question, m.state.rounds) == ("clarifying", question, 1)
    answer = build.example("executive", "question_answer--red")
    m.row("question_answered", message=answer)
    assert (m.state.state, m.state.question, m.state.answers) == ("planning", None, [answer])


def message(when):
    return {"schema": "hive.operator_message/v1", "message_id": f"msg-{when}", "words": "Look behind the desk.", "when": when, "operator_name": "Sam"}


def test_message_now_waits_for_the_running_task():
    m = Mission(task("t1"), task("t2"))
    attempt = m.send("t1", "submitted", "working")
    m.row("operator_message", message=message("now"))
    assert m.state.state == "executing"
    m.proof(attempt, (STILL, "proved"))
    m.status(attempt, "completed")
    assert (m.state.state, m.tasks()) == ("planning", {"t1": "done", "t2": "waiting"})
    m.propose(task("t3"))
    assert m.state.messages == []


def test_message_for_the_next_stage_waits_for_the_stage():
    m = Mission(task("t1"), task("t2"), task("t3", stage=2))
    m.row("operator_message", message=message("next_stage"))
    for task_id, state in (("t1", "executing"), ("t2", "planning")):
        attempt = m.send(task_id, "submitted", "working")
        m.proof(attempt, (STILL, "proved"))
        m.status(attempt, "completed")
        assert m.state.state == state
    assert len(m.state.messages) == 1


def test_a_message_while_a_changed_plan_waits_is_read_by_the_next_plan():
    m = Mission(task("t1"))
    m.propose(task("t2"))
    m.row("operator_message", message=message("next_stage"))
    assert len(m.state.messages) == 1
    m.propose(task("t3"))  # the planner has read the words
    assert (m.state.state, m.state.messages) == ("awaiting_approval", [])


def test_a_question_takes_the_place_of_the_plan_that_waited():
    m = Mission()
    m.propose(task("t1"))
    m.row("question_asked", message=build.example("executive", "question--which-box"))
    assert (m.state.state, m.state.proposed) == ("clarifying", None)


def test_stepping_aside_uses_one_change_of_the_order_and_asks_nobody():
    m = Mission(task("t1"))
    m.send("t1", "submitted", "working")
    m.row("recovery", reason="busy", decided_by="envelope", robot_id="mule-01", **{"class": "busy"})
    assert m.state.budgets == {k: v - (k == "M-budget-reorder") for k, v in BUDGETS.items()}
    assert (m.state.state, m.state.ask, m.tasks()) == ("executing", None, {"t1": "running"})
    m.row("recovery", task_id="t1", reason="busy", decided_by="envelope", **{"class": "busy"})  # its plan is counted at "plan_approved"
    assert m.state.budgets["M-budget-reorder"] == BUDGETS["M-budget-reorder"] - 1


def test_message_answers_the_question_of_the_executive():
    m = Mission(task("t1"))
    m.status(m.send("t1", "submitted"), "failed", "GRASP_FAILED", hand_up=FAILED)
    m.recover("t1", "GRASP_FAILED", klass="cannot_here")
    assert m.state.ask
    m.row("operator_message", message=message("next_stage"))
    assert (m.state.state, m.state.ask) == ("planning", None)


def test_message_now_drops_a_plan_that_waits():
    m = Mission()
    m.propose(task("t1"))
    m.row("operator_message", message=message("now"))
    assert (m.state.state, m.state.proposed) == ("planning", None)


def test_plan_proposed_and_approved_by_a_person():
    m = Mission()
    m.propose(task("t1"), task("t2"))
    assert (m.state.state, m.state.back_state, m.state.plan, m.tasks()) == ("awaiting_approval", "planning", None, {})
    m.decide()
    assert (m.state.state, m.state.proposed, m.tasks()) == ("executing", None, {"t1": "waiting", "t2": "waiting"})
    assert m.state.goal_pins == m.state.plan["goal_checks"]
    assert m.state.allow == ("extra_look", "repeat_after_look", "reorder")
    assert m.state.budgets == BUDGETS


@pytest.mark.parametrize(("klass", "margin"), [("extra_look", "M-budget-look-again"), ("other_robot_looks", "M-budget-look-again"),
                                               ("repeat_after_look", "M-budget-look-repeat"), ("reorder", "M-budget-reorder"),
                                               ("next_stage", None)])
def test_approval_by_the_envelope_uses_one_budget(klass, margin):
    m = Mission(task("t1"))
    m.allow = ["reorder"]
    m.plan(task("t2"), by="envelope", change={"class": klass, "words": "A repair."})
    assert m.state.budgets == {k: v - (k == margin) for k, v in BUDGETS.items()}
    assert m.state.allow == ("extra_look", "repeat_after_look", "reorder")  # only a person changes what is allowed


def test_a_repair_by_code_keeps_the_messages_and_the_goal_checks():
    m = Mission(task("t1"), task("t2", stage=2))
    pins = m.state.goal_pins
    m.row("operator_message", message=message("next_stage"))
    m.plan(task("t1"), task("t2", stage=2), by="envelope", change={"class": "reorder", "words": "A repair."}, goal_checks=[BOUND])
    assert (len(m.state.messages), m.state.goal_pins) == (1, pins)
    assert pins != [BOUND]


def test_first_plan_rejected():
    m = Mission()
    m.propose(task("t1"))
    m.decide("reject")
    assert (m.state.state, m.state.proposed) == ("awaiting_approval", None)
    m.row("ending")
    assert (m.state.state, m.state.ending_reason) == ("ending", "plan_rejected")


def test_changed_plan_rejected():
    m = Mission(task("t1"))
    m.propose(task("t2"))
    m.decide("reject")
    assert (m.state.state, m.state.plan["plan_version"], m.tasks()) == ("executing", 1, {"t1": "waiting"})


def test_plan_sent_back():
    m = Mission()
    m.propose(task("t1"))
    m.decide("edit")
    assert (m.state.state, m.state.proposed) == ("planning", None)
    pages.check(m.state.messages[0], "hive.operator_message/v1")
    assert m.state.messages[0]["words"] == "Search the left side first."


def test_arena_checked():
    m = Mission(task("t1"))
    report = build.example("executive", "arena_report--fine-on-map")
    assert m.row("arena_checked", message=report).arena == report


def test_intent_receipt_and_status():
    m = Mission(task("t1"))
    attempt_id = m.send("t1")
    attempt = m.state.attempts[attempt_id]
    assert (attempt_id, attempt.state, attempt.receipt, attempt.plan_version) == ("m12.r1.t1.a1", "submitted", False, 1)
    assert attempt.sent_at == m.rows[-1]["at"]
    assert m.tasks() == {"t1": "running"}
    m.status(attempt_id, "submitted")
    assert attempt.receipt
    m.status(attempt_id, "input_required", "UNRESOLVED_UNCERTAINTY", hand_up=UNSURE)
    assert (attempt.state, attempt.hand_up) == ("input_required", UNSURE)
    m.row("answered", decided_by="lead", message=build.example("executive", "answer--lead-allows-one-try") | {"attempt_id": attempt_id})
    assert (attempt.state, attempt.hand_up) == ("input_required", None)
    m.status(attempt_id, "failed", "GRASP_FAILED", hand_up=FAILED)
    assert (m.tasks(), m.state.tasks["t1"].reason, m.state.tasks["t1"].recovered) == ({"t1": "failed"}, "GRASP_FAILED", False)
    m.status(attempt_id, "working")
    assert attempt.state == "failed"  # the end of an attempt is final


def test_the_start_of_the_work_is_kept_when_the_attempt_ends():
    m = Mission(task("t1"))
    attempt = m.state.attempts[m.send("t1", "submitted")]
    assert attempt.worked_at is None
    m.status(attempt.attempt_id, "working", at=1000.0)
    m.status(attempt.attempt_id, "working", at=1005.0)
    m.status(attempt.attempt_id, "completed", at=1009.0)
    assert (attempt.state, attempt.state_at, attempt.worked_at) == ("completed", 1009.0, 1000.0)


def test_refused_goal_fails_the_task():
    m = Mission(task("t1"))
    m.status(m.send("t1"), "rejected", "busy")
    rec = m.state.tasks["t1"]
    assert (rec.state, rec.reason, m.state.attempts["m12.r1.t1.a1"].state) == ("failed", "busy", "rejected")
    assert not m.state.attempts["m12.r1.t1.a1"].receipt  # the agent did not take the goal


def test_stale_session_gets_one_new_attempt():
    m = Mission(task("t1"))
    m.status(m.send("t1"), "rejected", "stale_session")
    assert (m.tasks(), m.state.tasks["t1"].attempt_id, m.state.live_attempt()) == ({"t1": "waiting"}, None, None)
    second = m.send("t1")
    assert second == "m12.r1.t1.a2"
    m.status(second, "rejected", "stale_session")
    assert (m.tasks(), m.state.tasks["t1"].reason) == ({"t1": "failed"}, "stale_session")


def test_three_kinds_of_proof():
    done = check("on", "target", "mule-01/deck")
    m = Mission(task("t1", STILL, done, pre=[KNOWN]))
    attempt_id = m.send("t1", "submitted", pre=[KNOWN])
    attempt, rec = m.state.attempts[attempt_id], m.state.tasks["t1"]
    m.proof(attempt_id, (KNOWN, "proved"))
    assert (attempt.pre, attempt.agent_proof, rec.proof, rec.state) == ("proved", None, None, "running")
    m.status(attempt_id, "working")
    m.proof(attempt_id, (STILL, "proved"))
    assert (attempt.agent_proof["checks"][0]["check"], rec.proof) == (STILL, None)
    m.status(attempt_id, "completed")
    assert rec.state == "running"  # the Executive's proof is still missing
    m.proof(attempt_id, (check("on", "box_17", "mule-01/deck"), "proved"))
    assert (rec.proof["checks"][0]["check"]["args"][0], rec.state) == ("box_17", "done")


def test_before_check_is_known_by_the_goal_or_by_its_time():
    m = Mission(task("t1"))
    attempt = m.state.attempts[m.send("t1", "submitted", "working", pre=[check("on", "target", "mule-01/deck")])]
    late = build.proof(checks=[{"check": check("on", "box_17", "mule-01/deck")}])
    assert fold.proof_kind(attempt, late) == "before"
    other = build.proof(checks=[{"check": check("empty", "mule-01/deck")}])
    assert fold.proof_kind(attempt, other) == "after"
    attempt.state = "submitted"
    assert fold.proof_kind(attempt, other) == "before"
    assert fold.proof_kind(None, other) == "after"
    attempt.state = "working"
    attempt.goal["pre"] = [check("at", "rover-01", "{pose}")]
    assert fold.proof_kind(attempt, build.proof(checks=[{"check": check("at", "rover-01", "pose_3")}])) == "before"


def test_completed_without_a_proof_is_not_done():
    m = Mission(task("t1"))
    m.send("t1", "submitted", "working", "completed")
    assert (m.tasks(), m.state.tasks["t1"].reason) == ({"t1": "failed"}, "PROOF_FAILED")


def test_the_executive_may_prove_before_the_status_arrives():
    on = check("on", "target", "mule-01/deck")
    m = Mission(task("t1", on))
    attempt_id = m.send("t1", "submitted", "working")
    m.proof(attempt_id, (on, "proved"))
    assert m.tasks() == {"t1": "running"}
    m.status(attempt_id, "completed")
    assert m.tasks() == {"t1": "done"}


def looks():
    return [task("t3", BOUND, robot_id="drone-01")] + [
        task(t, BOUND, kind="observe", robot_id="drone-01", only_if_unproven=of) for t, of in (("t4", "t3"), ("t5", "t4"), ("t7", "t5"))]


def finish(m, task_id, verdict, bound=BOUND):
    attempt_id = m.send(task_id, "submitted", "working", "completed", kind=m.state.tasks[task_id].task["kind"])
    m.proof(attempt_id, (bound, verdict), robot_id="drone-01")


FOUND = check("bound", "target", "box_17", after="hover_start")


def test_planned_look_closes_the_open_check_and_later_looks_are_skipped():
    m = Mission(*looks())
    finish(m, "t3", "unproven")
    assert (m.tasks()["t3"], m.state.tasks["t3"].open_checks) == ("done", [BOUND])
    finish(m, "t4", "proved", FOUND)
    assert m.state.tasks["t3"].open_checks == []
    assert m.tasks() == {"t3": "done", "t4": "done", "t5": "skipped", "t7": "skipped"}
    assert m.state.target == "box_17"


def test_a_chain_of_looks_closes_the_first_check():
    m = Mission(*looks())
    finish(m, "t3", "unproven")
    finish(m, "t4", "unproven")
    assert (m.tasks()["t4"], m.state.tasks["t4"].reason) == ("failed", "PROOF_FAILED")
    finish(m, "t5", "unproven")
    finish(m, "t7", "proved", FOUND)
    assert (m.tasks()["t3"], m.state.tasks["t3"].open_checks, m.tasks()["t7"]) == ("done", [], "done")


def test_all_looks_are_skipped_when_nothing_is_open():
    m = Mission(*looks())
    finish(m, "t3", "proved", FOUND)
    assert m.tasks() == {"t3": "done", "t4": "skipped", "t5": "skipped", "t7": "skipped"}


def test_a_failed_check_fails_the_task_at_once_although_a_look_is_planned():
    m = Mission(*looks())
    finish(m, "t3", "failed")
    assert (m.tasks()["t3"], m.state.tasks["t3"].reason, m.state.tasks["t3"].open_checks) == ("failed", "PROOF_FAILED", [])


def test_unproven_without_a_look_fails():
    m = Mission(task("t1", BOUND))
    finish(m, "t1", "unproven")
    assert m.tasks() == {"t1": "failed"}


def test_an_objection_leaves_the_task_unproven():
    m = Mission(task("t1"))
    attempt_id = m.send("t1", "submitted", "working")
    m.proof(attempt_id, (STILL, "proved"), verdict="unproven",
            objection={"model": "judge", "words": "The gripper is empty.", "observation_ids": ["o7"]})
    m.status(attempt_id, "completed")
    assert m.tasks() == {"t1": "failed"}


def test_a_proof_that_failed_as_a_whole_fails_the_task():
    m = Mission(task("t1"))
    attempt_id = m.send("t1", "submitted", "working")
    m.proof(attempt_id, (STILL, "proved"), verdict="failed")
    m.status(attempt_id, "completed")
    assert (m.tasks(), m.state.tasks["t1"].reason) == ({"t1": "failed"}, "PROOF_FAILED")


def test_a_check_the_agent_left_out_of_its_proof_is_not_proved():
    m = Mission(task("t1", STILL, LANDED))
    attempt_id = m.send("t1", "submitted", "working")
    m.proof(attempt_id, (STILL, "proved"))
    m.status(attempt_id, "completed")
    assert (m.tasks(), m.state.tasks["t1"].reason) == ({"t1": "failed"}, "PROOF_FAILED")


def test_a_check_the_agent_left_out_stays_open_for_the_planned_look():
    m = Mission(task("t1", STILL, LANDED), task("t2", LANDED, kind="observe", only_if_unproven="t1"))
    attempt_id = m.send("t1", "submitted", "working")
    m.proof(attempt_id, (STILL, "proved"))
    m.status(attempt_id, "completed")
    assert (m.tasks(), m.state.tasks["t1"].open_checks) == ({"t1": "done", "t2": "waiting"}, [LANDED])


def test_a_hold_check_of_the_executive_is_waited_for():
    m = Mission(task("t1", hold=[check("on", "target", "mule-01/deck")]))
    attempt_id = m.send("t1", "submitted", "working")
    m.proof(attempt_id, (STILL, "proved"))
    m.status(attempt_id, "completed")
    assert m.tasks() == {"t1": "running"}
    m.proof(attempt_id, (check("on", "box_17", "mule-01/deck"), "proved"))
    assert m.tasks() == {"t1": "done"}


def test_a_report_of_an_older_attempt_does_not_settle_the_task():
    on = check("on", "target", "mule-01/deck")
    m = Mission(task("t1", STILL, on))
    old = m.send("t1", "submitted", "working")
    new = m.send("t1", "submitted", "working")
    m.proof(old, (check("on", "box_17", "mule-01/deck"), "failed"))
    m.status(old, "failed", "GRASP_FAILED", hand_up=FAILED)
    assert (m.tasks(), m.state.tasks["t1"].attempt_id, m.state.tasks["t1"].proof) == ({"t1": "running"}, new, None)


def test_person_step():
    known = check("pose_known", "drone-01", "M-sigma-pose", "M-sigma-yaw", after="person_done")
    m = Mission(task("t1", known, kind="person"))
    rec = m.state.tasks["t1"]
    m.row("person_step", task_id="t1")
    assert (rec.state, rec.shown_at, rec.done_at) == ("running", m.rows[-1]["at"], None)
    for _ in range(2):  # a second click gives a new anchor
        m.row("person_step", task_id="t1", operator_name="Sam")
        assert (rec.state, rec.done_at, rec.done_by) == ("running", m.rows[-1]["at"], "Sam")
    m.proof("m12.r1.t1.a1", (known, "proved"), robot_id="drone-01")
    assert (rec.state, rec.attempt_id) == ("done", "m12.r1.t1.a1")


def test_a_new_plan_does_not_undo_that_the_work_began():
    known = check("pose_known", "drone-01", "M-sigma-pose", "M-sigma-yaw", after="person_done")
    m = Mission(task("t1", known, kind="person"), task("t2"))
    assert not m.state.began
    m.row("person_step", task_id="t1")
    m.plan(task("t2"))
    assert (m.tasks(), m.state.began) == ({"t2": "waiting"}, True)
    sent = Mission(task("t1"))
    sent.send("t1", "submitted")
    assert sent.state.began


def test_a_person_step_is_not_proved_while_the_mission_is_suspended():
    known = check("pose_known", "drone-01", "M-sigma-pose", "M-sigma-yaw", after="person_done")
    m = Mission(task("t1", known, kind="person"))
    m.row("person_step", task_id="t1")
    m.row("suspended", cause="stop_all")
    m.proof("m12.r1.t1.a1", (known, "proved"), robot_id="drone-01")
    assert m.tasks() == {"t1": "interrupted"}


def failed_mission():
    m = Mission(task("t1"), task("t2"))
    m.send("t1", "submitted", "working", "completed")
    return m


@pytest.mark.parametrize("by", ["envelope", "model"])
def test_recovery_without_a_question(by):
    m = failed_mission()
    m.recover("t1", by=by)
    assert (m.state.state, m.state.ask, m.state.tasks["t1"].recovered) == ("executing", None, True)


def test_recovery_asks_the_lead():
    m = failed_mission()
    m.recover("t1", robot_id="rover-01", observation_ids=["o7"])
    assert m.state.state == "recovering"
    assert m.state.ask == {"reason": "PROOF_FAILED", "class": "unknown_outcome", "words": m.rows[-1]["words"],
                           "task_id": "t1", "robot_id": "rover-01", "observation_ids": ["o7"]}
    m.propose(task("t3"))
    assert m.state.ask is None


def test_nothing_found_by_a_task_that_does_not_search_asks_the_lead():
    m = Mission(task("t1"), task("t2"))
    m.status(m.send("t1", "submitted"), "failed", "OBJECT_NOT_FOUND", hand_up=FAILED)
    m.recover("t1", "OBJECT_NOT_FOUND", klass="world_changed")
    assert (m.state.state, m.state.ending_reason, m.tasks()) == ("recovering", None, {"t1": "failed", "t2": "waiting"})


def test_the_question_after_a_look_names_the_task_it_was_for():
    on = check("on", "target", "mule-01/deck", after="release_end")
    m = Mission(task("t1", on))
    finish(m, "t1", "unproven", on)
    look = check("on", "target", "mule-01/deck", after="release_end", after_task="t1")
    m.plan(task("t2", look, kind="observe", robot_id="drone-01"), by="envelope")
    finish(m, "t2", "unproven", look)
    m.recover("t2", robot_id="drone-01")
    assert (m.state.ask["task_id"], m.state.ask["robot_id"]) == ("t1", "rover-01")


def test_nothing_found_lands_the_drone_and_then_ends():
    m = Mission(task("t1", check("located", "target", "M-sigma-object", prover="self"), robot_id="drone-01"),
                task("t2"), task("t3", LANDED, robot_id="drone-01"), task("t4", LANDED, robot_id="drone-01"))
    m.status(m.send("t1", "submitted"), "failed", "OBJECT_NOT_FOUND", hand_up=FAILED)
    m.recover("t1", "OBJECT_NOT_FOUND", klass="world_changed")
    assert (m.state.state, m.state.ending_reason, m.state.ask) == ("executing", "object_not_found", None)
    assert m.tasks() == {"t1": "failed", "t2": "skipped", "t3": "waiting", "t4": "skipped"}
    m.row("ending")
    assert m.state.ending_reason == "object_not_found"


SEARCH = task("t8", check("located", "target", "M-sigma-object", prover="self"), robot_id="drone-01")
READY, HOME = task("t7", kind="person"), task("t9", LANDED, robot_id="drone-01")


@pytest.mark.parametrize(("tasks", "reason", "end"), [
    ((READY, HOME), "object_not_found", "object_not_found"), ((SEARCH, HOME), None, "done")])
def test_only_new_work_takes_back_the_end_after_an_empty_search(tasks, reason, end):
    """The lead writes while the drone lands, and a new plan follows."""
    m = Mission(task("t1", *SEARCH["success"], robot_id="drone-01"), task("t2", LANDED, robot_id="drone-01"))
    m.status(m.send("t1", "submitted"), "failed", "OBJECT_NOT_FOUND", hand_up=FAILED)
    m.recover("t1", "OBJECT_NOT_FOUND", klass="world_changed")
    m.plan(*tasks)
    assert (m.state.state, m.state.ending_reason) == ("executing", reason)
    assert m.row("ending").ending_reason == end


def test_rights():
    m = Mission(task("t1"))
    page = {"schema": "hive.grant/v1", "grant_id": "mule_deck-3", "resource": "mule_deck", "robot_id": "rover-01", "holder": m.send("t1")}
    m.row("grant", grant_id="mule_deck-3", message=page)
    grant = m.state.held("mule_deck")
    assert (grant.state, grant.given_at, m.state.grant_count) == ("held", m.rows[-1]["at"], {"mule_deck": 3})
    m.row("grant", grant_id="mule_deck-3", message=page | {"holder": "m12.r2.t1.a1"})
    assert (m.state.held("mule_deck").holder, len(m.state.grants)) == ("m12.r2.t1.a1", 1)
    m.row("revoke", grant_id="mule_deck-3")
    assert m.state.held("mule_deck").state == "revoking"
    m.row("released", grant_id="mule_deck-3")
    assert m.state.held("mule_deck") is None


@pytest.mark.parametrize(("reason", "state"), [("HANDOFF_BROKEN", "failed"), (None, "running")])
def test_cancel(reason, state):
    m = Mission(task("t1"))
    attempt_id = m.send("t1", "submitted", "working")
    cancel = build.example("executive", "cancel--operator-stopped") | {"attempt_id": attempt_id}
    m.row("cancel_intent", message=cancel, **({"reason": reason} if reason else {}))
    assert m.state.attempts[attempt_id].cancel_asked
    m.status(attempt_id, "canceled")
    assert (m.tasks(), m.state.tasks["t1"].reason) == ({"t1": state}, reason)


def test_suspended_and_late_statuses():
    m = Mission(task("t1"), task("t2"), task("t3"))
    first = m.send("t1", "submitted", "working")
    m.proof(first, (STILL, "proved"))
    m.row("suspended", cause="stop_all")
    assert (m.state.state, m.state.suspend_cause, m.state.mission_epoch, m.state.agents_suspended) == ("suspended", "stop_all", 2, True)
    assert set(m.tasks().values()) == {"interrupted"}
    assert m.state.live_attempt().attempt_id == first  # it was not asked yet, so it keeps its rights
    m.status(first, "completed")
    assert (m.state.attempts[first].state, m.tasks()["t1"]) == ("completed", "interrupted")


def test_suspending_drops_the_plan_that_waits_and_the_question():
    m = Mission(task("t1"))
    m.status(m.send("t1", "submitted"), "failed", "GRASP_FAILED", hand_up=FAILED)
    m.recover("t1", "GRASP_FAILED", klass="cannot_here")
    m.row("suspended", cause="stop_all")
    assert m.state.ask is None
    m = Mission(task("t1"))
    m.propose(task("t2"))
    m.row("suspended", cause="stop_all")
    assert (m.state.state, m.state.proposed) == ("suspended", None)


def test_an_attempt_that_failed_by_itself_shows_so_while_suspended():
    m = Mission(task("t1"))
    attempt_id = m.send("t1", "submitted", "working")
    m.row("suspended", cause="manual", robot_id="rover-01")
    m.status(attempt_id, "failed", "MANUAL_OVERRIDE", hand_up=FAILED)
    assert (m.state.tasks["t1"].state, m.state.tasks["t1"].reason) == ("failed", "MANUAL_OVERRIDE")


@pytest.mark.parametrize(("cause", "robot_id", "state"), [("agent_down", "rover-01", "unknown"), ("agent_down", "mule-01", "working"),
                                                          ("agent_silent", "rover-01", "unknown"), ("agent_silent", "mule-01", "working"),
                                                          ("executive_restart", None, "unknown"), ("lead_hold", None, "working")])
def test_which_attempts_become_unknown(cause, robot_id, state):
    m = Mission(task("t1"))
    attempt_id = m.send("t1", "submitted", "working")
    m.row("suspended", cause=cause, **({"robot_id": robot_id} if robot_id else {}))
    attempt = m.state.attempts[attempt_id]
    assert (attempt.state, attempt.lost) == (state, state == "unknown")


def test_resume():
    m = Mission(task("t1"))
    attempt_id = m.send("t1", "submitted", "working")
    m.row("suspended", cause="stop_all")
    m.row("resume_requested", operator_name="Sam")
    assert (m.state.state, m.state.looked, m.state.resumed_at, m.state.suspend_cause) == ("fresh_look", False, m.rows[-1]["at"], None)
    assert m.state.attempts[attempt_id].state == "unknown"
    m.row("fresh_look", observation_ids=["o9"])
    assert (m.state.state, m.state.looked) == ("fresh_look", True)
    m.propose(task("t1"))
    m.decide(event="replan_approved")
    assert (m.state.state, m.state.agents_suspended, m.tasks()) == ("executing", False, {"t1": "waiting"})
    m.row("suspended", cause="stop_all")
    m.row("resume_requested", operator_name="Sam")
    assert m.state.looked is False  # every resume needs its own look


@pytest.mark.parametrize(("event", "fields"), [("stop_seen", {"cause": "physical_stop", "robot_id": "mule-01"}), ("rearm_seen", {"robot_id": "mule-01", "operator_name": "Sam"}),
                                               ("handed_back", {"robot_id": "mule-01", "operator_name": "Sam"}), ("executive_started", {}),
                                               ("model_checked", {"message": build.example("executive", "model_slot--decide")})])
def test_rows_that_only_count(event, fields):
    m = Mission(task("t1"))
    before = copy.deepcopy(m.state)
    m.row(event, **fields)
    before.last_event += 1
    assert m.state == before


def test_ending_and_ended():
    m = Mission(task("t1"), task("t2"), task("t3"))
    attempt_id = m.send("t1", "submitted", "working")
    m.row("ending", operator_name="Sam")
    assert (m.state.state, m.state.ending_reason) == ("ending", "ended_by_lead")
    assert m.tasks() == {"t1": "interrupted", "t2": "skipped", "t3": "skipped"}
    m.status(attempt_id, "failed", "GRASP_FAILED", hand_up=FAILED)
    assert m.tasks()["t1"] == "interrupted"
    points = build.example("executive", "log_event--ended")["points"]
    m.row("ended", end_reason="ended_by_lead", points=points)
    assert (m.state.state, m.state.end, m.state.ended_at) == ("ended", {"reason": "ended_by_lead", "points": points}, m.rows[-1]["at"])


def ends_with_a_landing(*states):
    """The lead presses End while t1 runs and the drone is in the air. t2 is the landing, with an attempt when it runs already."""
    m = Mission(task("t1", robot_id="drone-01"), task("t2", LANDED, robot_id="drone-01"), task("t3"))
    search = m.send("t1", "submitted", "working")
    landing = m.send("t2", *states) if states else None
    m.row("ending", operator_name="Sam", robot_id="drone-01", task_id="t2")
    return m, search, landing


def test_the_landing_named_in_the_row_ending_still_counts():
    m, search, _ = ends_with_a_landing()
    assert m.state.landing == "t2" and m.tasks() == {"t1": "interrupted", "t2": "waiting", "t3": "skipped"}
    m.status(search, "canceled")
    first = m.send("t2")
    m.status(first, "rejected", "stale_session")
    assert m.tasks()["t2"] == "waiting"
    second = m.send("t2", "submitted", "working")
    m.proof(second, (LANDED, "proved"), robot_id="drone-01")
    m.status(second, "completed")
    assert m.tasks() == {"t1": "interrupted", "t2": "done", "t3": "skipped"}


def test_a_last_landing_that_fails_or_is_taken_back_is_over():
    m, _, landing = ends_with_a_landing("submitted", "working")
    assert m.tasks()["t2"] == "running"
    m.status(landing, "failed", "PATH_BLOCKED")
    assert (m.tasks()["t2"], m.state.tasks["t2"].reason) == ("failed", "PATH_BLOCKED")
    m, _, landing = ends_with_a_landing("submitted", "working")
    m.row("cancel_intent", message={"schema": "hive.cancel/v1", "cancel_id": "can-1", "attempt_id": landing, "words": "The mission ends."})
    assert m.tasks()["t2"] == "interrupted"
    m.status(landing, "failed", "PATH_BLOCKED")
    assert m.tasks()["t2"] == "interrupted"


@pytest.mark.parametrize(("states", "after"), [((), "skipped"), (("submitted", "working"), "interrupted")])
def test_no_landing_stays_open_when_the_mission_is_over(states, after):
    m, _, _ = ends_with_a_landing(*states)
    m.row("ended", end_reason="ended_by_lead", points=build.example("executive", "log_event--ended")["points"])
    assert m.tasks()["t2"] == after


def test_work_that_a_stop_cut_off_is_not_called_skipped_at_the_end():
    m = Mission(task("t1"), task("t2"))
    m.send("t1", "submitted", "working")
    m.row("suspended", cause="stop_all")
    assert m.tasks() == {"t1": "interrupted", "t2": "interrupted"}
    m.row("ending", operator_name="Sam")
    assert m.tasks() == {"t1": "interrupted", "t2": "skipped"}


@pytest.mark.parametrize(("tasks", "fields", "reason"), [((), {}, "no_valid_plan"), ((task("t1"),), {}, "done"),
                                                         ((task("t1"),), {"end_reason": "map_lost"}, "map_lost")])
def test_why_a_mission_ends(tasks, fields, reason):
    assert Mission(*tasks).row("ending", **fields).ending_reason == reason


# A new plan version


def test_merge_keeps_what_is_over_and_drops_what_never_ran():
    m = Mission(task("t1"), task("t2"), task("t3"), task("t4"))
    attempt_id = m.send("t1", "submitted", "working")
    m.proof(attempt_id, (STILL, "proved"))
    m.status(attempt_id, "completed")
    m.send("t2", "submitted", "working", "completed")
    m.plan(task("t20"), task("t4"), by="envelope", change={"class": "repeat_after_look", "words": "Again."})
    assert m.tasks() == {"t1": "done", "t2": "failed", "t20": "waiting", "t4": "waiting"}
    assert list(m.state.tasks) == ["t1", "t2", "t20", "t4"]
    assert m.state.tasks["t2"].recovered


def test_merge_drops_an_interrupted_task_that_the_new_plan_leaves_out():
    m = Mission(task("t1"), task("t2"))
    m.send("t1", "submitted", "working")
    m.row("suspended", cause="stop_all")
    m.row("resume_requested", operator_name="Sam")
    m.propose(task("t3"))
    m.decide(event="replan_approved")
    assert m.tasks() == {"t3": "waiting"}


def test_merge_sends_a_repeated_task_again():
    m = Mission(task("t1"))
    m.send("t1", "submitted", "working", "completed")
    m.plan(task("t1"))
    assert (m.tasks(), m.state.tasks["t1"].attempt_id, m.state.next_attempt_number("t1")) == ({"t1": "waiting"}, None, 1)


def test_merge_keeps_a_task_whose_agent_waits_for_an_answer():
    m = Mission(task("t1"), task("t2"))
    attempt_id = m.send("t1", "submitted")
    m.status(attempt_id, "input_required", "UNRESOLVED_UNCERTAINTY", hand_up=UNSURE)
    m.plan(task("t20", BOUND, kind="observe", robot_id="drone-01"), task("t1"), task("t2"), by="envelope", change={"class": "extra_look", "words": "A look."})
    assert m.tasks() == {"t20": "waiting", "t1": "running", "t2": "waiting"}
    assert m.state.tasks["t1"].attempt_id == attempt_id
