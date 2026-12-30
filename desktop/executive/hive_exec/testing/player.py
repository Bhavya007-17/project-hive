"""Plays the mission script through the real engine and the real app, and compares what the Executive sends."""

import asyncio
import copy
import json
import math
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from unittest.mock import patch

import httpx
from hive_common import pages
from hive_common.model_types import ModelAnswer, ModelAsk

from .. import events as ev
from .. import fold, leases, prompt, view
from ..clock import FakeClock
from ..engine import Engine
from ..http.app import create_app
from ..http.stream import Presence
from ..ids import FakeIds
from ..log import MissionLog
from ..margins import Margins
from ..settings import Settings
from ..types import LIVE_ATTEMPT_STATES
from . import build, script
from .compare import LATE_S, Maps, Sent, expects, problems, row_key
from .fakes import FakeComposer, FakeGateways, FakeSlots
from .script import Line
from .shadow import RobotShadow, ScriptAgents, ScriptWorld

BROWSER = {"host": "localhost:8780", "sec-fetch-site": "same-origin"}
POSTING = BROWSER | {"origin": "http://localhost:8780"}
READ = ("GET /api/exec/state", "GET /api/exec/missions")  # the player asks the app at the moment of such a line
MODEL = "example-model"  # the script's model for every job
PROMPT = "prompt@1"  # the version that the plans of the script name: they are a recording, whatever the planner is asked today
FEED_S = 10.0  # the Executive learns of a re-arm from the feed: with the script's next feed line when one follows this soon
REST_S = 5.0  # real seconds that the engine gets to come to rest; it needs milliseconds
FOOTPRINTS = {  # width and length in m. The example packages have no outline yet; the script's floor check counts with one
    "rover": (0.25, 0.40), "mule": (0.46, 0.46)}


class _Played(Engine):
    """The engine without a clockwork of its own: the player gives the seconds of the fake clock."""

    waiting = staticmethod(lambda: 0)  # how many model questions wait for their time in the script
    fault = staticmethod(lambda words: None)  # hears of every bug that the engine survives

    async def _every(self, seconds: float, call: Any) -> None:
        await asyncio.Event().wait()

    async def _failed(self, where: str, error: Exception) -> None:
        self.fault(f"{where} failed: {error!r}")
        await super()._failed(where, error)

    async def drain(self) -> None:
        """As the engine's own, but it does not wait for a model that answers later in the script."""
        end = time.monotonic() + REST_S
        while time.monotonic() < end:
            await self._turns()
            if not self._queue and len(self._jobs) <= self.waiting():
                return
            await asyncio.sleep(0)
        raise TimeoutError(f"The engine did not come to rest: jobs {sorted(self._jobs)}.")


class _Models:
    """ModelsPort: the planner answers with the draft of the script's next plan, at the time when the script shows that plan."""

    def __init__(self, lines: list[Line], clock: FakeClock, engine: Any) -> None:
        self.lines, self.clock, self.engine = lines, clock, engine
        self.gates: list[tuple[float, asyncio.Event]] = []

    def waiting(self) -> int:
        return len(self.gates)

    def release(self) -> None:
        for gate in [g for g in self.gates if g[0] <= self.clock.t]:
            self.gates.remove(gate)
            gate[1].set()

    async def ask(self, ask: ModelAsk) -> ModelAnswer:
        if ask.job != "planner":
            raise AssertionError(f"The script has no answer of a model for the job {ask.job}.")
        state = self.engine().ctx.state
        version = max([state.plan["plan_version"]] if state.plan else [0]) + 1
        plan = next((p for _, p in plans(self.lines) if p["plan_version"] >= version), None)
        if plan is None:
            return ModelAnswer("quiet", reason="The script shows no further plan.")
        gate = (round(plan["made_at"] - self.clock.zero, 3), asyncio.Event())
        if gate[0] > self.clock.t:
            self.gates.append(gate)
            await gate[1].wait()
        return ModelAnswer("answered", text=json.dumps(build.derive_draft(plan)))


def plans(lines: list[Line]) -> list[tuple[float, dict]]:
    """Every plan that the script shows, with the time of its line."""
    found = []
    for line in lines:
        body = line.body if isinstance(line.body, dict) else {}
        for page in (body.get("plan"), body.get("message")):
            if isinstance(page, dict) and page.get("schema") == "hive.plan/v1":
                found.append((line.t, page))
    return found


@dataclass
class Result:
    missing: list[str]
    different: list[str]
    extra: list[str]
    rows: list[dict]
    compared: int = 0  # lines of the script that found what the Executive sent
    made_up: list[str] = field(default_factory=list)  # answers of shared perception that the script does not hold

    def ok(self) -> bool:
        return not (self.missing or self.different or self.extra)

    def text(self) -> str:
        """The first 20 problems, each with the number, the time and the note of its line."""
        found = [*(f"missing    {p}" for p in self.missing), *(f"different  {p}" for p in self.different),
                 *(f"extra      {p}" for p in self.extra)]
        head = (f"{len(self.missing)} missing, {len(self.different)} different, {len(self.extra)} extra; "
                f"{self.compared} lines compared, {len(self.rows)} rows written, {len(self.made_up)} answers made up.")
        return "\n".join([head, *found[:20]])


class Player:
    def __init__(self, lines: list[Line], tmp: Path) -> None:
        self.lines, self.tmp = lines, tmp
        self.clock = FakeClock()
        self.sent: list[Sent] = []
        self.robot_of: dict[int, str] = {}  # index of a Sent -> the robot it went to
        self.maps = Maps()
        self.rows: list[dict] = []
        self.shadows: dict[str, RobotShadow] = {}
        self.alive: list[str] = []  # robots whose agent has said hello
        self.dead: set[str] = set()  # robots whose agent crashed and has not come back
        self._crashed: set[tuple[int, str]] = set()
        self.faults: list[str] = []  # bugs of the engine that it survived
        self.held: list[Line] = []  # lines that a robot cannot have sent yet
        self.rearmed: list[Line] = []  # re-arms that the Executive has not heard of yet
        self.counts: dict[str, int] = {}  # the id counters of the Executive's last run
        good = script.mission()  # a case plays the good mission up to its line `after`
        self.good_until = next((ln.n - 1 for ln, own in zip(lines, good, strict=False) if ln != own), min(len(lines), len(good)))
        self._text, self._read = "", 0

    # Setting up

    def _prepare(self) -> None:
        missions = self.tmp / "missions"
        missions.mkdir(parents=True, exist_ok=True)
        signed = next(ln.body for ln in self.lines if ln.carrier == "file margins.json")
        values = {entry["margin"]: entry["value"] for entry in signed["values"]}
        page = build.margins(values, version=signed["version"], signed_by=signed["signed_by"], signed_at=signed["signed_at"])
        (self.tmp / "margins.json").write_text(json.dumps(page), "utf-8")
        self.margins = Margins(page)
        self.settings = Settings(missions_dir=missions, margins_file=self.tmp / "margins.json")
        self.composer = FakeComposer()
        self.composer.records = copy.deepcopy(next(ln.body for ln in self.lines if ln.carrier == "GET /api/composer/robots"))
        for record in self.composer.records:
            self._package(record)
            self.shadows[record["robot_id"]] = RobotShadow(record["robot_id"])
        self.gateways = FakeGateways()
        self.agents = ScriptAgents(self.lines, self.clock, self.shadows, self._note)
        self.world = _World(self.lines, self.clock, missions, self._note)
        self.models = _Models(self.lines, self.clock, lambda: self.engine)

    def _package(self, record: dict) -> None:
        """The example package as the Composer would give it for this record: tested, measured, with the record's hash."""
        robot_id = record["robot_id"]
        package = script.allow_tested(build.package(robot_id)) | {"version": record["version"], "package_hash": record["package_hash"]}
        size = FOOTPRINTS.get(robot_id.split("-")[0])
        if size and not any(fact["kind"] == "footprint" for fact in package["facts"]):
            half_w, half_l = size[0] / 2, size[1] / 2
            measured = build.example("package", "source--measured") | {"measured_by": robot_id}
            package["facts"].append({"id": "base.footprint", "kind": "footprint", "status": "confirmed", "sources": [measured],
                                     "unit": "m", "value": [[half_l, half_w], [half_l, -half_w], [-half_l, -half_w], [-half_l, half_w]]})
        self.composer.packages[robot_id, record["version"]] = package

    async def _start(self, epoch: str) -> None:
        ids = FakeIds(epoch=epoch)
        ids._counts.update(self.counts)  # a later run of the Executive never counts from 1 again (ids.RealIds)
        self.counts = ids._counts
        self.engine = _Played(self.settings, self.margins, self.clock, ids, agents=self.agents,
                              gateways=self.gateways, composer=self.composer, world=self.world, models=self.models,
                              slots=FakeSlots([build.slot(job, model_id=MODEL) for job in pages.values("executive:model_job")]))
        self.engine.waiting = self.models.waiting
        self.engine.fault = lambda words: self.faults.append(f"t {self.clock.t:.1f} {words}")
        await self.engine.start()
        self.renewer = leases.Renewer(self.engine.ctx)
        self._renew_at = self.clock.t + self.renewer.every_s
        self.app = create_app(self.engine, None, Presence(self.engine.put))
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), base_url="http://localhost:8780")
        self._left = asyncio.Event()
        scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET", "scheme": "http",
                 "path": "/api/exec/events", "raw_path": b"/api/exec/events", "root_path": "",
                 "query_string": f"after={self.rows[-1]['seq'] if self.rows else 0}".encode(),
                 "headers": [(k.encode(), v.encode()) for k, v in BROWSER.items()], "client": ("127.0.0.1", 5),
                 "server": ("127.0.0.1", 8788)}
        self._stream = asyncio.create_task(self.app(scope, self._receive, self._send))
        await self._rest()

    async def _stop(self) -> None:
        self._left.set()
        await self.engine.stop()
        await asyncio.wait_for(self._stream, REST_S)
        await self.client.aclose()

    async def _receive(self) -> dict:
        await self._left.wait()
        return {"type": "http.disconnect"}

    async def _send(self, message: dict) -> None:
        if message["type"] == "http.response.body":
            self._text += message["body"].decode()

    # Playing

    @patch.object(prompt, "PROMPT_VERSION", PROMPT)
    async def play(self) -> "Result":
        self._prepare()
        await self._start(self._epoch(0.0))
        try:
            lines = sorted(self.lines, key=lambda ln: (ln.t, not _published(ln)))  # see _published
            for line, after in zip(lines, [*lines[1:], None], strict=True):
                await self._crashes(line.t)
                await self._go_to(line.t)
                await self._take(line)
                if not (_published(line) and after and _published(after) and after.t == line.t):  # one moment is heard as one
                    await self._rest()
            await self._go_to(self.clock.t + LATE_S)  # what the last lines expect may come this much later
        finally:
            await self._stop()
        missing, different, extra, compared = problems(self.lines, self.sent, self.maps, self.robot_of)
        return Result(missing, [*self.faults, *different], extra, self.rows, compared,
                      [f"t {t:.1f} {asked}" for t, asked in self.world.made_up])

    async def _crashes(self, until: float) -> None:
        """An agent's stream closes without a line of the script (STREAM_CLOSED).

        The script names the crash only in a note. Its row `suspended` with the cause agent_down comes M-reconnect after the
        stream closed, so the stream closes that long before the row.
        """
        wait_s = self.engine.ctx.margins.number("M-reconnect")
        for line in [ln for ln in self.lines if ln.n > self.good_until and ln.t - wait_s <= until]:
            if not (line.schema == "hive.log_event/v1" and line.body["event"] == "suspended" and line.body["cause"] == "agent_down"):
                continue
            if (line.n, "closed") not in self._crashed:
                self._crashed.add((line.n, "closed"))
                await self._go_to(line.t - wait_s)
                self.dead.add(line.body["robot_id"])
                self.engine.put(ev.AgentStream(line.body["robot_id"], False))
                await self._rest()
            if line.t <= until and (line.n, "tick") not in self._crashed:
                self._crashed.add((line.n, "tick"))
                await self._go_to(line.t)
                self.engine.put(ev.Tick())  # the Executive's clockwork has no phase in the script; its row shows a tick here
                await self._rest()

    def _epoch(self, t: float) -> str:
        """The run of the Executive that the next session line of the script names."""
        return next(ln.body["executive_epoch"] for ln in self.lines if ln.carrier == "PUT /v1/session" and ln.t >= t)

    async def _go_to(self, t: float) -> None:
        while (second := math.floor(self.clock.t) + 1) <= t:
            self.clock.set(second)
            await self._second()
        if t == self.clock.t:
            return
        self.clock.set(t)
        self.models.release()
        await self._rest()

    async def _second(self) -> None:
        """What happens at a full second: every robot is heard and placed, the right to move is renewed, the engine ticks."""
        self.models.release()
        events = [event for robot_id in self.alive for event in self.shadows[robot_id].events(self.clock.t)
                  if not (isinstance(event, ev.AgentBeat) and robot_id in self.dead)]  # the gateway of a dead agent runs on
        feeds = [event for event in events if isinstance(event, ev.GatewayState)]  # first: what is decided in this second
        for event in [*feeds, *(e for e in events if e not in feeds), *self.world.keeper(self.alive)]:  # rests on its readings
            self.engine.put(event)
        self.engine.put(ev.Tick())
        await self.engine.drain()
        while self._renew_at <= self.clock.t:
            self._renew_at += self.renewer.every_s
            await self.renewer.tick()
        await self._rest()

    async def _rest(self) -> None:
        """Lets the engine finish, then reads the rows that the app's stream has got."""
        await self.engine.drain()
        while (line := self._free()) is not None:
            self.held.remove(line)
            self._hear(line, _robot(line))
            await self.engine.drain()
        end = time.monotonic() + REST_S
        while len(self.rows) < len(self.world.rows) and time.monotonic() < end:
            await asyncio.sleep(0)
            blocks = self._text.split("\n\n")
            for block in blocks[self._read:-1]:
                self._read += 1
                if data := next((part[6:] for part in block.split("\n") if part.startswith("data: ")), None):
                    row = json.loads(data)
                    self.rows.append(row)
                    self._note("row", row_key(row), row)

    def _note(self, kind: str, key: str, body: Any, robot_id: str = "") -> None:
        self.robot_of[len(self.sent)] = robot_id or (body.get("robot_id", "") if isinstance(body, dict) else "")
        self.sent.append(Sent(kind, key, copy.deepcopy(body), self.clock.t, len(self.sent)))

    async def _take(self, line: Line) -> None:
        robot_id = _robot(line)
        match script.kind(line):
            case "input" if line.carrier.startswith(("POST /api/exec/", "PUT /api/exec/")):
                await self._click(line)
            case "input" if line.carrier == "file contents.json":
                self.world.saved(line.body)
            case "input" if robot_id in self.shadows and (self.shadows[robot_id].waits(line) or self._behind(line)):
                self.held.append(line)
            case "input" if robot_id in self.shadows:
                self._hear(line, robot_id)
            case "answer" if line.schema == "hive.robot_record/v1":
                self._package(line.body)
                self.engine.put(ev.RobotRecord(copy.deepcopy(line.body)))
            case "world":
                for event in self.world.hear(line):
                    self.engine.put(event)
            case "expected" if line.carrier in READ:
                answer = await self.client.get(line.carrier.removeprefix("GET "), headers=BROWSER)
                self._note("state", line.carrier, self._as_then(line, answer.json()))
            case "expected" if line.carrier == "file mission.sqlite":
                await self._restart(line)
            case "other" if line.schema == "hive.gateway_answer/v1" and line.carrier.endswith("/rearm"):
                if self._feed_follows(line, robot_id):
                    self.rearmed.append(line)
                else:
                    self._rearm(line)
            case "other" if line.schema == "hive.flight_command/v1":  # it names no robot; only a drone gets one
                for shadow in self.shadows.values():
                    if "drone" in shadow.feed:
                        shadow.take(line)
            case "other" if robot_id in self.shadows and "/api/gw/" in line.carrier or line.schema == "hive.gateway_state/v1":
                self.shadows[robot_id].take(line)

    def _as_then(self, line: Line, answer: Any) -> Any:
        """STATE_AT_ROW, an accepted difference: the Executive does at once what the script does a second later, so it may be
        past the row that a state line names. The line is then compared with the state after that row, from the same fold
        and the same view that the app's answer comes from."""
        named = line.body.get("last_event") if isinstance(line.body, dict) else None
        if named is None or self.maps.shown(answer["last_event"]) <= named:
            return answer
        rows = [row for row in self.rows if self.maps.shown(row["seq"]) <= named]
        return view.mission_state(fold.rebuild(rows, self.engine._budgets), with_plan=True)

    def _behind(self, line: Line) -> bool:
        """A line about an attempt comes after the lines of that attempt that still wait."""
        return isinstance(line.body, dict) and any(ln.body.get("attempt_id") == line.body.get("attempt_id", "") for ln in self.held)

    def _free(self) -> Line | None:
        """The first line that a robot can send by now."""
        first: dict[str, Line] = {}
        for line in self.held:
            first.setdefault(line.body["attempt_id"], line)
        return next((ln for ln in first.values() if not self.shadows[_robot(ln)].waits(ln)), None)

    def _hear(self, line: Line, robot_id: str) -> None:
        self.shadows[robot_id].take(line)
        if robot_id not in self.alive:
            self.alive.append(robot_id)
        if robot_id in self.dead and line.schema == "hive.hello/v1":
            self.dead.remove(robot_id)
            self.engine.put(ev.AgentStream(robot_id, True))
        self.engine.put(_event(line, robot_id))
        if line.schema == "hive.status/v1" and line.body["state"] not in LIVE_ATTEMPT_STATES:
            for event in self.world.stands(robot_id):
                self.engine.put(event)
        if line.schema == "hive.gateway_state/v1":  # the feeds of all robots come together: the re-arms that waited show now
            waiting, self.rearmed = self.rearmed, []
            for answer in waiting:
                if _robot(answer) != robot_id:
                    self._rearm(answer)

    def _rearm(self, answer: Line) -> None:
        shadow = self.shadows[_robot(answer)]
        shadow.take(answer)
        self.engine.put(ev.GatewayState(shadow.robot_id, shadow.gateway(self.clock.now())))

    def _feed_follows(self, line: Line, robot_id: str) -> bool:
        """A feed line of the script follows the re-arm soon, and the script shows no row of the re-arm before it."""
        feed = next((ln for ln in self.lines if ln.schema == "hive.gateway_state/v1" and script.kind(ln) == "input"
                     and line.t < ln.t <= line.t + FEED_S), None)
        return feed is not None and not any(
            ln.schema == "hive.log_event/v1" and ln.body["event"] == "rearm_seen" and ln.body.get("robot_id") == robot_id
            and line.t <= ln.t <= feed.t for ln in self.lines)

    async def _click(self, line: Line) -> None:
        """A request of the app, as a browser sends it."""
        method, path = line.carrier.split(" ")
        body = copy.deepcopy(line.body)
        if line.schema == "hive.approval/v1":  # the digest is new in every run: the lead approves the plan that is shown
            shown = (await self.client.get("/api/exec/state", headers=BROWSER)).json().get("plan") or {}
            if shown.get("plan_version") == body["plan_version"]:
                self.maps.pair("digest", body["digest"], shown["digest"])
                body["digest"] = shown["digest"]
        before = self.engine.ctx.state.last_event
        answer = await self.client.request(method, path, json=body, headers=POSTING)
        self._note("http", line.carrier, answer.json() if answer.content else None)
        if path.endswith("/done") and line.n <= self.good_until:  # the good mission does not count this row
            self.maps.hidden.append(before + 1)
        elif path.endswith("/done"):
            self.maps.hidden.extend(self._latched_meanwhile(path.split("/")[-2], before, line.t))

    def _latched_meanwhile(self, step: str, before: int, until: float) -> list[int]:
        """The case battery-low: a robot is latched during its covered person step, and the case has room for only one
        of the rows `stop_seen` and Done. The row that no line of the script shows is taken away from the count."""
        rows = [made.body for made in self.sent if made.kind == "published" and made.body["seq"] <= before]
        shown = max((row["seq"] for row in rows if row["event"] == "person_step" and row.get("task_id") == step), default=None)
        in_script = any(expects(ln) and expects(ln)[1].startswith("stop_seen") and ln.t <= until for ln in self.lines
                        if ln.n > self.good_until)
        if shown is None or in_script:
            return []
        return [row["seq"] for row in rows if row["event"] == "stop_seen" and row["seq"] > shown]

    async def _restart(self, line: Line) -> None:
        """The Executive stops without a word and starts again on the same folder; its log says where the mission stood."""
        await self._stop()
        mission_log = MissionLog.open(self.settings.missions_dir / line.body["mission_id"])
        view = fold.rebuild(mission_log.rows(), {})
        mission_log.close()
        self._note("file", line.carrier, {
            "mission_id": view.mission_id, "last_seq": self.maps.shown(view.last_event), "state": view.state, "plan_version": view.plan["plan_version"],
            "open_attempts": sorted(a for a, rec in view.attempts.items() if rec.state in LIVE_ATTEMPT_STATES),
            "open_grants": sorted(g for g, rec in view.grants.items() if rec.state != "back")})
        self.alive, self._text, self._read = [], "", 0  # every stream is new: the agents say hello again
        await self._start(self._epoch(line.t))


class _World(ScriptWorld):
    """Tells the player what the Executive publishes, too."""

    def publish_row(self, row: dict) -> None:
        super().publish_row(row)
        self.note("published", row_key(row), row)

    def snapshot(self) -> None:
        super().snapshot()
        self.note("snapshot", "", None)


def _published(line: Line) -> bool:
    """What shared perception publishes at a moment is heard before the other lines of that moment.

    The script counts in tenths of a second and lets lines of one moment come in any order. Its own rows of such
    a moment already rest on the observations of the moment, as the proof of t11 does on o528.
    """
    return script.kind(line) == "world" and not script.is_call(line)


def _robot(line: Line) -> str:
    """The robot that a line is about."""
    if found := re.search(r"/api/gw/([a-z]+-\d+)/", line.carrier):
        return found[1]
    return line.body.get("robot_id", "") if isinstance(line.body, dict) else ""


def _event(line: Line, robot_id: str) -> ev.Event:
    body = copy.deepcopy(line.body)
    match line.schema:
        case "hive.hello/v1":
            return ev.AgentHello(robot_id, body)
        case "hive.heartbeat/v1":
            return ev.AgentBeat(robot_id, body)
        case "hive.status/v1":
            return ev.AgentStatus(robot_id, body)
        case "hive.proof/v1":
            return ev.AgentProof(robot_id, body)
        case "hive.gateway_state/v1":
            return ev.GatewayState(robot_id, body)
    raise ValueError(f"Line {line.n} is no event of a robot: {line.carrier} {line.schema}.")
