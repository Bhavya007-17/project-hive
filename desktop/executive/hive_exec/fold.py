"""The mission state as a fold of the mission log: the same rows always give the same state.

fold() handles one hive.log_event/v1 row. It reads no clock and calls nothing, so a restart rebuilds the state from the log.
"""

from collections.abc import Callable
from dataclasses import replace

from .ids import parse_attempt_id
from .rules import ENVELOPE_NAME
from .types import LIVE_ATTEMPT_STATES, AttemptRec, GrantRec, MissionView, TaskRec

BUDGET_OF = {  # list envelope_class, field "budget"; next_stage has none
    "extra_look": "M-budget-look-again",
    "other_robot_looks": "M-budget-look-again",
    "repeat_after_look": "M-budget-look-repeat",
    "reorder": "M-budget-reorder",
}
CUT_OFF = ("suspended", "fresh_look", "ending", "ended")  # late reports of an agent do not settle a task in these states


def start(budgets: dict[str, int]) -> MissionView:
    """The state before the first row. `budgets`: margin -> how often code may repair."""
    return MissionView(budgets=dict(budgets))


def rebuild(rows: list[dict], budgets: dict[str, int]) -> MissionView:
    state = start(budgets)
    for row in rows:
        fold(state, row)
    return state


def fold(state: MissionView, row: dict) -> None:
    """Changes `state` in place by one row of the log."""
    stage = _open_stage(state)
    if handler := _HANDLERS.get(row["event"]):
        handler(state, row)
    state.last_event = row["seq"]
    _skip_hopeless(state.tasks)
    _hear_messages(state, stage)


# Planning


def _mission_created(state: MissionView, row: dict) -> None:
    state.mission_id = row["mission_id"]
    state.request = row["message"]
    state.words = row["message"]["words"]
    state.started_at = row["at"]
    state.mission_epoch = 1
    state.state = "planning"


def _question_asked(state: MissionView, row: dict) -> None:
    state.state = "clarifying"
    state.proposed = None  # the planner asks instead of a new plan, so the old one can no longer be approved
    state.question = row["message"]
    state.rounds += 1


def _question_answered(state: MissionView, row: dict) -> None:
    state.state = "planning"
    state.question = None
    state.answers.append(row["message"])


def _operator_message(state: MissionView, row: dict) -> None:
    message = row["message"]
    state.messages.append(message)
    if state.state == "recovering" or (state.state == "awaiting_approval" and message["when"] == "now"):
        _plan_again(state)  # in "recovering" nothing runs, so there is no stage to wait for


def _plan_again(state: MissionView) -> None:
    state.state = "planning"
    state.ask = None
    state.proposed = None


def _hear_messages(state: MissionView, stage_before: int | None) -> None:
    """Starts a planning round for an operator message once the running task, or for next_stage the stage, is over."""
    if state.state != "executing" or not state.messages or any(r.state == "running" and r.attempt_id for r in state.tasks.values()):
        return
    stage = _open_stage(state)
    stage_over = stage_before is not None and stage is not None and stage > stage_before
    if stage_over or any(m["when"] == "now" for m in state.messages):
        _plan_again(state)


def _open_stage(state: MissionView) -> int | None:
    """The lowest stage with a task that is not over; None when every task is."""
    return min((r.task["stage"] for r in state.tasks.values() if r.state in ("waiting", "running")), default=None)


def _plan_proposed(state: MissionView, row: dict) -> None:
    if state.state in ("planning", "fresh_look", "awaiting_approval"):
        state.messages = []  # the planner model read them; a repair made by code uses no words
    state.back_state = state.state
    state.proposed = row["message"]
    state.state = "awaiting_approval"
    state.ask = None


def _plan_decided(state: MissionView, row: dict) -> None:
    approval = row["message"]
    plan, state.proposed = state.proposed, None
    if approval["decision"] == "edit":
        state.state = "planning"
        state.messages.append({"schema": "hive.operator_message/v1", "message_id": f"edit-{row['seq']}", "words": approval["words"],
                               "when": "now", "operator_name": approval["operator_name"]})
    elif approval["decision"] == "reject":
        if state.plan:  # without an approved plan there is nothing to go back to; the row "ending" follows
            state.state = state.back_state
    elif plan:
        state.tasks = merged(state, plan)
        state.plan = plan
        state.approval = approval
        state.state = "executing"
        state.agents_suspended = False
        if any(rec.state == "waiting" and rec.task["kind"] != "person" and not _proves(rec, "landed") for rec in state.tasks.values()):
            state.ending_reason = None  # an empty search is not the end any more; a plan that only lands the drone keeps it
        if state.goal_pins is None:
            state.goal_pins = plan["goal_checks"]
        if approval["operator_name"] != ENVELOPE_NAME:
            state.allow = tuple(approval["allow"])
        elif budget := BUDGET_OF.get(plan.get("change", {}).get("class")):
            state.budgets[budget] = max(0, state.budgets.get(budget, 0) - 1)


def merged(state: MissionView, plan: dict) -> dict[str, TaskRec]:
    """The task list once `plan` is approved: what is over and not in it, then its own tasks. Does not change `state`."""
    new = {task["task_id"] for task in plan["tasks"]}
    # A failure of an earlier plan is settled by this plan, so it needs no recovery of its own.
    tasks = {task_id: replace(rec, recovered=True) if rec.state == "failed" else replace(rec)
             for task_id, rec in state.tasks.items() if task_id not in new and rec.state in ("done", "failed", "skipped")}
    for task in plan["tasks"]:
        old = state.tasks.get(task["task_id"])
        attempt = state.attempts.get(old.attempt_id or "") if old and old.state == "running" else None
        runs_on = attempt is not None and attempt.state in LIVE_ATTEMPT_STATES
        tasks[task["task_id"]] = replace(old, task=task) if runs_on else TaskRec(task)
    _skip_hopeless(tasks)
    return tasks


# Tasks and attempts


def _arena_checked(state: MissionView, row: dict) -> None:
    state.arena = row["message"]


def _dispatch_intent(state: MissionView, row: dict) -> None:
    goal = row["message"]
    _, version, task_id, _ = parse_attempt_id(goal["attempt_id"])
    state.attempts[goal["attempt_id"]] = AttemptRec(goal["attempt_id"], task_id, goal["robot_id"], version, goal["kind"], goal,
                                                    sent_at=row["at"], state_at=row["at"])
    state.began = True
    if rec := state.tasks.get(task_id):
        rec.state, rec.attempt_id = "running", goal["attempt_id"]
        rec.reason, rec.proof, rec.recovered = None, None, False


def _status(state: MissionView, row: dict) -> None:
    status = row["message"]
    attempt = state.attempts.get(status["attempt_id"])
    if attempt is None or attempt.state not in LIVE_ATTEMPT_STATES:
        return  # the end of an attempt is final; an agent may send its last status again after a new connection
    attempt.state, attempt.state_at = status["state"], status["at"]
    if attempt.state == "working" and attempt.worked_at is None:
        attempt.worked_at = status["at"]
    attempt.reason, attempt.hand_up = status.get("reason"), status.get("hand_up")
    attempt.receipt = attempt.receipt or attempt.state != "rejected"
    rec = state.tasks.get(attempt.task_id)
    if rec is None or rec.attempt_id != attempt.attempt_id:
        return
    if _cut_off(state, rec):
        if attempt.state == "failed" and rec.state == "interrupted" and state.state != "ending":
            _fail(rec, attempt.reason)  # it failed by itself, for example because the safety pilot took over
    elif attempt.state == "rejected":
        if attempt.reason == "stale_session" and _stale_sessions(state, attempt) == 1:
            rec.state, rec.attempt_id = "waiting", None
        else:
            _fail(rec, attempt.reason)
    elif attempt.state == "failed":
        _fail(rec, attempt.reason)
    elif attempt.state == "canceled" and attempt.cancel_reason:
        _fail(rec, attempt.cancel_reason)
    elif attempt.state == "completed":
        _settle(state, rec, attempt)


def _cut_off(state: MissionView, rec: TaskRec) -> bool:
    """Whether a report comes too late for this task. The drone's last landing still counts after the row `ending`."""
    lands = state.state == "ending" and rec.task["task_id"] == state.landing and rec.state == "running"
    return state.state in CUT_OFF and not lands


def _stale_sessions(state: MissionView, attempt: AttemptRec) -> int:
    return sum(a.reason == "stale_session" and a.task_id == attempt.task_id and a.plan_version == attempt.plan_version
               for a in state.attempts.values())


def _fail(rec: TaskRec, reason: str | None) -> None:
    rec.state, rec.reason, rec.recovered = "failed", reason, False


def proof_kind(attempt: AttemptRec | None, proof: dict) -> str:
    """Which proof this is: "agent" (its own claim), "before" (the Executive, before the work) or "after" (the Executive, on the result).

    attempt: None for a person step, which has only the Executive's proof.
    """
    checks = [entry["check"] for entry in proof["checks"]]
    if attempt is None:
        return "after"
    if all(check["prover"] == "self" for check in checks):
        return "agent"
    if attempt.state == "submitted" or any(_same_check(pre, checks[0]) for pre in attempt.goal.get("pre", [])):
        return "before"  # an attempt that has not begun to work has no result yet
    return "after"


def _same_check(asked: dict, proved: dict) -> bool:
    """A goal may say "target" or "{pose}" where the proof has the id."""
    return (all(asked.get(k) == proved.get(k) for k in ("pred", "negate", "fresh"))
            and all(a == p or a == "target" or a.startswith("{") for a, p in zip(asked["args"], proved["args"], strict=False)))


def _proof(state: MissionView, row: dict) -> None:
    proof = row["message"]
    attempt = state.attempts.get(proof["attempt_id"])
    kind = proof_kind(attempt, proof)
    if kind == "agent":
        attempt.agent_proof = proof
        return
    if kind == "before":
        attempt.pre = proof["verdict"]
        return
    for entry in proof["checks"]:
        if entry["check"]["pred"] == "bound" and entry["verdict"] == "proved" and len(entry["check"]["args"]) > 1:
            state.target = entry["check"]["args"][1]
    rec = state.tasks.get(parse_attempt_id(proof["attempt_id"])[2])
    if rec is None or (attempt and rec.attempt_id != attempt.attempt_id):
        return
    rec.proof = proof
    if attempt is None:
        rec.attempt_id = proof["attempt_id"]
    if _cut_off(state, rec):
        return
    if attempt:
        _settle(state, rec, attempt)
    elif rec.state == "running" and proof["verdict"] == "proved":
        rec.state = "done"


def _settle(state: MissionView, rec: TaskRec, attempt: AttemptRec) -> None:
    """Ends a task once its attempt is completed and the Executive's proof is there, if the task has a check for the Executive."""
    if rec.state != "running" or attempt.state != "completed":
        return
    checks = rec.task["success"] + rec.task.get("hold", [])
    proofs = []
    if any(check["prover"] == "executive" for check in checks):
        if rec.proof is None:
            return
        proofs.append(rec.proof)
    own = [check for check in rec.task["success"] if check["prover"] == "self"]
    if own and attempt.agent_proof:
        proofs.append(attempt.agent_proof)
    entries = [entry for proof in proofs for entry in proof["checks"]]
    unproven = [entry["check"] for entry in entries if entry["verdict"] == "unproven"]
    told = {entry["check"]["pred"] for entry in (attempt.agent_proof or {"checks": []})["checks"]}
    unproven += [check for check in own if check["pred"] not in told]  # "completed" alone proves nothing, and neither does a check left out
    if not unproven and any(proof["verdict"] == "unproven" for proof in proofs):
        unproven = [entry["check"] for entry in entries]  # a judge model objected to the whole proof
    if any(result["verdict"] == "failed" for result in proofs + entries):
        _fail(rec, "PROOF_FAILED")
    elif not unproven:
        rec.state = "done"
        _close_open_checks(state, rec, entries)
    elif rec.task["kind"] == "task" and _look_planned(state, rec.task["task_id"]):
        rec.state, rec.open_checks = "done", unproven
    else:
        _fail(rec, "PROOF_FAILED")


def _look_planned(state: MissionView, task_id: str) -> bool:
    return any(r.state == "waiting" and r.task.get("only_if_unproven") == task_id for r in state.tasks.values())


def _close_open_checks(state: MissionView, look: TaskRec, entries: list[dict]) -> None:
    """A proved look settles the open checks of the task it was planned for, also over a chain of looks (t7 for t5 for t4 for t3)."""
    proved = {entry["check"]["pred"] for entry in entries}
    seen: set[str] = set()
    task_id = look.task.get("only_if_unproven")
    while task_id in state.tasks and task_id not in seen:
        seen.add(task_id)
        rec = state.tasks[task_id]
        rec.open_checks = [check for check in rec.open_checks if check["pred"] not in proved]
        task_id = rec.task.get("only_if_unproven")


def _skip(rec: TaskRec) -> None:
    rec.state, rec.reason = "skipped", None


def _skip_hopeless(tasks: dict[str, TaskRec]) -> None:
    """Skips every waiting look whose task can no longer end unproven. One skip can cause the next."""
    changed = True
    while changed:
        changed = False
        for rec in tasks.values():
            for_task = tasks.get(rec.task.get("only_if_unproven") or "")
            if rec.state == "waiting" and for_task and (for_task.state == "skipped" or for_task.state == "done" and not for_task.open_checks):
                _skip(rec)
                changed = True


def _person_step(state: MissionView, row: dict) -> None:
    if not (rec := state.tasks.get(row["task_id"])):
        return
    if "operator_name" in row:
        rec.done_at, rec.done_by = row["at"], row["operator_name"]
        if state.state == "recovering" and (state.ask or {}).get("task_id") == row["task_id"]:
            state.state, state.ask = "executing", None  # a second Done answers the question about the first one: it is checked again
    else:
        rec.shown_at, rec.state = row["at"], "running"
        state.began = True


def _recovery(state: MissionView, row: dict) -> None:
    rec = state.tasks.get(row.get("task_id", ""))
    if rec:
        rec.recovered = True
    if row.get("decided_by") == "envelope" and row.get("class") == "busy" and "task_id" not in row:
        budget = BUDGET_OF["reorder"]  # a robot stepped aside, which needs no new plan; other changes count at "plan_approved"
        state.budgets[budget] = max(0, state.budgets.get(budget, 0) - 1)
    if rec and rec.state == "waiting":
        rec.reason = row.get("reason")
    if row.get("decided_by") != "code":
        return
    if rec and row.get("reason") == "OBJECT_NOT_FOUND" and _proves(rec, "located"):
        state.ending_reason = "object_not_found"
        waiting = [r for r in state.tasks.values() if r.state == "waiting"]
        landing = next((r for r in waiting if _proves(r, "landed")), None)
        for other in waiting:
            if other is not landing:
                _skip(other)
        return
    state.state = "recovering"
    state.ask = {k: row[k] for k in ("reason", "class", "words", "task_id", "robot_id", "observation_ids") if k in row}
    if rec and (looked_at := failed_task_of_look(state, rec)):
        state.ask |= {"task_id": looked_at.task["task_id"], "robot_id": looked_at.task["robot_id"]}


def _proves(rec: TaskRec, pred: str) -> bool:
    return any(check["pred"] == pred for check in rec.task["success"])


def failed_task_of_look(state: MissionView, rec: TaskRec) -> TaskRec | None:
    """The failed task whose result this look should have settled: the lead has to decide about that one, not about the look."""
    for check in rec.task["success"] if rec.task["kind"] == "observe" else []:
        other = state.tasks.get(check["fresh"].get("after_task", ""))
        if other and other.state == "failed" and other.task["kind"] == "task":
            return other
    return None


def _answered(state: MissionView, row: dict) -> None:
    if attempt := state.attempts.get(row["message"]["attempt_id"]):
        attempt.hand_up = None


def _cancel_intent(state: MissionView, row: dict) -> None:
    if attempt := state.attempts.get(row["message"]["attempt_id"]):
        attempt.cancel_asked = True
        attempt.cancel_reason = row.get("reason")
        if state.state == "ending" and attempt.task_id == state.landing and state.tasks[attempt.task_id].state == "running":
            state.tasks[attempt.task_id].state = "interrupted"


# Rights


def _grant(state: MissionView, row: dict) -> None:
    page = row["message"]
    resource, number = page["grant_id"].rsplit("-", 1)
    state.grants[page["grant_id"]] = GrantRec(page["grant_id"], page["resource"], page["robot_id"], page["holder"], row["at"],
                                              page.get("expires_mono_s"))
    state.grant_count[resource] = max(state.grant_count.get(resource, 0), int(number))


def _revoke(state: MissionView, row: dict) -> None:
    if (grant := state.grants.get(row["grant_id"])) and grant.state == "held":
        grant.state = "revoking"


def _released(state: MissionView, row: dict) -> None:
    if grant := state.grants.get(row["grant_id"]):
        grant.state = "back"


# Suspend, resume, end


def _suspended(state: MissionView, row: dict) -> None:
    state.state = "suspended"
    state.suspend_cause, state.suspend_robot_id = row["cause"], row.get("robot_id")
    state.mission_epoch += 1
    state.agents_suspended = True
    state.ask = state.proposed = state.question = None
    for rec in state.tasks.values():
        if rec.state in ("running", "waiting"):
            rec.state, rec.reason = "interrupted", None
    if row["cause"] in ("executive_restart", "agent_down", "agent_silent"):
        _lose_attempts(state, row.get("robot_id"))


def _executive_started(state: MissionView, row: dict) -> None:
    _lose_attempts(state)  # nobody listened to the agents in between, also when the mission was suspended already


def _lose_attempts(state: MissionView, robot_id: str | None = None) -> None:
    for attempt in state.attempts.values():
        if attempt.state in LIVE_ATTEMPT_STATES and robot_id in (None, attempt.robot_id):
            attempt.state, attempt.lost, attempt.hand_up = "unknown", True, None


def _resume_requested(state: MissionView, row: dict) -> None:
    state.state = "fresh_look"
    state.suspend_cause = state.suspend_robot_id = None
    state.looked = False
    state.resumed_at = row["at"]
    _lose_attempts(state)


def _fresh_look(state: MissionView, row: dict) -> None:
    state.looked = True


def _ending(state: MissionView, row: dict) -> None:
    state.ending_reason = _why_ending(state, row)
    state.state = "ending"
    state.suspend_cause = state.suspend_robot_id = None
    state.ask = state.proposed = state.question = None
    state.landing = row.get("task_id")
    for task_id, rec in state.tasks.items():
        if task_id == state.landing:
            continue  # it waits or runs, and the drone still comes down with it
        if rec.state == "running" or rec.state == "interrupted" and (rec.attempt_id or rec.shown_at is not None):
            rec.state = "interrupted"  # it began, so "skipped" would be wrong, and nothing settles it any more
        elif rec.state in ("waiting", "interrupted"):
            _skip(rec)


def _why_ending(state: MissionView, row: dict) -> str:
    """The row's own end_reason; else what the rows before it show."""
    if "end_reason" in row:
        return row["end_reason"]
    if "operator_name" in row:
        return "ended_by_lead"
    if state.ending_reason:
        return state.ending_reason
    if state.plan:
        return "done"
    return "plan_rejected" if state.state == "awaiting_approval" and not state.proposed else "no_valid_plan"


def _ended(state: MissionView, row: dict) -> None:
    state.state = "ended"
    state.ending_reason = row["end_reason"]
    state.end = {"reason": row["end_reason"], "points": row["points"]}
    state.ended_at = row["at"]
    if (rec := state.tasks.get(state.landing or "")) and rec.state == "waiting":
        _skip(rec)
    elif rec and rec.state == "running":
        rec.state = "interrupted"


_HANDLERS: dict[str, Callable[[MissionView, dict], None]] = {
    "mission_created": _mission_created, "question_asked": _question_asked, "question_answered": _question_answered,
    "operator_message": _operator_message, "plan_proposed": _plan_proposed, "plan_approved": _plan_decided,
    "replan_approved": _plan_decided, "arena_checked": _arena_checked, "dispatch_intent": _dispatch_intent,
    "dispatch_receipt": _status, "agent_event": _status, "proof": _proof, "person_step": _person_step, "recovery": _recovery,
    "answered": _answered, "grant": _grant, "revoke": _revoke, "released": _released, "cancel_intent": _cancel_intent,
    "executive_started": _executive_started, "suspended": _suspended, "resume_requested": _resume_requested,
    "fresh_look": _fresh_look, "ending": _ending, "ended": _ended,
}  # stop_seen, rearm_seen, handed_back and model_checked change nothing but last_event
