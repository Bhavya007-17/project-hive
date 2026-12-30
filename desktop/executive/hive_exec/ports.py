"""The interfaces to everything outside the engine. Each has one real class (links/) and one fake (testing/fakes.py).

All messages are plain dicts of the shared pages.
"""

from collections.abc import Callable
from typing import Protocol

from hive_common.model_types import ModelAnswer, ModelAsk

from .events import Event

Put = Callable[[Event], None]


class AgentsPort(Protocol):
    async def start(self, robot_ids: list[str], put: Put) -> None:
        """Opens GET /v1/events of each agent."""

    async def stop(self) -> None: ...

    async def put_attempt(self, robot_id: str, goal: dict) -> dict:
        """Returns the status. Raises AgentUnreachable or AgentConflict."""

    async def get_attempt(self, robot_id: str, attempt_id: str) -> tuple[dict | None, dict | None]:
        """Returns the status and the proof."""

    async def live_attempts(self, robot_id: str, mission_id: str) -> list[dict]: ...

    async def cancel(self, robot_id: str, cancel: dict) -> dict:
        """Returns hive.cancel_answer/v1."""

    async def answer(self, robot_id: str, answer: dict) -> None: ...

    async def put_grant(self, robot_id: str, grant: dict) -> None: ...

    async def revoke(self, robot_id: str, grant_id: str) -> None: ...

    async def put_session(self, robot_id: str, session: dict) -> None: ...


class GatewaysPort(Protocol):
    async def start(self, robot_ids: list[str], put: Put) -> None:
        """GET /v1/feed of each gateway, event "state"."""

    async def stop(self) -> None: ...

    async def stop_robot(self, robot_id: str, request: dict) -> None:
        """hive.stop_request/v1. Used only for app_gone and drone_down."""


class ComposerPort(Protocol):
    async def start(self, put: Put) -> None:
        """GET /api/composer/events, event "robot"."""

    async def stop(self) -> None: ...

    async def robots(self) -> list[dict]:
        """hive.robot_record/v1 of every robot. Raises OSError when the Composer is down."""

    async def package(self, robot_id: str, version: int) -> dict:
        """hive.package/v1."""


class WorldPort(Protocol):
    async def start(self, put: Put) -> None:
        """Opens the topics: changes, robot_poses, observations, views."""

    async def stop(self) -> None: ...

    async def call(self, service: str, request: dict) -> dict:
        """`service` is the last part of the name ("query", "propose_pose", ...). The request and the answer have
        exactly the fields of the .srv file. A ROS time is a float (seconds, UTC); a JSON text field is already
        read into dicts. Raises WorldDown after rules.WORLD_TIMEOUT_S; close_mission may take rules.CLOSE_TIMEOUT_S."""

    def publish_row(self, row: dict) -> None:
        """Publishes a log row on /hive/executive/events (std_msgs/String)."""

    def snapshot(self) -> None:
        """Saves the raw camera and LiDAR data of the last minute (/hive_rec_snapshot/snapshot). Sent, not waited for."""


class SlotsPort(Protocol):
    def slot(self, job: str, robot_id: str | None = None) -> dict | None:
        """hive.model_slot/v1."""

    def all(self) -> list[dict]: ...


class ModelsPort(Protocol):
    async def ask(self, ask: ModelAsk) -> ModelAnswer: ...
