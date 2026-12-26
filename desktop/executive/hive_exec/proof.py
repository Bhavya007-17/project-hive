"""Runs the checks of one attempt and makes a hive.proof/v1 of them."""

from __future__ import annotations

import math

from . import predicates
from .ctx import CheckCtx
from .ids import parse_attempt_id
from .predicates import DELIVERY, Job, attempt_of, entry, one_frame
from .types import AttemptRec, Memory, MissionView

WORDS_MAX = 200  # the shortest limit of a sentence in contracts/executive


async def run(c: CheckCtx, attempt_id: str, robot_id: str, checks: list[dict], anchors: dict[str, float]) -> dict:
    """Every check once, in order. `anchors` may give times that the caller knows better than the log; {} is fine.

    A key is the anchor word, or "<word>@<after_task>" for a check that follows another task.
    """
    job = Job(attempt_id, robot_id, tuple(checks))
    made = []
    for check in checks:
        anchor = _given(check, anchors)
        if anchor is None:
            anchor = anchors_for(c.state, c.mem, check, attempt_id)
        if anchor is None:
            made.append(_no_anchor(c, check))
        else:
            made.append(await predicates.TABLE[check["pred"]](c, check, anchor, job))
            # After a Resume the evidence must be newer than the Resume as well, and the page names the later of the two.
            made[-1]["anchor_at"] = max(anchor, c.state.resumed_at)
    if why := one_frame(c.fleet, made):
        made = [entry(e["check"], "unproven", e["anchor_at"], e["evidence"], why)
                if e["check"]["pred"] in DELIVERY and e["check"]["prover"] != "self" else e for e in made]
    return {"schema": "hive.proof/v1", "attempt_id": attempt_id, "robot_id": robot_id, "verdict": verdict_of(made), "checks": made}


def verdict_of(entries: list[dict]) -> str:
    """Failed when one check failed, else unproven when one is unproven, else proved. No check proves nothing."""
    found = {e["verdict"] for e in entries}
    return next((v for v in ("failed", "unproven") if v in found), "proved" if found else "unproven")


def _given(check: dict, anchors: dict[str, float]) -> float | None:
    after, task_id = check["fresh"]["after"], check["fresh"].get("after_task")
    return anchors.get(f"{after}@{task_id}" if task_id else after)


def _no_anchor(c: CheckCtx, check: dict) -> dict:
    fresh = check["fresh"]
    whose = f" of {fresh['after_task']}" if fresh.get("after_task") else ""
    return entry(check, "unproven", c.now, words=f"The event{whose} that the look must follow ({fresh['after']}) has not happened yet.")


# ---- anchors

def anchors_for(state: MissionView, mem: Memory, check: dict, attempt_id: str) -> float | None:
    """When the event happened that a check must follow. None when it has not happened."""
    after, after_task = check["fresh"]["after"], check["fresh"].get("after_task")
    if after == "ending":
        return state.ended_at or (mem.close_answer or {}).get("answer", {}).get("answered_at")
    if after == "person_done":
        task = state.tasks.get(after_task or parse_attempt_id(attempt_id)[2])
        return task.done_at if task else None
    attempt = attempt_of(state, check, attempt_id)
    if attempt is None:
        return None
    if after == "goal_sent":
        return attempt.sent_at
    if attempt.kind == "observe":
        return _arrived(mem, attempt)
    if not after_task:
        return _agent_anchor(attempt, after)
    # An attempt that was sent again and has not got so far yet did not undo the event of the one before it.
    times = [_agent_anchor(a, after) for a in reversed(state.attempts.values()) if a.task_id == after_task]
    return next((time for time in times if time is not None), None)


def _agent_anchor(attempt: AttemptRec, after: str) -> float | None:
    """The time that the agent gave in its own proof. None when that is no time at all.

    The event of a goal cannot lie before the goal was sent: an earlier time would let a look from before the work
    count as one from after it.
    """
    for proved in (attempt.agent_proof or {}).get("checks", ()):
        fresh = proved["check"]["fresh"]
        if fresh["after"] == after and "after_task" not in fresh:
            return max(proved["anchor_at"], attempt.sent_at) if math.isfinite(proved["anchor_at"]) else None
    return None


def _arrived(mem: Memory, attempt: AttemptRec) -> float | None:
    """An observe sends no proof. Then the robot's own arrival counts, else the time it began to work."""
    if (seen := mem.waits.get(f"at:{attempt.attempt_id}")) is not None:
        return seen
    return attempt.worked_at if attempt.worked_at is not None else attempt.sent_at


# ---- the sentence of the row

_SAYS = {
    "pose_known": "the place of {0} is known", "at": "{0} is at its place", "docked": "{0} stands beside {1}",
    "facing": "{0} faces {2}", "still": "{0} stood still", "airborne": "{0} flies", "landed": "{0} is on {1}",
    "located": "the place of {0} is known", "color": "{0} is {1}", "class": "{0} is a {1}", "bound": "red is tied to {1}",
    "refound": "{1} sees {0}", "held_by": "{0} is held by {1}", "on": "{0} is on {1}", "in_zone": "{0} is in {1}",
    "empty": "{0} is empty", "clear": "{0} is clear", "mapped": "{0} is mapped", "arena_ok": "the floor fits the rules",
    "saved": "the mission files are saved",
}


def words_of(task: dict, proof: dict) -> str:
    """One sentence for the log: what is proved, or the first thing that is not."""
    task_id = task["task_id"]
    if proof["verdict"] == "proved":
        said = [("not so: " if e["check"].get("negate") else "") + _SAYS[e["check"]["pred"]].format(*e["check"]["args"], "", "")
                for e in proof["checks"]]
        return f"{task_id}: {', and '.join(said)}."[:WORDS_MAX]
    first = next((e for e in proof["checks"] if e["verdict"] == proof["verdict"]), None)
    return f"{task_id}: {first['words'] if first else 'there was nothing to check.'}"[:WORDS_MAX]
