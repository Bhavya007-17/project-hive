"""Every input of the engine is one of these events, put into one queue."""

import asyncio
from dataclasses import dataclass

Reply = asyncio.Future | None


@dataclass(frozen=True)
class Event:
    """Base of all events."""


@dataclass(frozen=True)
class Tick(Event):
    """The engine's timer, every rules.TICK_S."""


@dataclass(frozen=True)
class StartMission(Event):
    request: dict
    reply: Reply = None


@dataclass(frozen=True)
class AnswerQuestion(Event):
    answer: dict
    reply: Reply = None


@dataclass(frozen=True)
class Message(Event):
    message: dict
    reply: Reply = None


@dataclass(frozen=True)
class Approve(Event):
    approval: dict
    reply: Reply = None


@dataclass(frozen=True)
class Suspend(Event):
    act: dict
    reply: Reply = None


@dataclass(frozen=True)
class Resume(Event):
    act: dict
    reply: Reply = None


@dataclass(frozen=True)
class End(Event):
    act: dict
    reply: Reply = None


@dataclass(frozen=True)
class StepDone(Event):
    task_id: str
    act: dict
    reply: Reply = None


@dataclass(frozen=True)
class StepCannot(Event):
    task_id: str
    act: dict
    reply: Reply = None


@dataclass(frozen=True)
class HandUpAnswer(Event):
    attempt_id: str
    answer: dict
    reply: Reply = None


@dataclass(frozen=True)
class ReleaseLease(Event):
    resource: str
    act: dict
    reply: Reply = None


@dataclass(frozen=True)
class LeaseAsk(Event):
    request: dict
    reply: Reply = None


@dataclass(frozen=True)
class LeaseRenew(Event):
    grant_id: str
    reply: Reply = None


@dataclass(frozen=True)
class LeaseBack(Event):
    grant_id: str
    reply: Reply = None


@dataclass(frozen=True)
class ViewAsk(Event):
    request: dict
    reply: Reply = None


@dataclass(frozen=True)
class FrameAsk(Event):
    mission_id: str
    observation_id: str
    reply: Reply = None


@dataclass(frozen=True)
class AppStreams(Event):
    count: int


@dataclass(frozen=True)
class AgentHello(Event):
    robot_id: str
    hello: dict


@dataclass(frozen=True)
class AgentStatus(Event):
    robot_id: str
    status: dict


@dataclass(frozen=True)
class AgentProof(Event):
    robot_id: str
    proof: dict


@dataclass(frozen=True)
class AgentBeat(Event):
    robot_id: str
    heartbeat: dict


@dataclass(frozen=True)
class AgentBye(Event):
    robot_id: str
    bye: dict


@dataclass(frozen=True)
class AgentStream(Event):
    robot_id: str
    is_open: bool


@dataclass(frozen=True)
class GatewayState(Event):
    robot_id: str
    state: dict


@dataclass(frozen=True)
class GatewayStream(Event):
    robot_id: str
    is_open: bool


@dataclass(frozen=True)
class RobotRecord(Event):
    record: dict


@dataclass(frozen=True)
class ComposerStream(Event):
    is_open: bool


@dataclass(frozen=True)
class WorldChange(Event):
    change: dict


@dataclass(frozen=True)
class WorldObservation(Event):
    observation: dict


@dataclass(frozen=True)
class WorldView(Event):
    view: dict


@dataclass(frozen=True)
class RobotPose(Event):
    pose: dict


@dataclass(frozen=True)
class PlannerDone(Event):
    gen: int
    result: object  # PlannerResult


@dataclass(frozen=True)
class ModelChecked(Event):
    slot: dict


@dataclass(frozen=True)
class HandUpModelDone(Event):
    attempt_id: str
    result: str  # answered | passed | quiet
    answer: dict | None = None


@dataclass(frozen=True)
class CloseDone(Event):
    answer: dict
