"""Fake ports. Each keeps every call in `calls`, in order, and answers from a table that the test fills.

Every message that a fake takes or gives goes through hive_common.pages.check, so a test cannot pass with a bad page.
"""

from collections.abc import Callable
from typing import Any

from hive_common import pages
from hive_common.model_types import ModelAnswer, ModelAsk

from .. import rules
from ..clock import FakeClock
from ..errors import AgentConflict, AgentUnreachable, WorldDown
from ..ports import Put
from . import build

SRV = pages.FOLDER / "perception" / "srv"
SERVICES = {"query": "Query", "get_view": "GetView", "can_see": "CanSee", "free_spot": "FreeSpot", "coverage": "Coverage",
            "propose_pose": "ProposePose", "write_plan": "WritePlan", "match": "Match", "run_filter": "RunFilter",
            "watch": "Watch", "since": "Since", "observe": "Observe", "open_mission": "OpenMission",
            "close_mission": "CloseMission"}
_ZERO = {"string": "", "bool": False, "Time": 0.0, "Answer": None}


class _Fake:
    def __init__(self) -> None:
        self.calls: list[tuple] = []
        self.put: Put | None = None

    def _note(self, *call: Any) -> None:
        self.calls.append(call)


class FakeAgents(_Fake):
    """Answers put_attempt with the status in `statuses[attempt_id]`, else "submitted"."""

    def __init__(self) -> None:
        super().__init__()
        self.statuses: dict[str, dict] = {}
        self.attempts: dict[tuple[str, str], tuple[dict | None, dict | None]] = {}  # (robot, attempt) -> status, proof
        self.live: dict[str, list[dict]] = {}  # robot -> statuses
        self.cancel_answers: dict[str, dict] = {}  # attempt_id -> hive.cancel_answer/v1
        self.conflicts: set[str] = set()  # attempt ids that an agent refuses: same id, other goal
        self.broken: set[str] = set()

    def break_(self, robot_id: str) -> None:
        self.broken.add(robot_id)

    def fix(self, robot_id: str) -> None:
        self.broken.discard(robot_id)

    def _reach(self, robot_id: str) -> None:
        if robot_id in self.broken:
            raise AgentUnreachable(f"{robot_id} does not answer.")

    async def start(self, robot_ids: list[str], put: Put) -> None:
        self._note("start", robot_ids)
        self.put = put

    async def stop(self) -> None:
        self._note("stop")

    async def put_attempt(self, robot_id: str, goal: dict) -> dict:
        self._note("put_attempt", robot_id, goal)
        pages.check(goal, "hive.goal/v1")
        self._reach(robot_id)
        if goal["attempt_id"] in self.conflicts:
            raise AgentConflict(goal["attempt_id"])
        reply = self.statuses.get(goal["attempt_id"]) or build.status(goal["attempt_id"], "submitted", robot_id=robot_id)
        return pages.check(reply, "hive.status/v1")

    async def get_attempt(self, robot_id: str, attempt_id: str) -> tuple[dict | None, dict | None]:
        self._note("get_attempt", robot_id, attempt_id)
        self._reach(robot_id)
        status, proof = self.attempts.get((robot_id, attempt_id), (None, None))
        if status:
            pages.check(status, "hive.status/v1")
        if proof:
            pages.check(proof, "hive.proof/v1")
        return status, proof

    async def live_attempts(self, robot_id: str, mission_id: str) -> list[dict]:
        self._note("live_attempts", robot_id, mission_id)
        self._reach(robot_id)
        return [pages.check(s, "hive.status/v1") for s in self.live.get(robot_id, [])]

    async def cancel(self, robot_id: str, cancel: dict) -> dict:
        self._note("cancel", robot_id, cancel)
        pages.check(cancel, "hive.cancel/v1")
        self._reach(robot_id)
        reply = self.cancel_answers.get(cancel["attempt_id"]) or {
            "schema": "hive.cancel_answer/v1", "cancel_id": cancel["cancel_id"], "attempt_id": cancel["attempt_id"],
            "result": "canceling"}
        return pages.check(reply, "hive.cancel_answer/v1")

    async def answer(self, robot_id: str, answer: dict) -> None:
        self._note("answer", robot_id, answer)
        pages.check(answer, "hive.answer/v1")
        self._reach(robot_id)

    async def put_grant(self, robot_id: str, grant: dict) -> None:
        self._note("put_grant", robot_id, grant)
        pages.check(grant, "hive.grant/v1")
        self._reach(robot_id)

    async def revoke(self, robot_id: str, grant_id: str) -> None:
        self._note("revoke", robot_id, grant_id)
        self._reach(robot_id)

    async def put_session(self, robot_id: str, session: dict) -> None:
        self._note("put_session", robot_id, session)
        pages.check(session, "hive.session/v1")
        self._reach(robot_id)


class FakeGateways(_Fake):
    async def start(self, robot_ids: list[str], put: Put) -> None:
        self._note("start", robot_ids)
        self.put = put

    async def stop(self) -> None:
        self._note("stop")

    async def stop_robot(self, robot_id: str, request: dict) -> None:
        self._note("stop_robot", robot_id, request)
        pages.check(request, "hive.stop_request/v1")


class FakeComposer(_Fake):
    """`records` are the robots it lists; `packages` hold a package by (robot, version), else build.package."""

    def __init__(self) -> None:
        super().__init__()
        self.records: list[dict] = []
        self.packages: dict[tuple[str, int], dict] = {}
        self.down = False

    async def start(self, put: Put) -> None:
        self._note("start")
        self.put = put

    async def stop(self) -> None:
        self._note("stop")

    async def robots(self) -> list[dict]:
        self._note("robots")
        if self.down:
            raise OSError("The Composer does not answer.")
        return [pages.check(r, "hive.robot_record/v1") for r in self.records]

    async def package(self, robot_id: str, version: int) -> dict:
        self._note("package", robot_id, version)
        if self.down:
            raise OSError("The Composer does not answer.")
        return pages.check(self.packages.get((robot_id, version)) or build.package(robot_id), "hive.package/v1")


def _fields(part: str) -> list[tuple[str, str]]:
    """(type, name) of each field of one half of a .srv file."""
    found = []
    for line in part.splitlines():
        line = line.split("#")[0].strip()
        if line:
            type_, name = line.split()[:2]
            found.append((type_, name))
    return found


def srv_fields(service: str) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """The request and the response fields of a service, read from its .srv file."""
    request, response = (SRV / f"{SERVICES[service]}.srv").read_text("utf-8").split("\n---\n")
    return _fields(request), _fields(response)


def _zero(type_: str) -> Any:
    if type_.endswith("[]"):
        return []
    kind = type_.rsplit("/", 1)[-1]
    if kind in _ZERO:
        return _ZERO[kind]
    if kind.startswith(("float", "uint", "int")):
        return 0
    return {}


class FakeWorld(_Fake):
    """Answers a call from `answers[service]`: a function of the request, or a list that is used in order, the last one
    again and again. What a test gives is laid over the default answer: every field of the .srv file, empty, and a head with
    code ok. A request that lacks a field of its .srv file, or has one more, is refused."""

    def __init__(self, mission_id: str = "m12", map_session: str = "m12.s1", clock: FakeClock | None = None) -> None:
        super().__init__()
        self.mission_id = mission_id
        self.map_session = map_session
        self.clock = clock or FakeClock()
        self.answers: dict[str, list[dict] | Callable[[dict], dict]] = {}
        self.rows: list[dict] = []
        self.down = False

    async def start(self, put: Put) -> None:
        self._note("start")
        self.put = put

    async def stop(self) -> None:
        self._note("stop")

    def default(self, service: str) -> dict:
        head = {"code": "ok", "sentence": "", "mission_id": self.mission_id, "map_session": self.map_session,
                "store_version": 0, "answered_at": self.clock.now()}
        reply = {name: head if type_ == "Answer" else _zero(type_) for type_, name in srv_fields(service)[1]}
        if service == "match":
            reply["match"] = {}
        return reply

    async def call(self, service: str, request: dict) -> dict:
        self._note("call", service, request)
        wanted = {name for _, name in srv_fields(service)[0]}
        if set(request) != wanted:
            raise ValueError(f"The request for {service} has {sorted(set(request) ^ wanted)} wrong; the .srv file has {sorted(wanted)}.")
        if self.down:
            raise WorldDown(f"Shared perception did not answer within {rules.WORLD_TIMEOUT_S} s.")
        given = self.answers.get(service)
        if callable(given):
            given = given(request)
        elif given:
            given = given.pop(0) if len(given) > 1 else given[0]
        reply = self.default(service) | (given or {})
        if given and "answer" in given:
            reply["answer"] = self.default(service)["answer"] | given["answer"]
        return reply

    def publish_row(self, row: dict) -> None:
        self._note("publish_row", row)
        self.rows.append(pages.check(row, "hive.log_event/v1"))

    def snapshot(self) -> None:
        self._note("snapshot")


class FakeSlots(_Fake):
    """`slots` default to one passed slot with the model of the example for every job."""

    def __init__(self, slots: list[dict] | None = None) -> None:
        super().__init__()
        self.slots = [build.slot(job) for job in pages.values("executive:model_job")] if slots is None else slots

    def slot(self, job: str, robot_id: str | None = None) -> dict | None:
        for owner in dict.fromkeys((robot_id, None)):  # a robot without its own slot uses the common one
            for slot in self.slots:
                if slot["job"] == job and slot.get("robot_id") == owner:
                    return pages.check(slot, "hive.model_slot/v1")
        return None

    def all(self) -> list[dict]:
        return [pages.check(s, "hive.model_slot/v1") for s in self.slots]


class FakeModels(_Fake):
    """Answers each ask with the next of `answers`. An ask with no answer prepared is a bug of the test."""

    def __init__(self, answers: list[ModelAnswer] | None = None) -> None:
        super().__init__()
        self.answers = list(answers or [])

    async def ask(self, ask: ModelAsk) -> ModelAnswer:
        self._note("ask", ask)
        if not self.answers:
            raise AssertionError(f"No model answer prepared for the {ask.job} call.")
        answer = self.answers.pop(0)
        if answer.record:
            pages.check(answer.record, "hive.model_call/v1")
        return answer
