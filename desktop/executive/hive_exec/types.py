"""The state of the Executive: the mission as a fold of its log, what is known about the robots, and the engine's notes.

Messages are plain dicts of the shared pages. These classes hold state only; no class here is a message.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from .ids import parse_attempt_id
from .margins import Margins

LIVE_ATTEMPT_STATES = ("submitted", "working", "input_required", "unknown")


@dataclass
class AttemptRec:
    attempt_id: str
    task_id: str
    robot_id: str
    plan_version: int
    kind: str  # task | observe
    goal: dict  # hive.goal/v1 as sent
    sent_at: float  # `at` of the dispatch_intent row; the anchor "goal_sent"
    receipt: bool = False  # a status "submitted" or later came
    state: str = "submitted"  # list attempt_state
    state_at: float = 0.0  # `at` of that status
    worked_at: float | None = None  # `at` of its first status "working"; the anchor of an observe that has not arrived
    reason: str | None = None
    hand_up: dict | None = None
    pre: str | None = None  # verdict of the Executive's before-check: proved | unproven | None
    agent_proof: dict | None = None  # hive.proof/v1 of the agent
    cancel_asked: bool = False
    cancel_reason: str | None = None  # PRECONDITION_MISSING, HANDOFF_BROKEN or PATH_BLOCKED
    lost: bool = False  # was "unknown" once


@dataclass
class GrantRec:
    grant_id: str
    resource: str
    robot_id: str
    holder: str
    given_at: float
    expires_mono_s: float | None = None
    state: str = "held"  # held | revoking | back


@dataclass
class TaskRec:
    task: dict  # the task of the newest approved plan that holds it
    state: str = "waiting"  # list task_state
    attempt_id: str | None = None  # newest attempt; for a person step only used in its proof
    reason: str | None = None
    proof: dict | None = None  # the Executive's newest proof after the task
    shown_at: float | None = None  # person step: row person_step
    done_at: float | None = None  # person step: the click on Done; the anchor "person_done"
    done_by: str | None = None
    recovered: bool = False  # a row "recovery" for its last failure exists
    open_checks: list[dict] = field(default_factory=list)  # unproven checks that a planned look will settle


@dataclass
class MissionView:
    """The fold. Read-only for everybody except fold.py."""

    last_event: int = 0
    mission_id: str | None = None
    state: str | None = None  # list mission_state; None: no mission
    request: dict | None = None
    words: str = ""
    started_at: float = 0.0
    ended_at: float | None = None
    began: bool = False  # a robot got a task or a person was asked for a step, under any plan
    mission_epoch: int = 0  # 1 at mission_created, +1 with every row "suspended"
    question: dict | None = None
    rounds: int = 0
    answers: list[dict] = field(default_factory=list)
    messages: list[dict] = field(default_factory=list)  # operator messages that no plan has used yet
    plan: dict | None = None  # newest approved plan
    approval: dict | None = None  # its approval
    proposed: dict | None = None  # plan that waits for approval
    back_state: str | None = None  # state before the proposal, for a rejected change
    goal_pins: list[dict] | None = None  # goal_checks of the first approved plan
    tasks: dict[str, TaskRec] = field(default_factory=dict)  # in the order shown to the app
    attempts: dict[str, AttemptRec] = field(default_factory=dict)
    grants: dict[str, GrantRec] = field(default_factory=dict)
    grant_count: dict[str, int] = field(default_factory=dict)  # resource -> highest number used
    arena: dict | None = None  # newest hive.arena_report/v1
    target: str | None = None  # box_17, once "bound" is proved
    budgets: dict[str, int] = field(default_factory=dict)  # M-budget-look-again, -look-repeat, -reorder -> left
    allow: tuple[str, ...] = ()  # envelope classes of the newest approval by a person
    ask: dict | None = None  # what the lead must decide
    suspend_cause: str | None = None
    suspend_robot_id: str | None = None
    agents_suspended: bool = False  # True from "suspended" to the next approval
    looked: bool = False  # row fresh_look seen since Resume
    resumed_at: float = 0.0  # `at` of the newest row resume_requested; evidence must be newer
    ending_reason: str | None = None
    landing: str | None = None  # task that still brings the drone down after the row `ending`
    end: dict | None = None

    def live_attempt(self, robot_id: str | None = None) -> AttemptRec | None:
        """The first attempt that may still be running: submitted, working, input_required or unknown."""
        for attempt in self.attempts.values():
            if attempt.state in LIVE_ATTEMPT_STATES and robot_id in (None, attempt.robot_id):
                return attempt
        return None

    def held(self, resource: str) -> GrantRec | None:
        for grant in self.grants.values():
            if grant.resource == resource and grant.state in ("held", "revoking"):
                return grant
        return None

    def next_attempt_number(self, task_id: str) -> int:
        """One above the highest number used for the task under the newest approved plan version."""
        version = self.plan["plan_version"] if self.plan else 0
        numbers = [number for _, v, task, number in map(parse_attempt_id, self.attempts) if task == task_id and v == version]
        return max(numbers, default=0) + 1


@dataclass
class RobotNow:
    """The newest facts about one robot. Not in the log."""

    robot_id: str
    record: dict | None = None  # hive.robot_record/v1
    package: dict | None = None  # hive.package/v1
    heartbeat: dict | None = None
    heartbeat_mono: float = 0.0
    gateway: dict | None = None
    gateway_mono: float = 0.0
    pose: dict | None = None  # RobotPose message as a dict
    still_mono: float | None = None  # steady time since which every feed is below M-still and M-still-yaw; None: it moves
    runtime_epoch: str | None = None
    hello_grants: frozenset[str] = frozenset()  # rights named in the hello of this run
    stream_open: bool = False
    stream_lost_mono: float | None = None
    session_sent: tuple | None = None  # (mission_id, mission_epoch, suspended); None again at every hello


@dataclass
class Fleet:
    robots: dict[str, RobotNow] = field(default_factory=dict)
    composer_ok: bool = False
    app_streams: int = 0
    app_gone_mono: float | None = 0.0

    def latched(self, robot_id: str) -> bool:
        robot = self.robots.get(robot_id)
        return bool(robot and robot.gateway and robot.gateway.get("latched"))

    def failed_check(self, robot_id: str) -> str | None:
        """What the robot's own agent says about a model that did not pass its check; None when it names none."""
        beat = self.robots[robot_id].heartbeat or {}
        for check in beat.get("model_checks", []):
            if not check["passed"]:
                return f"The newest model check of {robot_id} failed: {check.get('words', 'no reason given')}"
        return None

    def ready(self, robot_id: str, now_mono: float, margins: Margins) -> str | None:
        """None when the robot may get a task; else one plain sentence that says why not."""
        robot = self.robots.get(robot_id)
        if robot is None or robot.record is None:
            return f"{robot_id} is not known to the Composer."
        record = robot.record
        if record["state"] != "live":
            return f"{robot_id} is not live yet; its state is {record['state']}."
        if record.get("no_commands"):
            return f"{robot_id} may only be read: it takes no commands."
        gateway = robot.gateway
        if gateway is None:
            return f"The gateway of {robot_id} has sent no state yet."
        if gateway["link"]["state"] != "ok":
            return f"The link to {robot_id} is {gateway['link']['state']}."
        if gateway["latched"]:
            return f"{robot_id} is stopped and must be re-armed first."
        beat = robot.heartbeat
        if beat is None:
            return f"The agent of {robot_id} has sent no heartbeat yet."
        mode = gateway["mode"] if gateway["mode"] != "agent" else beat["mode"]
        if mode != "agent":
            return f"{robot_id} is not under its agent: its mode is {mode}."
        silent_s = now_mono - robot.heartbeat_mono
        if silent_s >= margins.number("M-agent-silent", robot_id):
            return f"The agent of {robot_id} has been silent for {silent_s:.0f} s."
        if failed := self.failed_check(robot_id):
            return failed
        if beat["model_state"] == "quiet":
            return f"The model of {robot_id} does not answer."
        drone = gateway.get("drone")
        if drone and drone["landed_state"] == "on_ground":
            if not drone["failsafes_fit"]:
                return f"The failsafes of {robot_id} do not fit: {', '.join(drone['misfits']) or 'not reported'}."
            if drone.get("preflight_ok") is not True:
                return f"The preflight check of {robot_id} is not passed: {', '.join(drone.get('preflight_blocked', [])) or 'not reported'}."
        return None


THE_GOAL = "the goal"  # Memory.planning_for: every task is over, and the planner looks for the missing proof of the goal


@dataclass
class Memory:
    """The engine's notes. A restart may lose them."""

    executive_epoch: str = ""
    planner_gen: int = 0
    planner_busy: bool = False
    planner_test_due: bool = False  # the mission started or goes on: the models get their test steps before the planner's next question
    planning_for: str | None = None  # task whose failure the running planning job repairs, or THE_GOAL; None: a normal plan
    draft: dict | None = None  # newest accepted plan_draft, for the preview comparison
    findings: list[str] = field(default_factory=list)  # what the last failed plan check said
    poses: dict[str, dict] = field(default_factory=dict)  # task_id -> PlaceOption in use
    claims: dict[str, dict] = field(default_factory=dict)  # task_id -> Plan message written to the world
    waits: dict[str, float] = field(default_factory=dict)  # name -> steady time a wait began
    end_points: dict[str, dict] = field(default_factory=dict)
    closing: bool = False
    close_answer: dict | None = None
    composer_grant: dict | None = None  # hive.grant/v1 of a calibration
    changes_seq: int = 0  # newest number of /hive/world/changes
    last_match: dict | None = None  # newest hive.match/v1 read
    last_looks: list[dict] = field(default_factory=list)  # the `looks` of that answer
    tried: dict[str, float] = field(default_factory=dict)  # name of a step that must wait -> steady time of the last try
    observations: dict[str, dict] = field(default_factory=dict)  # observation_id -> hive.observation/v1, from the topic
    pictures: dict[str, str] = field(default_factory=dict)  # picture_id -> file, from the topic /hive/world/views
    zones: list[dict] = field(default_factory=list)  # hive.zone answers of get_zone
    map_session: str | None = None  # from open_mission; after a restart from the newest pose_goal in the log
    replies: dict[str, Any] = field(default_factory=dict)  # act_id, message_id, ... -> reply already given
    hand_looks: dict[str, str] = field(default_factory=dict)  # attempt that asked -> task_id of the look sent for its question
    model_versions: dict[tuple[str, str], str] = field(default_factory=dict)  # (robot, job) -> version already logged


@dataclass(frozen=True)
class Card:
    """What a robot can do, made by cards.card."""

    robot_id: str
    body: str  # body of hive.package/v1, for example "multirotor"
    skills: frozenset[str]  # state "tested", not paused, not in the heartbeat's skills_off
    streams: dict[str, dict]
    package_hash: str
    version: int
    package: dict


@dataclass(frozen=True)
class Shape:
    """A kind of task. The table is in shapes.py."""

    name: str
    robot_skill: str  # the skill a robot must have
    skills_allowed: tuple[str, ...]
    slow_after_s: int
    pre: Callable[..., list[dict]]
    hold: Callable[..., list[dict]]
    needs: tuple[str, ...] = ("motion",)
    stage: int = 2
    pose: str | None = None
    why: str | None = None
    handoff: bool = False


@dataclass(frozen=True)
class ValidateFacts:
    zones: frozenset[str]
    objects: frozenset[str]
    done: dict[str, dict]  # finished tasks of the mission: task_id -> task
    goal_pins: list[dict] | None
    margins: Margins
    target_known: bool
    drone_flying: bool
    box_place: str  # floor | gripper | deck | home | unknown: a grip was stopped, and nothing says whether the jaws have the box
    closed_on: str | None = None  # the robot whose jaws report the box while no look has proved the grip
    pilot_used: bool = False  # a flight has begun since the safety pilot last said ready
    begun: frozenset[str] = frozenset()  # tasks that have an attempt: a check may count from one of them, also when it failed
    running: frozenset[str] = frozenset()  # tasks under way: whether they may begin is no question any more
    outdated: frozenset[str] = frozenset()  # finished tasks that no longer say where the robots stand: one of them drove off, or the box is lost


@dataclass(frozen=True)
class PlanFrame:
    mission_id: str
    plan_version: int
    made_at: float
    words: str
    margins_version: str
    zones_hash: str
    planner: str
    agent_models: list[str]


@dataclass(frozen=True)
class PlannerResult:
    kind: str  # draft | quiet | findings | too_big | check_failed | robot_check_failed
    draft: dict | None = None
    plan: dict | None = None
    findings: tuple[str, ...] = ()
    model_id: str = ""


@dataclass(frozen=True)
class Outcome:
    reason: str
    klass: str  # list recovery_class
    action: str  # look | replan | reorder | ask | end | suspend
    envelope_class: str | None
    words: str
