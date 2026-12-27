"""The engine: one queue, the row before the act, one reply for one id, and a loop that outlives its steps.

The flow, the dispatch, the log, the fold and the suspension are the real ones. The other modules are stand-ins that note
their calls, so that each test decides what a handler does.
"""

import asyncio
import json
import sqlite3
import sys
from types import SimpleNamespace

import pytest
from hive_common import pages

from hive_exec import dispatch, flow, resend
from hive_exec import events as ev
from hive_exec.engine import SETTLE_MAX, Engine
from hive_exec.errors import DiskRefused, MapLost, Refused, WorldDown
from hive_exec.log import MissionLog
from hive_exec.margins import Margins
from hive_exec.settings import Settings
from hive_exec.testing import build
from hive_exec.testing.fakes import FakeAgents, FakeComposer, FakeGateways, FakeModels, FakeSlots, FakeWorld
from hive_exec.types import RobotNow

pytest.importorskip("hive_exec.suspend")

LINES = [json.loads(line) for line in (pages.FOLDER / "mission" / "mission.jsonl").read_text("utf-8").splitlines() if line.strip()]
BODIES = [line["body"] for line in LINES if isinstance(line.get("body"), dict)]
PLAN = next(body["plan"] for body in BODIES if body.get("schema") == "hive.mission_state/v1" and "plan" in body)
REQUEST = next(body for body in BODIES if body.get("schema") == "hive.mission_request/v1")
APPROVAL = next(body for body in BODIES if body.get("schema") == "hive.approval/v1")
ROBOTS = ("rover-01", "mule-01", "drone-01")
STAND_INS = ("track", "intake", "resume", "ending", "persons", "handups", "leases", "poses")
ACT = build.example("executive", "operator_act--resume")
FIRST = "m12.r1.t1.a1"


class Part:
    """Stands in for a module of another package: each function notes its call, then does what the test gave it."""

    def __init__(self, name: str, calls: list) -> None:
        self._name, self._calls, self.does = name, calls, {}

    def __getattr__(self, function: str):
        async def call(ctx, *args):
            self._calls.append((f"{self._name}.{function}", *args))
            if function in self.does:
                return await self.does[function](ctx, *args)
            return None

        return call


class Bench:
    """An engine on fakes, with the folder of its missions."""

    def __init__(self, folder, monkeypatch) -> None:
        self.folder, self.calls = folder, []
        self.parts = {name: Part(name, self.calls) for name in STAND_INS}
        for name, part in self.parts.items():
            monkeypatch.setitem(sys.modules, f"hive_exec.{name}", part)
        self.parts["handups"].check_lead_answer = lambda state, attempt_id, answer: None
        self.parts["leases"].Renewer = lambda ctx: SimpleNamespace(every_s=60.0, tick=None)
        self.parts["track"].does |= {"on_record": self._on_record, "on_hello": self._on_hello}
        self.parts["ending"].does["begin"] = self._begin
        self.agents, self.world, self.composer = FakeAgents(), FakeWorld(), FakeComposer()
        self.composer.records = [build.record(robot_id) for robot_id in ROBOTS]
        margins = Margins(build.margins(version=PLAN["versions"]["margins_version"]))
        self.engine = Engine(Settings(missions_dir=folder), margins, self.world.clock, build.FakeIds(), agents=self.agents,
                             gateways=FakeGateways(), composer=self.composer, world=self.world, models=FakeModels(),
                             slots=FakeSlots())

    @property
    def ctx(self):
        return self.engine.ctx

    @staticmethod
    async def _on_record(ctx, record) -> None:
        mono, robot_id = ctx.clock.mono(), record["robot_id"]
        package = build.package(robot_id)
        package["skills"] = [skill | {"state": "tested"} for skill in package["skills"]]  # the example robots are not tested yet
        ctx.fleet.robots[robot_id] = RobotNow(
            robot_id, record=record, package=package, heartbeat=build.heartbeat(robot_id), heartbeat_mono=mono,
            gateway=build.gateway(robot_id), gateway_mono=mono, still_mono=mono - 5.0, runtime_epoch="run-1", stream_open=True)

    @staticmethod
    async def _on_hello(ctx, robot_id, hello) -> None:
        robot = ctx.fleet.robots[robot_id]
        robot.runtime_epoch, robot.stream_open, robot.session_sent = hello["runtime_epoch"], True, None

    @staticmethod
    async def _begin(ctx, reason, act=None) -> None:
        if ctx.state.state not in ("ending", "ended"):
            ctx.write("ending", f"The mission ends: {reason}.", end_reason=reason)

    def mission(self) -> None:
        """The good mission right after the approval: every robot ready, nothing sent yet. No app is open, so nothing starts."""
        ctx = self.ctx
        ctx.mem.map_session = self.world.map_session
        (self.folder / "m12").mkdir(exist_ok=True)  # shared perception makes the folder when it opens a mission
        ctx.open_log("m12", str(self.folder / "m12"))
        ctx.write("mission_created", "Mission m12.", message=REQUEST, operator_name=REQUEST["operator_name"])
        ctx.write("plan_proposed", "Plan version 1.", message=PLAN)
        ctx.write("plan_approved", "Approved.", message=APPROVAL, operator_name=APPROVAL["operator_name"])

    async def run(self) -> None:
        """The app opens and every robot knows its place: the first goal goes out, and its attempt waits for the right to move."""
        self.ctx.fleet.app_streams = 1
        self.world.answers["query"] = self._pose
        await self.after(ev.Tick())

    def _pose(self, request: dict) -> dict:
        if request["question"] != "get_robot_pose":
            return {}
        now = self.ctx.clock.now()
        pose = {"map_session": self.world.map_session, "x_m": 0.0, "y_m": 0.0, "z_m": 0.0, "yaw_rad": 0.0, "sigma_x_m": 0.01,
                "sigma_y_m": 0.01, "sigma_yaw_rad": 0.01}
        return {"robots": [{"robot_id": request["name"], "pose": pose, "state": "good", "captured_at": now, "corrected_at": now,
                            "frame_version": 1, "observation_id": "o9"}]}

    async def after(self, *events) -> None:
        for event in events:
            self.engine.put(event)
        await self.engine.drain()

    def events(self, since: int = 3) -> list[str]:
        return [row["event"] for row in self.world.rows[since:]]

    def on_disk(self) -> list[dict]:
        log = MissionLog.open(self.folder / "m12")
        try:
            return log.rows()
        finally:
            log.close()

    def called(self, name: str) -> list[tuple]:
        return [call[1:] for call in self.calls if call[0] == name]


def sent(port, name: str) -> list[tuple]:
    return [call for call in port.calls if call[0] == name]


@pytest.fixture
async def bench(tmp_path, monkeypatch):
    made = Bench(tmp_path, monkeypatch)
    await made.engine.start()
    yield made
    await made.engine.stop()


# Start and stop


async def test_the_start_reads_the_robots_and_follows_each_of_them(bench):
    assert bench.engine.ready and bench.ctx.fleet.composer_ok
    assert sorted(bench.ctx.fleet.robots) == sorted(ROBOTS)
    assert sorted(call[1][0] for call in sent(bench.agents, "start")) == sorted(ROBOTS)
    assert bench.ctx.mem.executive_epoch == "ex-88f0"


async def test_the_engine_is_ready_also_when_the_composer_does_not_answer(tmp_path, monkeypatch):
    made = Bench(tmp_path, monkeypatch)
    made.composer.down = True
    await made.engine.start()
    try:
        assert made.engine.ready and not made.ctx.fleet.composer_ok and not made.ctx.fleet.robots
        await made.after(ev.RobotRecord(build.record("mule-01")))  # the Composer comes later and names a robot
        assert sent(made.agents, "start") == [("start", ["mule-01"])]
    finally:
        await made.engine.stop()


async def test_a_restart_opens_the_unfinished_mission_and_suspends_it(tmp_path, monkeypatch):
    first = Bench(tmp_path, monkeypatch)
    await first.engine.start()
    first.mission()
    await first.engine.stop()
    again = Bench(tmp_path, monkeypatch)
    await again.engine.start()
    try:
        assert again.ctx.state.state == "suspended" and again.ctx.state.suspend_cause == "executive_restart"
        assert [row["seq"] for row in again.on_disk()] == [1, 2, 3, 4, 5]
        assert again.events(0) == ["executive_started", "suspended"]
    finally:
        await again.engine.stop()


async def test_a_restart_during_the_end_checklist_is_ready_before_the_mission_is_closed(tmp_path, monkeypatch):
    first = Bench(tmp_path, monkeypatch)
    await first.engine.start()
    first.mission()
    await first.after(ev.End(ACT))
    await first.engine.stop()
    again = Bench(tmp_path, monkeypatch)

    async def go_on(ctx):
        if not ctx.mem.closing:
            ctx.mem.closing = True
            ctx.start_job("close", asyncio.sleep(120))  # shared perception saves the mission

    again.parts["ending"].does["go_on"] = go_on
    try:
        await asyncio.wait_for(again.engine.start(), 2)
        assert again.engine.ready and again.ctx.mem.closing and again.ctx.state.state == "ending"
    finally:
        await again.engine.stop()


async def test_a_new_mission_keeps_the_note_of_a_closed_gateway_feed(bench):
    bench.ctx.mem.waits = {"feed:mule-01": 17990.0, f"at:{FIRST}": 1.0}
    bench.mission()
    assert bench.ctx.mem.waits == {"feed:mule-01": 17990.0}


async def test_a_new_mission_forgets_the_looks_and_places_of_the_last_one(bench):
    """Both have numbers that start again: with the note of m12 the look o510 of m13 would count as read already."""
    bench.ctx.mem.replies |= {"match:o510": "m12.r1.t4.a1", "taken:t13": [(1.92, 0.19, 0)], "act-1": "the reply"}
    bench.mission()
    assert bench.ctx.mem.replies == {"act-1": "the reply"}  # the same click again still gets the same reply


async def test_after_the_stop_an_event_is_dropped_and_an_act_is_refused(tmp_path, monkeypatch):
    made = Bench(tmp_path, monkeypatch)
    await made.engine.start()
    await made.engine.stop()
    made.engine.put(ev.AppStreams(2))
    with pytest.raises(Refused):
        await made.engine.ask(ev.Suspend(ACT))
    assert made.called("track.on_app_streams") == []


# Sessions


async def test_every_hello_is_followed_by_a_session(bench):
    hello = build.example("executive", "hello--reconnected")

    def sessions():
        return [call[2] for call in sent(bench.agents, "put_session") if call[1] == "rover-01"]

    before = len(sessions())
    await bench.after(ev.AgentHello("rover-01", hello))
    assert len(sessions()) == before + 1
    await bench.after(ev.AgentHello("rover-01", hello | {"runtime_epoch": "rt-0002"}))
    assert len(sessions()) == before + 2
    assert sessions()[-1]["executive_epoch"] == "ex-88f0" and sessions()[-1]["mission_epoch"] == 0


async def test_a_hello_right_after_a_lost_session_gets_its_session_at_once(bench):
    hello = build.example("executive", "hello--reconnected")
    bench.agents.break_("rover-01")
    await bench.after(ev.AgentHello("rover-01", hello))
    assert bench.ctx.fleet.robots["rover-01"].session_sent is None
    bench.agents.fix("rover-01")
    await bench.after(ev.AgentHello("rover-01", hello))  # no time has passed since the failed try
    assert bench.ctx.fleet.robots["rover-01"].session_sent == (None, 0, False)


# The row and the act


class Watching(FakeAgents):
    """Notes what the log on the disk held at the moment a goal arrived."""

    def __init__(self, bench) -> None:
        super().__init__()
        self.bench, self.seen = bench, []

    async def put_attempt(self, robot_id, goal):
        self.seen.append([row["event"] for row in self.bench.on_disk()])
        return await super().put_attempt(robot_id, goal)


async def test_the_row_is_on_the_disk_before_the_goal_goes_out(bench):
    bench.mission()
    bench.ctx.agents = watching = Watching(bench)
    await bench.run()
    assert watching.seen and watching.seen[0][-1] == "dispatch_intent"
    assert bench.ctx.state.attempts[FIRST].state == "submitted"
    assert [row["seq"] for row in bench.on_disk()] == list(range(1, bench.ctx.state.last_event + 1))


async def test_a_refused_disk_write_sends_nothing_and_suspends(bench, monkeypatch):
    bench.mission()

    def full(self, row):
        raise OSError("No space left on device")

    monkeypatch.setattr(MissionLog, "append", full)
    await bench.run()
    assert sent(bench.agents, "put_attempt") == []
    assert bench.ctx.state.state == "suspended" and bench.ctx.state.suspend_cause == "failure"
    assert [row["event"] for row in bench.on_disk()] == ["mission_created", "plan_proposed", "plan_approved"]
    stream = bench.engine.rows_after(2)
    assert [(await anext(stream))["event"] for _ in range(2)] == ["plan_approved", "suspended"]  # the app still sees the row
    await stream.aclose()
    bench.engine.put(ev.AppStreams(3))
    await bench.engine.drain()
    assert bench.called("track.on_app_streams") == [(3,)]


async def test_a_log_that_cannot_be_made_starts_no_mission_and_leaves_the_old_one_readable(bench, monkeypatch):
    bench.mission()
    bench.ctx.write("ended", "Mission m12 ended.", end_reason="done", points=[])

    def full(folder, mission_id):
        raise sqlite3.OperationalError("database or disk is full")

    async def on_start(ctx, request):
        ctx.open_log("m13", str(bench.folder / "m13"))

    bench.parts["intake"].does["on_start"] = on_start
    monkeypatch.setattr(MissionLog, "create", full)
    with pytest.raises(DiskRefused, match="m13.* disk is full"):
        await bench.engine.ask(ev.StartMission(REQUEST))
    assert (bench.ctx.state.mission_id, bench.ctx.state.state) == ("m12", "ended")
    stream = bench.engine.rows_after(3)
    assert (await anext(stream))["event"] == "ended"
    await stream.aclose()


async def test_after_a_refused_disk_write_no_goal_goes_out_until_the_disk_has_every_row(bench, monkeypatch):
    def full(self, row):
        raise OSError("No space left on device")

    async def approve_again(version: int) -> None:
        bench.ctx.write("resume_requested", "Sam pressed Resume.", operator_name="Sam")
        bench.ctx.write("fresh_look", "The looks after Resume are in.")
        bench.ctx.write("plan_proposed", "The plan again.", message=PLAN | {"plan_version": version})
        bench.ctx.write("replan_approved", "Approved.", message=APPROVAL | {"plan_version": version}, operator_name="Sam")
        assert bench.ctx.state.state == "executing"
        bench.ctx.clock.set(bench.ctx.clock.t + 1.0)
        await bench.after(ev.Tick())

    bench.mission()
    real = MissionLog.append
    monkeypatch.setattr(MissionLog, "append", full)
    await bench.run()
    await approve_again(2)
    assert sent(bench.agents, "put_attempt") == [] and bench.ctx.state.suspend_cause == "failure"
    monkeypatch.setattr(MissionLog, "append", real)
    await approve_again(3)
    assert len(sent(bench.agents, "put_attempt")) == 1 and bench.ctx.state.state == "executing"
    assert [row["seq"] for row in bench.on_disk()] == list(range(1, bench.ctx.state.last_event + 1))


async def end_in_memory(bench, monkeypatch) -> None:
    """The disk refuses every row from the first goal on, and the mission ends."""

    def full(self, row):
        raise OSError("No space left on device")

    bench.mission()
    monkeypatch.setattr(MissionLog, "append", full)
    await bench.run()
    bench.ctx.write("ending", "The mission ends.", end_reason="ended_by_lead")
    bench.ctx.write("ended", "Ended by Sam.", end_reason="ended_by_lead", points=[])


async def test_the_rows_that_the_disk_refused_are_written_when_it_takes_rows_again(bench, monkeypatch):
    real = MissionLog.append
    await end_in_memory(bench, monkeypatch)
    await bench.after(ev.Tick())
    assert len(bench.on_disk()) == 3 and bench.ctx.unsaved() == 3
    monkeypatch.setattr(MissionLog, "append", real)
    await bench.after(ev.Tick())
    assert [row["event"] for row in bench.on_disk()][3:] == ["suspended", "ending", "ended"] and bench.ctx.unsaved() == 0


@pytest.mark.parametrize("takes_them", [True, False])
async def test_the_old_log_gets_its_last_rows_before_the_next_mission_begins(bench, monkeypatch, caplog, takes_them):
    real = MissionLog.append
    await end_in_memory(bench, monkeypatch)
    caplog.clear()
    if takes_them:
        monkeypatch.setattr(MissionLog, "append", real)
    (bench.folder / "m13").mkdir()
    bench.ctx.open_log("m13", str(bench.folder / "m13"))
    assert bench.on_disk()[-1]["event"] == ("ended" if takes_them else "plan_approved")
    lost = [said.getMessage() for said in caplog.records if said.levelname == "ERROR"]
    assert lost == ([] if takes_them else ["The disk did not take the last 3 rows of mission m12. They are lost."])
    assert bench.ctx.unsaved() == 0


async def test_the_reply_shows_the_state_right_after_the_own_row(bench):
    bench.mission()

    async def one_more_row(ctx):
        if ctx.state.last_event == 4:
            ctx.write("stop_seen", "A row of a step that ran after the reply.", robot_id="rover-01", cause="stop_all")

    bench.parts["ending"].does["go_on"] = one_more_row
    reply = await bench.engine.ask(ev.End(ACT))
    await bench.engine.drain()
    assert reply["state"] == "ending" and reply["last_event"] == 4
    assert bench.ctx.state.last_event == 5
    pages.check(reply, "hive.mission_state/v1")


async def test_a_suspension_by_the_lead_is_answered_with_the_suspended_state(bench):
    bench.mission()
    reply = await bench.engine.ask(ev.Suspend(ACT))
    assert (reply["state"], reply["suspend_cause"], reply["last_event"]) == ("suspended", "lead_hold", 4)
    assert bench.world.rows[-1]["operator_name"] == ACT["operator_name"]
    assert sent(bench.world, "snapshot") == [("snapshot",)]


async def test_a_refusal_is_the_reply_and_writes_nothing(bench):
    bench.mission()

    async def refuse(ctx, act):
        raise Refused("wrong_state", "The mission is not suspended.")

    bench.parts["resume"].does["on_resume"] = refuse
    with pytest.raises(Refused) as told:
        await bench.engine.ask(ev.Resume(ACT))
    assert told.value.refusal == "wrong_state" and bench.ctx.state.last_event == 3
    with pytest.raises(Refused):
        await bench.engine.ask(ev.Resume(ACT))  # a refusal is not kept: the same click is judged again
    assert len(bench.called("resume.on_resume")) == 2


async def test_shared_perception_that_is_down_refuses_an_act_and_suspends_nothing(bench):
    bench.mission()

    async def look(ctx, request):
        raise WorldDown("Shared perception did not answer.")

    bench.parts["poses"].does["view"] = look
    with pytest.raises(Refused) as told:
        await bench.engine.ask(ev.ViewAsk(build.example("executive", "view_request--kept-pictures")))
    assert told.value.refusal == "robot_not_ready" and bench.ctx.state.state == "executing"


# The same id again


def _row(event, **fields):
    async def write(ctx, *args):
        ctx.write(event, "A row of the handler.", **fields)

    return write


async def _grant(ctx, request):
    ctx.write("stop_seen", "A row of the handler.", robot_id="mule-01", cause="stop_all")
    return build.example("executive", "grant--motion-tests")


REPEATS = {
    "act_id": ("persons", "on_done", _row("person_step", task_id="t2", operator_name="Sam"), ev.StepDone("t2", ACT)),
    "message_id": ("intake", "on_message", _row("stop_seen", robot_id="mule-01", cause="stop_all"),
                   ev.Message(build.example("executive", "operator_message--hint"))),
    "request_id": ("leases", "on_composer_ask", _grant, ev.LeaseAsk(build.example("executive", "lease_request--mule-tests"))),
}


@pytest.mark.parametrize("field", REPEATS)
async def test_the_same_id_again_gets_the_same_reply_and_one_row(bench, field):
    module, function, does, event = REPEATS[field]
    bench.mission()
    bench.parts[module].does[function] = does
    first = await bench.engine.ask(event)
    again = await bench.engine.ask(event)
    await bench.engine.drain()
    assert first == again and len(bench.called(f"{module}.{function}")) == 1
    assert bench.ctx.state.last_event == 4
    other = type(event)(**{**vars(event), "reply": None})
    page = next(name for name, value in vars(other).items() if isinstance(value, dict))
    await bench.engine.ask(type(event)(**{**vars(other), page: {**getattr(other, page), field: "another-id"}}))
    assert len(bench.called(f"{module}.{function}")) == 2


async def test_the_same_answer_id_again_reaches_the_agent_once(bench):
    bench.mission()
    answer = build.example("executive", "answer--lead-allows-one-try") | {"attempt_id": FIRST}
    await bench.run()
    first = await bench.engine.ask(ev.HandUpAnswer(FIRST, answer))
    again = await bench.engine.ask(ev.HandUpAnswer(FIRST, answer))
    assert first == again and first["last_event"] == bench.ctx.state.last_event
    assert bench.events().count("answered") == 1 and len(sent(bench.agents, "answer")) == 1


async def test_an_act_and_a_request_with_the_same_text_as_id_do_not_meet(bench):
    bench.mission()
    request = build.example("executive", "lease_request--mule-tests") | {"request_id": ACT["act_id"]}
    await bench.engine.ask(ev.StepDone("t2", ACT))
    await bench.engine.ask(ev.LeaseAsk(request))
    assert len(bench.called("persons.on_done")) == 1 and len(bench.called("leases.on_composer_ask")) == 1


# Steps


async def test_settle_ends_when_a_step_changes_nothing(bench):
    bench.mission()
    await bench.run()
    assert bench.called("leases.give") == [(FIRST,)]  # the stand-in gives nothing, so the step comes back and is left
    await bench.after(ev.AppStreams(1))
    assert len(bench.called("leases.give")) == 1  # within the same moment it is not tried again
    bench.ctx.clock.set(bench.ctx.clock.t + 1.0)
    await bench.after(ev.Tick())
    assert len(bench.called("leases.give")) == 2


async def test_a_flow_that_never_ends_is_stopped_and_suspends(bench, monkeypatch):
    bench.mission()
    real = flow.next_step
    monkeypatch.setattr(flow, "next_step", lambda *args: flow.ShowPerson("t2"))
    await bench.after(ev.AppStreams(1))
    monkeypatch.setattr(flow, "next_step", real)
    assert len(bench.called("persons.show")) == SETTLE_MAX // 2
    assert bench.ctx.state.state == "suspended" and bench.ctx.state.suspend_cause == "failure"


async def test_an_exception_in_a_step_suspends_with_failure_and_the_loop_goes_on(bench):
    bench.mission()

    async def broken(ctx, attempt_id):
        raise KeyError("a bug in a step")

    bench.parts["leases"].does["give"] = broken
    await bench.run()
    assert bench.called("leases.give") == [(FIRST,)]
    assert bench.ctx.state.state == "suspended" and bench.ctx.state.suspend_cause == "failure"
    assert sent(bench.agents, "cancel")[0][1] == "rover-01"  # the suspension is the real one: the live attempt is canceled
    reply = await bench.engine.ask(ev.Message(build.example("executive", "operator_message--hint")))
    assert reply["state"] == "suspended" and len(bench.called("intake.on_message")) == 1


async def test_an_exception_in_the_flow_itself_suspends_and_the_loop_goes_on(bench, monkeypatch):
    bench.mission()

    def broken(*args):
        raise KeyError("a bug in the flow")

    real = flow.next_step
    monkeypatch.setattr(flow, "next_step", broken)
    await bench.after(ev.AppStreams(1))
    monkeypatch.setattr(flow, "next_step", real)
    assert bench.ctx.state.state == "suspended" and bench.ctx.state.suspend_cause == "failure"
    await bench.after(ev.AppStreams(2))
    assert bench.called("track.on_app_streams") == [(1,), (2,)]


async def test_an_exception_in_a_handler_suspends_and_the_next_event_is_handled(bench):
    bench.mission()

    async def broken(ctx, robot_id, status):
        raise ValueError("a bug in a handler")

    bench.parts["track"].does["on_status"] = broken
    await bench.after(ev.AgentStatus("rover-01", build.status(FIRST, "working")), ev.AppStreams(2))
    assert bench.ctx.state.suspend_cause == "failure" and bench.called("track.on_app_streams") == [(2,)]


async def test_a_step_that_finds_shared_perception_down_waits_and_suspends_nothing(bench):
    bench.mission()

    async def look(ctx, attempt_id):
        raise WorldDown("Shared perception did not answer.")

    bench.parts["leases"].does["give"] = look
    await bench.run()
    assert bench.ctx.state.state == "executing" and len(bench.called("leases.give")) == 1
    await bench.after(ev.AppStreams(1))  # the same moment: the step has to wait
    assert len(bench.called("leases.give")) == 1
    bench.ctx.clock.set(bench.ctx.clock.t + 1.0)
    await bench.after(ev.Tick())
    assert len(bench.called("leases.give")) == 2


async def test_the_feeds_of_one_stop_are_all_read_before_a_step_is_chosen(bench, monkeypatch):
    bench.mission()
    order, real = [], flow.next_step

    async def read(ctx, robot_id, state):
        order.append(robot_id)

    def choose(*args):
        order.append("step")
        return real(*args)

    bench.parts["track"].does["on_gateway"] = read
    monkeypatch.setattr(flow, "next_step", choose)
    await bench.after(*(ev.GatewayState(robot_id, build.gateway(robot_id)) for robot_id in ROBOTS))
    assert order[:4] == [*ROBOTS, "step"]


async def test_the_looks_that_wait_together_are_all_heard_before_a_step_is_chosen(bench, monkeypatch):
    bench.mission()
    heard, real = [], flow.next_step

    def choose(state, fleet, mem, *rest):
        heard.append(sorted(mem.observations))
        return real(state, fleet, mem, *rest)

    monkeypatch.setattr(flow, "next_step", choose)
    looks = [build.example("perception", "observation--red_from_drone") | {"observation_id": name} for name in ("o705", "o706", "o707")]
    await bench.after(*(ev.WorldObservation(look) for look in looks))
    assert heard[0] == ["o705", "o706", "o707"]


# Jobs


async def test_a_job_result_with_an_old_gen_is_dropped(bench):
    bench.mission()
    bench.ctx.mem.planner_gen = 2
    await bench.after(ev.PlannerDone(1, "late"), ev.PlannerDone(2, "fresh"))
    assert bench.called("intake.on_planner_done") == [(2, "fresh")]


async def test_a_job_ends_with_its_event_and_a_replaced_job_ends_with_none(bench):
    bench.mission()
    bench.ctx.mem.planner_gen = 2
    gate = asyncio.Event()

    async def slow():
        await gate.wait()
        return ev.PlannerDone(2, "replaced")

    async def quick():
        return ev.PlannerDone(2, "kept")

    bench.ctx.start_job("planner", slow())
    await asyncio.sleep(0)
    bench.ctx.start_job("planner", quick())
    gate.set()
    await bench.engine.drain()
    assert bench.called("intake.on_planner_done") == [(2, "kept")]


async def test_a_job_that_fails_suspends_with_failure(bench):
    bench.mission()

    async def broken():
        raise RuntimeError("a bug in a job")

    bench.ctx.start_job("handup:x", broken())
    await bench.engine.drain()
    assert bench.ctx.state.state == "suspended" and bench.ctx.state.suspend_cause == "failure"


async def test_a_closing_job_that_fails_does_not_hold_the_end(bench):
    bench.mission()
    await bench.after(ev.End(ACT))

    async def broken():
        raise RuntimeError("a bug in a job")

    bench.ctx.start_job("close", broken())
    await bench.engine.drain()
    assert bench.called("ending.on_closed") == [(None,)] and bench.ctx.state.state == "ending"


def asks(bench) -> None:
    """The agent asks something that the model or the lead may answer."""
    hand_up = build.example("executive", "hand_up--two-boxes")
    status = build.status(FIRST, "input_required", robot_id="rover-01", at=bench.ctx.clock.now(), words="I ask.", hand_up=hand_up)
    bench.ctx.write("agent_event", "The rover asks.", message=pages.check(status), attempt_id=FIRST, task_id="t1", robot_id="rover-01")


async def test_a_model_that_answers_after_the_lead_changes_nothing(bench):
    bench.mission()
    await bench.run()
    asks(bench)
    lead = build.example("executive", "answer--lead-allows-one-try") | {"attempt_id": FIRST}
    late = lead | {"answer_id": "ans-late", "answered_by": "model"}
    late.pop("operator_name")
    await bench.after(ev.HandUpAnswer(FIRST, lead), ev.HandUpModelDone(FIRST, "answered", late), ev.HandUpModelDone(FIRST, "quiet"))
    assert [call[2] for call in sent(bench.agents, "answer")] == [lead] and bench.ctx.state.state == "executing"


async def test_a_quiet_model_suspends_and_an_answering_model_reaches_the_agent(bench):
    bench.mission()
    await bench.run()
    asks(bench)
    answer = build.example("executive", "answer--lead-allows-one-try") | {"attempt_id": FIRST, "answered_by": "model"}
    answer.pop("operator_name")
    await bench.after(ev.HandUpModelDone(FIRST, "passed"))
    assert bench.ctx.state.state == "executing" and sent(bench.agents, "answer") == []
    await bench.after(ev.HandUpModelDone(FIRST, "answered", answer))
    assert sent(bench.agents, "answer")[0][2] == answer and bench.world.rows[-1]["decided_by"] == "model"
    asks(bench)
    await bench.after(ev.HandUpModelDone(FIRST, "quiet"))
    assert bench.ctx.state.state == "suspended" and bench.ctx.state.suspend_cause == "model_outage"
    row = next(row for row in bench.world.rows if row["event"] == "suspended")
    assert (row["robot_id"], row["attempt_id"]) == ("rover-01", FIRST)  # Resume waits for the check of this robot's model


async def test_the_rights_are_renewed_at_the_time_of_the_renewer_also_after_a_fault(tmp_path, monkeypatch):
    made, ticks, enough = Bench(tmp_path, monkeypatch), [], asyncio.Event()

    async def tick():
        ticks.append("tick")
        if len(ticks) == 1:
            raise OSError("one renewal did not go out")
        enough.set()

    made.parts["leases"].Renewer = lambda ctx: SimpleNamespace(every_s=0.01, tick=tick)
    await made.engine.start()
    try:
        await asyncio.wait_for(enough.wait(), 0.5)  # a third of M-lease-motion is 1 s
    finally:
        await made.engine.stop()


async def test_a_fault_in_the_watch_over_the_robots_does_not_stop_the_watch_over_a_handoff(bench, monkeypatch):
    bench.mission()
    await bench.run()
    seen = []

    async def broken(ctx):
        raise KeyError("a bug in the tick")

    async def watched(ctx):
        seen.append("watch_holds")

    async def again(ctx):
        seen.append("resend")

    bench.parts["track"].does["on_tick"] = broken
    monkeypatch.setattr(dispatch, "watch_holds", watched)
    monkeypatch.setattr(resend, "on_tick", again)
    await bench.after(ev.Tick())
    assert seen == ["watch_holds", "resend"]
    assert bench.ctx.state.suspend_cause == "failure"


async def test_a_lost_goal_goes_out_again_with_the_tick(bench):
    bench.mission()
    bench.agents.break_("rover-01")
    await bench.run()
    first = [call[2] for call in sent(bench.agents, "put_attempt")]
    assert [goal["attempt_id"] for goal in first] == [FIRST]
    bench.agents.fix("rover-01")
    for _ in range(2):  # the session was lost too, and it goes out first
        bench.ctx.clock.set(bench.ctx.clock.t + 1)
        await bench.after(ev.Tick())
    assert [call[2] for call in sent(bench.agents, "put_attempt")] == first * 2
    assert bench.ctx.state.attempts[FIRST].receipt


async def test_a_checked_model_is_logged_only_while_a_mission_is_open(bench):
    slot = build.slot("planner")
    await bench.after(ev.ModelChecked(slot))
    assert bench.world.rows == []
    bench.mission()
    await bench.after(ev.ModelChecked(slot))
    assert bench.world.rows[-1]["event"] == "model_checked" and bench.world.rows[-1]["message"] == slot


async def test_the_engine_hands_the_test_of_the_planner_to_its_steps(bench):
    async def check() -> str | None:
        return None

    made = Engine(bench.ctx.settings, bench.ctx.margins, bench.world.clock, build.FakeIds(), agents=bench.agents,
                  gateways=FakeGateways(), composer=bench.composer, world=bench.world, models=FakeModels(), slots=FakeSlots(),
                  planner_check=check)
    assert made.ctx.planner_check is check


# The stream of rows


async def test_rows_after_has_no_gap_and_no_double_row(bench):
    bench.mission()
    stream = bench.engine.rows_after(1)
    got = [await anext(stream)]  # row 2 is read; the stream listens from here on
    bench.ctx.write("stop_seen", "Row 4.", robot_id="mule-01", cause="stop_all")
    got.append(await anext(stream))
    bench.ctx.write("stop_seen", "Row 5.", robot_id="mule-01", cause="stop_all")
    got += [await anext(stream), await anext(stream)]
    assert [row["seq"] for row in got] == [2, 3, 4, 5]
    waiting = asyncio.ensure_future(anext(stream))
    await asyncio.sleep(0)
    assert not waiting.done()
    bench.ctx.write("stop_seen", "Row 6.", robot_id="mule-01", cause="stop_all")
    assert (await waiting)["seq"] == 6
    await stream.aclose()
    bench.ctx.write("stop_seen", "Row 7, for nobody.", robot_id="mule-01", cause="stop_all")


async def test_rows_after_follows_into_the_next_mission(bench):
    bench.mission()
    bench.ctx.write("ending", "The mission ends.", end_reason="ended_by_lead")
    bench.ctx.write("ended", "Ended.", **{key: build.example("executive", "log_event--ended")[key] for key in ("end_reason", "points")})
    stream = bench.engine.rows_after(4)
    assert (await anext(stream))["event"] == "ended"
    bench.ctx.mem.planner_gen = 4
    (bench.folder / "m13").mkdir()
    bench.ctx.open_log("m13", str(bench.folder / "m13"))
    assert bench.ctx.state.state is None and bench.ctx.mem.planner_gen == 5 and bench.ctx.mem.executive_epoch == "ex-88f0"
    bench.ctx.write("mission_created", "Mission m13.", message=REQUEST, operator_name=REQUEST["operator_name"])
    row = await anext(stream)
    assert (row["mission_id"], row["seq"]) == ("m13", 1)
    await stream.aclose()


async def test_a_row_that_makes_a_task_fail_saves_the_last_minute(bench):
    bench.mission()
    await bench.run()
    assert sent(bench.world, "snapshot") == []
    ids = {"attempt_id": FIRST, "task_id": "t1", "robot_id": "rover-01"}
    bench.ctx.write("agent_event", "Failed.", message=build.status(FIRST, "failed", robot_id="rover-01", reason="PATH_BLOCKED"), **ids)
    assert bench.ctx.state.tasks["t1"].state == "failed" and sent(bench.world, "snapshot") == [("snapshot",)]


# Another map


def other_map(request=None):
    return {"answer": {"map_session": "m12.s2"}}


async def test_an_answer_from_another_map_ends_the_mission_as_map_lost(bench):
    bench.mission()
    await bench.run()
    assert bench.ctx.state.attempts[FIRST].state == "submitted"  # a task runs
    bench.world.answers["query"] = other_map
    change = {"seq": 1, "store_version": 500, "mission_id": "m12", "kind": "changed", "thing": "mission", "name": "m12"}
    await bench.after(ev.WorldChange(change))
    assert bench.called("ending.begin") == [("map_lost",)]
    assert bench.ctx.state.state == "ending" and bench.ctx.state.ending_reason == "map_lost"
    await bench.ctx.world.call("query", sent(bench.world, "call")[-1][2])  # while it ends, the other map is no news


@pytest.mark.parametrize("where", ["step", "act", "job"])
async def test_another_map_in_a_step_an_act_or_a_job_ends_the_mission(bench, where):
    async def ask(ctx, *args):
        await ctx.world.call("since", {"seq": 0, "max_count": 1})

    bench.world.answers["since"] = other_map
    bench.mission()
    if where == "step":
        bench.parts["leases"].does["give"] = ask
        await bench.run()
    elif where == "act":
        bench.parts["intake"].does["on_message"] = ask
        reply = await bench.engine.ask(ev.Message(build.example("executive", "operator_message--hint")))
        assert reply["state"] == "ending"
    else:
        bench.ctx.start_job("planner", ask(bench.ctx))
        await bench.engine.drain()
    assert bench.called("ending.begin") == [("map_lost",)]
    assert bench.ctx.state.ending_reason == "map_lost"


async def test_the_map_of_the_mission_is_the_one_that_open_mission_named(bench):
    assert bench.ctx.mem.map_session is None
    await bench.ctx.world.call("since", {"seq": 0, "max_count": 1})  # without a mission there is no map to compare with
    await bench.ctx.world.call("open_mission", {"mission_id": "m12", "robot_ids": list(ROBOTS)})
    assert bench.ctx.mem.map_session == "m12.s1"
    bench.mission()
    bench.world.answers["since"] = other_map
    with pytest.raises(MapLost):
        await bench.ctx.world.call("since", {"seq": 0, "max_count": 1})


# What shared perception says


async def test_a_gap_in_the_changes_is_read_again(bench):
    bench.mission()
    change = {"seq": 7, "store_version": 500, "mission_id": "m12", "kind": "changed", "thing": "object", "name": "box_17"}
    await bench.after(ev.WorldChange(change))
    assert sent(bench.world, "call") == [] and bench.ctx.mem.changes_seq == 7
    bench.ctx.mem.tried["CheckArena"] = bench.ctx.clock.mono()
    await bench.after(ev.WorldChange(change | {"seq": 8}))
    assert sent(bench.world, "call") == [] and bench.ctx.mem.tried == {}
    await bench.after(ev.WorldChange(change | {"seq": 11}))
    assert sent(bench.world, "call") == [("call", "since", {"seq": 8, "max_count": dispatch.SINCE_MAX})]
    assert bench.ctx.mem.changes_seq == 11


async def test_topics_fill_the_notes_and_a_pose_at_the_goal_is_the_arrival(bench):
    bench.mission()
    look = next(body for body in BODIES if body.get("schema") == "hive.goal/v1" and "pose_goal" in body)
    robot_id, attempt_id, place = look["robot_id"], look["attempt_id"], look["pose_goal"]["pose"]
    ids = {"attempt_id": attempt_id, "task_id": attempt_id.split(".")[2], "robot_id": robot_id}
    bench.ctx.write("dispatch_intent", "Sent.", message=look | {"kind": "observe"}, **ids)
    bench.ctx.write("agent_event", "Works.", message=build.status(attempt_id, "working", robot_id=robot_id), **ids)
    far = {"robot_id": robot_id, "pose": place | {"x_m": place["x_m"] + 1.0}, "state": "good", "captured_at": 1798113700.0,
           "corrected_at": 1798113700.0, "frame_version": 1, "observation_id": "o1"}
    there = far | {"pose": dict(place), "captured_at": 1798113704.5}
    await bench.after(ev.RobotPose(far))
    assert bench.ctx.fleet.robots[robot_id].pose == far and f"at:{attempt_id}" not in bench.ctx.mem.waits
    await bench.after(ev.RobotPose(there), ev.RobotPose(there | {"captured_at": 1798113709.0}))
    assert bench.ctx.mem.waits[f"at:{attempt_id}"] == 1798113704.5  # the first time it stood there
    await bench.after(ev.WorldObservation({"observation_id": "o7", "robot_id": robot_id}),
                      ev.WorldView({"picture_id": "p3", "file": "views/p3.jpg"}))
    assert bench.ctx.mem.observations["o7"]["robot_id"] == robot_id and bench.ctx.mem.pictures == {"p3": "views/p3.jpg"}
