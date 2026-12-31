"""What the engine does next: one pure function over the fold, the fleet and the engine's notes.

`next_step` names the first step of the order below that may run now, or None when every step waits.
It reads only; the engine runs the step and asks again.
"""

from collections.abc import Iterator
from dataclasses import dataclass

from . import cards, shapes
from .margins import Margins
from .types import LIVE_ATTEMPT_STATES, THE_GOAL, AttemptRec, Fleet, GrantRec, Memory, MissionView, TaskRec

RETRY_S = 0.9  # how long a step that changed nothing is left out; below rules.TICK_S, so every tick tries again
COVERING = ("place_robot", "swap_battery")  # rule R: person steps that bring a robot back, so it need not be ready before
CLOSED = ("done", "failed", "skipped", "interrupted")
FLIGHT = frozenset({"take_off", "fly_to", "land"})
CHECKLIST = "ending"  # note in mem.waits: the end checklist began, so no landing is waited for any more


@dataclass(frozen=True)
class Step:
    """One thing the engine does between two events."""


@dataclass(frozen=True)
class SendSession(Step):
    robot_id: str


@dataclass(frozen=True)
class CloseMission(Step):
    pass


@dataclass(frozen=True)
class FreshLooks(Step):
    pass


@dataclass(frozen=True)
class AskPlanner(Step):
    pass


@dataclass(frozen=True)
class CheckBefore(Step):
    attempt_id: str


@dataclass(frozen=True)
class GiveGrants(Step):
    attempt_id: str


@dataclass(frozen=True)
class StepAside(Step):
    robot_id: str


@dataclass(frozen=True)
class AnswerHandUp(Step):
    attempt_id: str


@dataclass(frozen=True)
class CheckAfter(Step):
    task_id: str


@dataclass(frozen=True)
class TakeDeck(Step):
    grant_id: str


@dataclass(frozen=True)
class CloseClaim(Step):
    task_id: str


@dataclass(frozen=True)
class Recover(Step):
    task_id: str


@dataclass(frozen=True)
class CheckArena(Step):
    pass


@dataclass(frozen=True)
class CheckPerson(Step):
    task_id: str


@dataclass(frozen=True)
class ShowPerson(Step):
    task_id: str


@dataclass(frozen=True)
class SendTask(Step):
    task_id: str


@dataclass(frozen=True)
class NextStage(Step):
    pass


@dataclass(frozen=True)
class BeginEnding(Step):
    reason: str


def name_of(step: Step) -> str:
    """The key of a step in `mem.tried`, for example "CheckBefore:m12.r1.t1.a1"."""
    return ":".join([type(step).__name__, *(str(value) for value in vars(step).values())])


def note_try(mem: Memory, step: Step, mono: float) -> None:
    """Leaves the step out for RETRY_S, or until a WorldChange empties `mem.tried`."""
    mem.tried[name_of(step)] = mono


def next_step(state: MissionView, fleet: Fleet, mem: Memory, margins: Margins, now: float, mono: float) -> Step | None:
    """The first step of the order that fits and was not tried within the last RETRY_S."""
    for step in _steps(state, fleet, mem, margins, mono):
        if mono - mem.tried.get(name_of(step), float("-inf")) >= RETRY_S:
            return step
    return None


def may_run(state: MissionView, task_id: str) -> bool:
    """True when the tasks before it are settled and, for a look, the task it serves is still unproven."""
    rec = state.tasks.get(task_id)
    if rec is None:
        return False
    only = rec.task.get("only_if_unproven")
    for before in rec.task.get("after") or []:
        other = state.tasks.get(before)
        if before != only and (other is None or other.state not in ("done", "skipped")):
            return False
    if only:
        served = state.tasks.get(only)
        return served is not None and (served.state == "failed" and served.reason == "PROOF_FAILED"
                                       or served.state == "done" and bool(served.open_checks))
    return True


def look_follows(state: MissionView, task_id: str) -> bool:
    return any(rec.state == "waiting" and rec.task.get("only_if_unproven") == task_id for rec in state.tasks.values())


def wanted_session(state: MissionView, mem: Memory) -> tuple:
    """(mission_id, mission_epoch, suspended) that every agent should hold now."""
    if state.mission_id is None or state.state in (None, "ended") or "agents_told" in mem.end_points:
        return (None, 0, False)
    return (state.mission_id, state.mission_epoch, state.agents_suspended)


def motion_open(state: MissionView) -> bool:
    return any(grant.resource == "motion" and grant.state != "back" for grant in state.grants.values())


def is_live(fleet: Fleet, attempt: AttemptRec) -> bool:
    """Whether the attempt may still be running. One that its agent has forgotten never ends, so it does not count."""
    if attempt.state != "unknown":
        return attempt.state in LIVE_ATTEMPT_STATES
    robot = fleet.robots.get(attempt.robot_id)
    forgotten = robot and robot.stream_open and robot.runtime_epoch and robot.heartbeat and not robot.heartbeat.get("attempt_id")
    return not forgotten


def counts_live(fleet: Fleet, mem: Memory, attempt: AttemptRec) -> bool:
    """Rule S: whether this attempt keeps a new goal from going out."""
    return is_live(fleet, attempt) and not (attempt.state == "input_required" and attempt.attempt_id in mem.hand_looks)


def in_air(fleet: Fleet, robot_id: str) -> bool:
    robot = fleet.robots.get(robot_id)
    drone = (robot.gateway or {}).get("drone") if robot else None
    return bool(drone) and drone["landed_state"] != "on_ground"


def may_fly(state: MissionView, fleet: Fleet, robot_id: str) -> bool:
    """Whether the end of the mission has to wait for this drone. One that the safety pilot flies is the pilot's.
    Without a state of its gateway the log answers: it flies after any flight that is not a finished landing."""
    robot = fleet.robots.get(robot_id)
    if robot and robot.gateway:
        return in_air(fleet, robot_id) and robot.gateway["mode"] != "pilot"
    flights = [a for a in state.attempts.values()
               if a.robot_id == robot_id and a.state != "rejected" and FLIGHT & set(a.goal["skills_allowed"])]
    return bool(flights) and not (flights[-1].state == "completed" and _proves(flights[-1].goal, "landed"))


def landing_of(state: MissionView, robot_id: str) -> str | None:
    """The task that can still bring this drone down: the landing that runs, else the first one that waits."""
    landings = [(task_id, rec) for task_id, rec in state.tasks.items()
                if rec.task["kind"] != "person" and rec.task["robot_id"] == robot_id and _proves(rec.task, "landed")]
    for task_id, rec in landings:
        attempt = state.attempts.get(rec.attempt_id or "")
        if rec.state == "running" and attempt and attempt.state in LIVE_ATTEMPT_STATES and not attempt.cancel_asked:
            return task_id
    return next((task_id for task_id, rec in landings if rec.state == "waiting"), None)


def final_landing(state: MissionView, mem: Memory) -> str | None:
    """The one task that may still go on after the row `ending`, until the checklist begins."""
    return state.landing if state.state == "ending" and CHECKLIST not in mem.waits else None


def watched(state: MissionView, fleet: Fleet, mem: Memory, task_id: str) -> bool:
    """A robot moves only while an app is open. The last landing goes on without one: the drone comes down anyway, only later."""
    return fleet.app_streams > 0 or task_id == final_landing(state, mem)


def _steps(state: MissionView, fleet: Fleet, mem: Memory, margins: Margins, mono: float) -> Iterator[Step]:
    wanted = wanted_session(state, mem)
    for robot_id, robot in fleet.robots.items():
        if robot.stream_open and robot.runtime_epoch is not None and robot.session_sent != wanted:
            yield SendSession(robot_id)
    if state.state == "ending":
        if final_landing(state, mem):
            yield from _land(state, fleet, mem, margins, mono, questions=False)
        yield CloseMission()
    if state.state == "fresh_look" and not state.looked:
        yield FreshLooks()
    planning = state.state == "planning" or (state.state == "fresh_look" and state.looked)
    if planning and not mem.planner_busy and state.ask is None:
        yield AskPlanner()
    if state.state == "executing":
        from . import aside  # it imports this module

        in_the_way = aside.next_robot(state, fleet, mem, margins, mono)
        if in_the_way:
            yield StepAside(in_the_way)
        yield from _attempts(state, mem, landings=False, rights=in_the_way is None)
        yield from _after(state, mem, landings=False)
        yield from _repairs(state, fleet, mem)
        if not any(note.startswith("record:") for note in mem.waits):  # track.on_tick tests the plan with the new record first
            yield from _starts(state, fleet, mem, margins, mono)
            yield from _show_stage(state, fleet, mem)
        yield from _end(state, fleet, mem)
    elif state.state == "recovering":  # rule L: the robots hold, but a flying drone still lands
        yield from _land(state, fleet, mem, margins, mono, questions=True)


def _land(state: MissionView, fleet: Fleet, mem: Memory, margins: Margins, mono: float, questions: bool) -> Iterator[Step]:
    """All that still happens while only a flying drone may move. Without `questions` nobody answers it any more."""
    yield from _attempts(state, mem, landings=True, questions=questions)
    yield from _after(state, mem, landings=True)
    landing = _landing(state, fleet)
    if landing and _may_send(state, fleet, mem, margins, mono, state.tasks[landing]):
        yield SendTask(landing)


def _attempts(state: MissionView, mem: Memory, landings: bool, rights: bool = True, questions: bool = True) -> Iterator[Step]:
    """Rows 5, 6 and 6a: what a live attempt waits for. Without `rights` another robot is next to move."""
    live = [a for a in state.attempts.values() if a.state in ("submitted", "working", "input_required") and a.receipt
            and not a.cancel_asked and _current(state, a) and (not landings or _proves(state.tasks[a.task_id].task, "landed"))]
    for attempt in live:
        if attempt.pre is None and _by_executive(attempt.goal.get("pre", [])):
            yield CheckBefore(attempt.attempt_id)
    for attempt in live:
        if rights and _wants_grant(state, mem, attempt):
            yield GiveGrants(attempt.attempt_id)
    for attempt in live if questions else ():
        asked = attempt.state == "input_required" and attempt.hand_up and attempt.hand_up["kind"] in ("retriable", "unsure")
        look = state.tasks.get(mem.hand_looks.get(attempt.attempt_id, ""))
        looking = look is not None and look.state in ("waiting", "running", "interrupted")
        if asked and not looking and f"handup:{attempt.attempt_id}" not in mem.waits:
            yield AnswerHandUp(attempt.attempt_id)


def _after(state: MissionView, mem: Memory, landings: bool) -> Iterator[Step]:
    """Rows 7, 8 and 9: what the end of an attempt leaves to do."""
    for task_id, rec in state.tasks.items():
        attempt = state.attempts.get(rec.attempt_id or "")
        if rec.state != "running" or attempt is None or attempt.state != "completed" or rec.proof is not None:
            continue
        if landings and not _proves(rec.task, "landed"):
            continue
        holds_motion = any(g.holder == attempt.attempt_id and g.resource == "motion" and g.state != "back" for g in state.grants.values())
        if not holds_motion and _by_executive(rec.task["success"] + rec.task.get("hold", [])):
            yield CheckAfter(task_id)
    if not landings:
        for grant in state.grants.values():
            if grant.resource == "mule_deck" and grant.state == "held" and _comes_back(state, grant):
                yield TakeDeck(grant.grant_id)
    for task_id in mem.claims:
        rec = state.tasks.get(task_id)
        if rec is None or rec.state in CLOSED:
            yield CloseClaim(task_id)


def _repairs(state: MissionView, fleet: Fleet, mem: Memory) -> Iterator[Step]:
    """Rows 10, 11 and 12."""
    if not mem.planner_busy and not motion_open(state):
        for task_id, rec in state.tasks.items():
            if _needs_recovery(state, rec) and not _lands_first(state, fleet, rec):
                yield Recover(task_id)
    if _arena_due(state) and not motion_open(state):
        yield CheckArena()
    for task_id, rec in state.tasks.items():
        if rec.task["kind"] == "person" and rec.state == "running" and rec.done_at is not None:
            yield CheckPerson(task_id)


def _starts(state: MissionView, fleet: Fleet, mem: Memory, margins: Margins, mono: float) -> Iterator[Step]:
    """Rows 13 and 14: the next person step and the next goal."""
    landing = _landing(state, fleet)
    forced = landing if landing and (state.ending_reason or any(
        _needs_recovery(state, rec) and _lands_first(state, fleet, rec) for rec in state.tasks.values())) else None
    if forced and _may_send(state, fleet, mem, margins, mono, state.tasks[forced]):
        yield SendTask(forced)
    if not _robots_ready(state, fleet, margins, mono):
        return
    waiting = [(task_id, rec) for task_id, rec in _ready(state) if not _only_previewed(state, rec) or task_id == landing]
    shown = any(rec.task["kind"] == "person" and rec.state == "running" for rec in state.tasks.values())
    for task_id, rec in waiting:  # rule P: one person step at a time, in plan order
        if rec.task["kind"] == "person" and not shown and not motion_open(state):  # nobody walks in while a robot may move
            yield ShowPerson(task_id)
            break
    for task_id, rec in waiting:
        if rec.task["kind"] != "person" and task_id != forced and _may_send(state, fleet, mem, margins, mono, rec):
            yield SendTask(task_id)


def _show_stage(state: MissionView, fleet: Fleet, mem: Memory) -> Iterator[Step]:
    """The stages that the lead said yes to are over, and the next one needs a yes of its own."""
    recs, ready = state.tasks.values(), _ready(state)
    if not ready or not all(_only_previewed(state, rec) for _, rec in ready) or state.ending_reason or mem.planner_busy:
        return
    if _landing(state, fleet) or _arena_due(state) or any(rec.state == "running" or _needs_recovery(state, rec) for rec in recs):
        return
    if not _rights_out(state) and not any(counts_live(fleet, mem, attempt) for attempt in state.attempts.values()):
        yield NextStage()


def _ready(state: MissionView) -> list[tuple[str, TaskRec]]:
    return [(task_id, rec) for task_id, rec in state.tasks.items() if rec.state == "waiting" and may_run(state, task_id)]


def _only_previewed(state: MissionView, rec: TaskRec) -> bool:
    """The task belongs to a stage that the plan only previews, and the approval does not let such a stage start by itself."""
    stages = state.plan["stages"] if state.plan and "next_stage" not in state.allow else []
    return any(stage["preview"] and stage["stage"] == rec.task["stage"] for stage in stages)


def _end(state: MissionView, fleet: Fleet, mem: Memory) -> Iterator[Step]:
    """Row 15."""
    if not state.tasks or mem.planning_for == THE_GOAL or _rights_out(state):
        return
    if any(counts_live(fleet, mem, attempt) for attempt in state.attempts.values()):
        return
    if over(state):
        yield BeginEnding(state.ending_reason or "done")
    elif state.ending_reason and not _landing(state, fleet) and not any(
            rec.state == "running" or rec.state == "waiting" and may_run(state, task_id) for task_id, rec in state.tasks.items()):
        yield BeginEnding(state.ending_reason)


def _current(state: MissionView, attempt: AttemptRec) -> bool:
    rec = state.tasks.get(attempt.task_id)
    return rec is not None and rec.attempt_id == attempt.attempt_id


def _by_executive(checks: list[dict]) -> bool:
    return any(check["prover"] == "executive" for check in checks)


def _proves(task: dict, pred: str) -> bool:
    return any(check["pred"] == pred for check in task.get("success", []))


def _rights_out(state: MissionView) -> bool:
    """A right is still to come back. After a set-down that is not proved the deck stays with its robot, because the box may still
    hang over it. Only the next set-down or the end takes it over, so waiting for it here would never end."""
    return any(grant.state == "revoking" or grant.state == "held" and (grant.resource != "mule_deck" or _comes_back(state, grant))
               for grant in state.grants.values())


def _comes_back(state: MissionView, deck: GrantRec) -> bool:
    """The set-down is proved, so nothing hangs over the deck any more."""
    holder = state.attempts.get(deck.holder)
    rec = state.tasks.get(holder.task_id) if holder else None
    return rec is not None and rec.attempt_id == deck.holder and _placed(state, rec)


def _placed(state: MissionView, rec: TaskRec) -> bool:
    """The box is proved to be on the deck: by the place task itself, or by an extra look after it."""
    task_id = rec.task["task_id"]
    return rec.state == "done" and not rec.open_checks or any(
        other.state == "done" and check["pred"] == "on" and check["fresh"].get("after_task") == task_id
        for other in state.tasks.values() for check in other.task.get("success", []))


def _wants_grant(state: MissionView, mem: Memory, attempt: AttemptRec) -> bool:
    if attempt.pre != "proved" and (attempt.pre is not None or _by_executive(attempt.goal.get("pre", []))):
        return False
    grants = [grant for grant in state.grants.values() if grant.holder == attempt.attempt_id]
    missing = [need for need in attempt.goal["needs"] if not any(g.resource == need and g.state != "back" for g in grants)]
    if not missing:
        return False
    if attempt.state == "working":  # only when the Executive took the right for a while; an agent that gave it back gets none
        return mem.waits.get(f"taken:{attempt.attempt_id}") == len(grants)  # leases.note_taken
    return attempt.state == "submitted" or bool(attempt.hand_up) and attempt.hand_up["kind"] == "awaiting_grant"


def _proof_failed(state: MissionView, rec: TaskRec) -> bool:
    attempt = state.attempts.get(rec.attempt_id or "")
    proofs = [proof for proof in (rec.proof, attempt.agent_proof if attempt else None) if proof]
    return any(result["verdict"] == "failed" for proof in proofs for result in [proof, *proof["checks"]])


def _left_to_look(state: MissionView, rec: TaskRec) -> bool:
    """An unproven task whose planned look still waits or has run: the look's own end decides what comes next."""
    if rec.reason != "PROOF_FAILED" or _proof_failed(state, rec):
        return False
    task_id = rec.task["task_id"]
    return any(other.task.get("only_if_unproven") == task_id and other.state != "skipped" for other in state.tasks.values())


def _needs_recovery(state: MissionView, rec: TaskRec) -> bool:
    return rec.state == "failed" and not rec.recovered and not _left_to_look(state, rec)


def over(state: MissionView) -> bool:
    """Every task has ended, and nothing of what failed is left to decide."""
    return bool(state.tasks) and all(rec.state in ("done", "skipped") or _closed_failure(state, rec) for rec in state.tasks.values())


def _closed_failure(state: MissionView, rec: TaskRec) -> bool:
    return rec.state == "failed" and (rec.recovered or _left_to_look(state, rec))


def _landing(state: MissionView, fleet: Fleet) -> str | None:
    """The waiting task that brings down a drone that is in the air."""
    for task_id, rec in state.tasks.items():
        if rec.state == "waiting" and rec.task["kind"] != "person" and _proves(rec.task, "landed") and in_air(fleet, rec.task["robot_id"]):
            return task_id
    return None


def _lands_first(state: MissionView, fleet: Fleet, rec: TaskRec) -> bool:
    """Rule L: the question to the lead waits for the landing, and so does the planner's work after the last look: nothing is left
    to see from up there. An empty search is written at once."""
    if rec.reason == "OBJECT_NOT_FOUND" and _proves(rec.task, "located"):
        return False
    if _landing(state, fleet) is None:
        return False
    from . import recovery  # package `recovery`; needed only when a failure meets a flying drone

    attempt = state.attempts.get(rec.attempt_id or "")
    outcome = recovery.decide(state, rec, attempt, False)
    return outcome.action == "ask" or (outcome.action, outcome.klass) == ("replan", "unknown_outcome")


def _arena_due(state: MissionView) -> bool:
    return any(_needs_arena(state, rec) for rec in state.tasks.values() if rec.state == "waiting")


def _needs_arena(state: MissionView, rec: TaskRec) -> bool:
    """The task needs a check of the floor that was not made yet."""
    for check in rec.task.get("pre", []):
        if check["pred"] != "arena_ok":
            continue
        before = state.tasks.get(check["fresh"].get("after_task") or "")
        if before is None:
            if state.arena is None and "after_task" not in check["fresh"]:
                return True
        elif before.state == "done" and (state.arena is None or state.arena["made_at"] < _end_of(state, before)):
            return True
    return False


def _end_of(state: MissionView, rec: TaskRec) -> float:
    attempt = state.attempts.get(rec.attempt_id or "")
    return attempt.state_at if attempt else rec.done_at or 0.0


def _robots_ready(state: MissionView, fleet: Fleet, margins: Margins, mono: float) -> bool:
    """Rule R: before the first step after an approval every robot of the plan is ready, or a person step brings it."""
    plan = state.plan or {"plan_version": 0, "tasks": []}
    ids = {task["task_id"] for task in plan["tasks"]}
    began = any(attempt.plan_version == plan["plan_version"] for attempt in state.attempts.values())
    began = began or any(rec.shown_at is not None for task_id, rec in state.tasks.items() if task_id in ids)
    if began:
        return True
    covered = {robot_id for task in plan["tasks"] if task["kind"] == "person" and task["person"]["step"] in COVERING
               and state.tasks[task["task_id"]].state in ("waiting", "running") for robot_id in task["person"].get("about", [])}
    robots = {task["robot_id"] for task in plan["tasks"] if task["kind"] != "person"}
    return all(fleet.ready(robot_id, mono, margins) is None for robot_id in sorted(robots - covered))


def _may_send(state: MissionView, fleet: Fleet, mem: Memory, margins: Margins, mono: float, rec: TaskRec) -> bool:
    """Rule S, without the digest: `dispatch.send_task` computes that and voids the approval itself."""
    robot_id = rec.task["robot_id"]
    if any(counts_live(fleet, mem, attempt) for attempt in state.attempts.values()) or motion_open(state):
        return False
    if rec.task["task_id"] == mem.planning_for:  # the planner changes the plan because of this task
        return False
    if any(grant.state == "revoking" for grant in state.grants.values()):  # the deck: the mule drives after the row "released"
        return False
    if _needs_arena(state, rec):  # the check of the floor may still wait for a fresh view
        return False
    if not watched(state, fleet, mem, rec.task["task_id"]) or fleet.ready(robot_id, mono, margins) is not None:
        return False
    robot, shape = fleet.robots[robot_id], shapes.shape_of(rec.task)
    if robot.package is None or shape is None:
        return False
    if shape.name in shapes.TO_PLACE and _arena_due(state):  # a person may have to move boxes, and not under a drone in the air
        return False
    return shape.robot_skill in cards.card(robot.record, robot.package, robot.heartbeat).skills
