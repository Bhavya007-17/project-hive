"""What the app sees of a mission: the state as hive.mission_state/v1 and one line for the list of missions."""

from .fold import merged
from .types import AttemptRec, MissionView, TaskRec

SHOWN_BUDGETS = ("M-budget-look-again", "M-budget-look-repeat")


def mission_state(state: MissionView, *, with_plan: bool) -> dict:
    """hive.mission_state/v1. with_plan: the whole answer, with the plan, the floor report and the proofs.

    The answers to the lead's clicks leave these out: they are big, and the app has them already.
    """
    page: dict = {"schema": "hive.mission_state/v1", "last_event": state.last_event, "grants": _grants(state)}
    if state.state is None:
        return page
    page |= {"mission_id": state.mission_id, "state": state.state, "hand_ups": _hand_ups(state),
             "budgets_left": [{"margin": m, "left": state.budgets[m]} for m in SHOWN_BUDGETS if m in state.budgets]}
    if state.state == "suspended":
        page["suspend_cause"] = state.suspend_cause
        if state.suspend_robot_id:
            page["suspend_robot_id"] = state.suspend_robot_id
    if state.question and state.state == "clarifying":
        page["question"] = state.question
    tasks = merged(state, state.proposed) if state.proposed else state.tasks
    if tasks:
        page["tasks"] = [_task(task_id, rec, state.attempts.get(rec.attempt_id or ""), with_proof=with_plan) for task_id, rec in tasks.items()]
    plan = state.proposed or state.plan
    if plan and (with_plan or state.state == "awaiting_approval"):  # the page asks for the plan in that state
        page["plan"] = plan
    if with_plan and state.arena:
        page["arena"] = state.arena
    if state.ask:
        page["ask"] = state.ask
    if state.end:
        page["end"] = state.end
    return page


def _grants(state: MissionView) -> list[dict]:
    lines = []
    for grant in state.grants.values():
        if grant.state == "back":
            continue
        line = {"schema": "hive.grant/v1", "grant_id": grant.grant_id, "resource": grant.resource,
                "robot_id": grant.robot_id, "holder": grant.holder}
        if grant.expires_mono_s is not None:
            line["expires_mono_s"] = grant.expires_mono_s
        lines.append(line)
    return lines


def _hand_ups(state: MissionView) -> list[dict]:
    """The questions that the lead can answer now, by the rule of handups.check_lead_answer. A mission that ended asks nothing."""
    if state.state == "ended":
        return []
    return [{"attempt_id": a.attempt_id, "robot_id": a.robot_id, "hand_up": a.hand_up} for a in state.attempts.values()
            if a.state == "input_required" and a.hand_up and a.hand_up["kind"] in ("retriable", "unsure") and not a.cancel_asked]


def _task(task_id: str, rec: TaskRec, attempt: AttemptRec | None, *, with_proof: bool) -> dict:
    line: dict = {"task_id": task_id, "state": rec.state}
    if attempt:  # a person step has no attempt record, only an id for its proof
        line |= {"attempt_id": attempt.attempt_id, "attempt_state": attempt.state}
    if rec.reason:
        line["reason"] = rec.reason
    proof = rec.proof or (attempt.agent_proof if attempt else None)
    if with_proof and proof:
        line["proof"] = proof
    return line


def summary(rows: list[dict]) -> dict:
    """hive.mission_summary/v1 from the rows of one mission; only mission_created and ended are read."""
    created = next(row for row in rows if row["event"] == "mission_created")
    page = {"schema": "hive.mission_summary/v1", "mission_id": created["mission_id"],
            "words": created["message"]["words"], "started_at": created["at"]}
    for row in rows:
        if row["event"] == "ended":
            page |= {"ended_at": row["at"], "end_reason": row["end_reason"]}
    return page
