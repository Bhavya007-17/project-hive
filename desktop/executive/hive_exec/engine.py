"""The engine: one queue and one writer. Every input is an event; one is handled at a time; the row comes before the act.

The handlers and steps of the other modules are loaded when they are called, so that this file needs none of them at import.
"""

import asyncio
import importlib
import logging
import sqlite3
from collections import deque
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from hive_common import pages

from . import dispatch, flow, fold, resend, restart, rules, view
from . import events as ev
from .clock import Clock
from .ctx import Ctx
from .errors import DiskRefused, MapLost, NotFound, Refused, WorldDown
from .ids import Ids
from .log import MissionLog
from .margins import Margins
from .ports import AgentsPort, ComposerPort, GatewaysPort, ModelsPort, SlotsPort, WorldPort
from .settings import Settings
from .types import Fleet, Memory

log = logging.getLogger(__name__)

SETTLE_MAX = 200  # steps after one event; more is a bug
SNAPSHOT_EVENTS = ("stop_seen", "suspended")
SENDING = ("dispatch_intent", "grant")  # rows that let a robot act: never without the disk
ID_FIELDS = ("act_id", "message_id", "answer_id", "question_id", "request_id")
_TOGETHER = ((ev.GatewayState,), (ev.WorldObservation, ev.RobotPose))  # events that are read with the others of their kind that wait


# Event -> module and function. The function gets the context and the fields of the event in their order.
HANDLERS: dict[type, tuple[str, str]] = {
    ev.StartMission: ("intake", "on_start"), ev.AnswerQuestion: ("intake", "on_question_answer"),
    ev.Message: ("intake", "on_message"), ev.Approve: ("intake", "on_approval"), ev.Resume: ("resume", "on_resume"),
    ev.StepDone: ("persons", "on_done"), ev.StepCannot: ("persons", "on_cannot"), ev.ReleaseLease: ("leases", "on_release"),
    ev.LeaseAsk: ("leases", "on_composer_ask"), ev.LeaseRenew: ("leases", "on_composer_renew"),
    ev.LeaseBack: ("leases", "on_composer_back"), ev.ViewAsk: ("poses", "view"), ev.FrameAsk: ("poses", "frame"),
    ev.AppStreams: ("track", "on_app_streams"), ev.AgentHello: ("track", "on_hello"), ev.AgentStatus: ("track", "on_status"),
    ev.AgentProof: ("track", "on_proof"), ev.AgentBeat: ("track", "on_beat"), ev.AgentStream: ("track", "on_stream"),
    ev.GatewayState: ("track", "on_gateway"), ev.GatewayStream: ("track", "on_gateway_stream"),
    ev.RobotRecord: ("track", "on_record"), ev.CloseDone: ("ending", "on_closed"),
}
# Step of the flow -> module, function and what it gets after the fields of the step.
STEPS: dict[type, tuple] = {
    flow.SendSession: ("dispatch", "send_session"), flow.CloseMission: ("ending", "go_on"),
    flow.FreshLooks: ("resume", "fresh_looks"), flow.AskPlanner: ("intake", "ask_planner"),
    flow.CheckBefore: ("dispatch", "check_before"), flow.GiveGrants: ("leases", "give"),
    flow.StepAside: ("aside", "step"),
    flow.AnswerHandUp: ("handups", "settle"), flow.CheckAfter: ("dispatch", "check_after"),
    flow.TakeDeck: ("leases", "revoke", "The task is done, so the deck is given back."),
    flow.CloseClaim: ("poses", "close_claim"), flow.Recover: ("intake", "recover"), flow.CheckArena: ("dispatch", "check_arena"),
    flow.CheckPerson: ("persons", "check"), flow.ShowPerson: ("persons", "show"), flow.SendTask: ("dispatch", "send_task"),
    flow.NextStage: ("intake", "next_stage"), flow.BeginEnding: ("ending", "begin"),
}


def _says_saved(fields: dict) -> bool:
    """The end of a mission says that the log is saved. That is true only when the disk has this row too."""
    return any(p["point"] == "log_saved" and p["result"] == "done" for p in fields.get("points", ()))


def part(name: str) -> Any:
    """A module of another work package, loaded at the call."""
    return importlib.import_module(f"{__package__}.{name}")


class Engine:
    def __init__(self, settings: Settings, margins: Margins, clock: Clock, ids: Ids, *, agents: AgentsPort,
                 gateways: GatewaysPort, composer: ComposerPort, world: WorldPort, models: ModelsPort, slots: SlotsPort,
                 planner_ok: Callable[[], str | None] = lambda: None,
                 planner_check: Callable[[], Awaitable[str | None]] | None = None,
                 robot_ok: Callable[[str], str | None] | None = None,
                 robots_check: Callable[[list[str]], Awaitable[str | None]] | None = None) -> None:
        self._budgets = {name: int(margins.number(name)) for name in restart.BUDGETS}
        self.ctx = Ctx(settings, margins, clock, ids, agents, gateways, composer, dispatch.SessionGuard(world, lambda: self.ctx), models,
                       slots, fold.start(self._budgets), Fleet(), Memory(executive_epoch=ids.epoch()), self._write,
                       self._start_job, self._drop_job, self._open_log, planner_ok,
                       unsaved=lambda: len(self._unwritten))
        if planner_check:
            self.ctx.planner_check = planner_check
        if robot_ok:
            self.ctx.robot_ok = robot_ok
        if robots_check:
            self.ctx.robots_check = robots_check
        self.ready = False
        self.last_step_mono = clock.mono()  # steady time of the last finished event or step, for the watchdog
        self._queue: deque[ev.Event] = deque()
        self._wake = asyncio.Event()
        self._turn = asyncio.Lock()
        self._log: MissionLog | None = None
        self._unwritten: list[dict] = []  # rows since the disk refused one: kept in memory until it takes them
        self._disk_ok = True
        self._streams: list[asyncio.Queue] = []
        self._jobs: dict[str, asyncio.Task] = {}
        self._tasks: list[asyncio.Task] = []
        self._followed: set[str] = set()
        self._mission_id: str | None = None
        self._stopped = False

    # Start and stop

    async def start(self) -> None:
        ctx, folder = self.ctx, self.ctx.settings.missions_dir
        await ctx.world.start(self.put)  # first: the rows of a restart are published there
        await ctx.composer.start(self.put)
        if not await restart.load(ctx, folder) and ctx.state.mission_id:
            try:  # the newest ended mission, for the app's event stream
                self._log, self._mission_id = MissionLog.open(folder / ctx.state.mission_id), ctx.state.mission_id
            except FileNotFoundError:
                pass
        try:
            records = await ctx.composer.robots()
        except OSError as error:
            log.warning("The Composer does not answer at the start: %s", error)
            records = []
        else:
            ctx.fleet.composer_ok = True
        for record in records:
            self.put(ev.RobotRecord(record))
        await self._turns()  # not drain: a mission that was ending waits up to two minutes for shared perception
        self.ready = True
        self._tasks = [asyncio.create_task(self._loop()), asyncio.create_task(self._every(rules.TICK_S, self._tick)),
                       asyncio.create_task(self._renew())]

    async def stop(self) -> None:
        """Stops the tasks and writes nothing: the next start finds an unfinished mission and suspends it."""
        self._stopped = True
        for task in [*self._tasks, *self._jobs.values()]:
            task.cancel()
        await asyncio.gather(*self._tasks, *self._jobs.values(), return_exceptions=True)
        self._tasks, self._jobs = [], {}
        ctx = self.ctx
        for port in (ctx.agents, ctx.gateways, ctx.composer, ctx.world):
            await port.stop()
        for stream in self._streams:
            stream.put_nowait(None)
        if self._log:
            self._log.close()
            self._log = None

    async def _every(self, seconds: float, call: Callable[[], Awaitable[None] | None]) -> None:
        while True:
            await asyncio.sleep(seconds)
            if (made := call()) is not None:
                await made

    def _tick(self) -> None:
        self.put(ev.Tick())

    async def _renew(self) -> None:
        """A task of its own, so that a slow step cannot let a right to move run out."""
        renewer = part("leases").Renewer(self.ctx)

        async def tick() -> None:
            try:
                await renewer.tick()
            except Exception:
                log.exception("The renewer of the right to move failed once.")

        await self._every(renewer.every_s, tick)

    async def _follow(self, robot_id: str) -> None:
        if robot_id not in self._followed:
            self._followed.add(robot_id)
            await self.ctx.agents.start([robot_id], self.put)
            await self.ctx.gateways.start([robot_id], self.put)

    # The queue

    def put(self, event: ev.Event) -> None:
        if self._stopped:
            if (reply := getattr(event, "reply", None)) is not None and not reply.done():
                reply.set_exception(Refused("wrong_state", "The Executive is stopping."))
            return
        self._queue.append(event)
        self._wake.set()

    async def ask(self, event: ev.Event) -> Any:
        reply = asyncio.get_running_loop().create_future()
        self.put(type(event)(**{**vars(event), "reply": reply}))
        return await reply

    async def drain(self) -> None:
        """Handles until the queue is empty, no step is left and no job runs."""
        while True:
            await self._turns()
            if self._jobs:  # a job stays in the list until its event is in the queue
                await asyncio.wait(list(self._jobs.values()), return_when=asyncio.FIRST_COMPLETED)
                await asyncio.sleep(0)
            elif not self._queue:
                return

    async def _loop(self) -> None:
        while True:
            await self._wake.wait()
            await self._turns()

    async def _turns(self) -> None:
        async with self._turn:
            self._wake.clear()
            while self._queue:
                await self._take(self._queue.popleft())
                self.last_step_mono = self.ctx.clock.mono()

    async def _take(self, event: ev.Event) -> None:
        """One event: its handler, the reply, then every step that the new state allows."""
        reply = getattr(event, "reply", None)
        try:
            answer = await self._answer(event)
            # The feeds of one STOP ALL are taken together before anything is decided, and so are the looks that wait together:
            # a row such as fresh_look names every look that it rests on.
            together = next((kinds for kinds in _TOGETHER if isinstance(event, kinds)), ())
            for other in [e for e in self._queue if isinstance(e, together)]:
                self._queue.remove(other)
                await self._handle(other)
        except (Refused, NotFound) as error:
            self._reply(reply, error)
        except WorldDown as error:
            self._reply(reply, Refused("robot_not_ready", str(error)))
        except MapLost as error:
            await self._map_lost(error)
            self._reply(reply, view.mission_state(self.ctx.state, with_plan=False))
        except Exception as error:
            await self._failed(f"{type(event).__name__}", error)
            self._reply(reply, error)
        else:
            self._reply(reply, answer)
        await self._settle()

    @staticmethod
    def _reply(reply: asyncio.Future | None, answer: Any) -> None:
        if reply is None or reply.done():
            if isinstance(answer, Refused | NotFound):
                log.warning("Refused without anybody waiting: %s", answer)
        elif isinstance(answer, Exception):
            reply.set_exception(answer)
        else:
            reply.set_result(answer)

    async def _answer(self, event: ev.Event) -> Any:
        """The handler, once for each id of an operator's page: the same id again gets the same reply and changes nothing."""
        key = _id_of(event)
        replies = self.ctx.mem.replies
        if key and key in replies:
            return replies[key]
        answer = await self._handle(event)
        if hasattr(event, "reply") and answer is None:
            answer = view.mission_state(self.ctx.state, with_plan=False)  # the state right after the operator's own row
        if key:
            replies[key] = answer
        return answer

    async def _settle(self) -> None:
        ctx, last = self.ctx, None
        for _ in range(SETTLE_MAX):
            ctx = self.ctx
            try:
                step = flow.next_step(ctx.state, ctx.fleet, ctx.mem, ctx.margins, ctx.clock.now(), ctx.clock.mono())
            except Exception as error:
                await self._failed("the choice of the next step", error)
                return
            if step is None:
                return
            if step == last:  # it ran and nothing changed: it waits for the next tick or the next change of the world
                flow.note_try(ctx.mem, step, ctx.clock.mono())
                last = None
                continue
            last = step
            try:
                await self._run(step)
            except (WorldDown, Refused, NotFound) as error:
                log.info("%s waits: %s", flow.name_of(step), error)
                flow.note_try(ctx.mem, step, ctx.clock.mono())
            except MapLost as error:
                await self._map_lost(error)
            except Exception as error:
                flow.note_try(ctx.mem, step, ctx.clock.mono())
                await self._failed(flow.name_of(step), error)
            self.last_step_mono = ctx.clock.mono()
        await self._failed("settle", RuntimeError(f"More than {SETTLE_MAX} steps followed one event; the last was {last}."))

    async def _failed(self, where: str, error: Exception) -> None:
        """A bug, or a disk that refuses: logged with its text, and the mission is suspended. The loop goes on."""
        log.error("%s failed: %r", where, error, exc_info=error)
        if isinstance(error, DiskRefused):
            self._disk_ok = False  # from here on the rows live in memory until the disk takes them; the refused row never happened
        try:
            await part("suspend").suspend(self.ctx, "failure")
        except Exception:
            log.exception("The suspension after the fault failed too.")

    async def _map_lost(self, error: Exception) -> None:
        log.error("The map is lost: %s", error)
        try:
            await part("ending").begin(self.ctx, "map_lost")
        except Exception as second:
            await self._failed("ending after a lost map", second)

    # Rows

    def _write(self, event: str, words: str, **fields: Any) -> dict:
        ctx = self.ctx
        state = ctx.state
        row = {"schema": "hive.log_event/v1", "mission_id": state.mission_id or self._mission_id, "seq": state.last_event + 1,
               "at": ctx.clock.now(), "event": event, "words": words, **fields}
        pages.check(row)
        if self._log is None:
            raise RuntimeError(f"A row {event} was written, but no mission log is open.")
        if self._disk_ok or event in SENDING or _says_saved(fields):
            try:
                self._save_rest()  # after a refusal the disk gets every row before a robot is sent off again
                self._log.append(row)
                self._disk_ok = True
            except Exception as error:
                raise DiskRefused(f"The mission log did not take row {row['seq']} ({event}): {error}") from error
        else:
            self._unwritten.append(row)
        failed = {task_id for task_id, rec in state.tasks.items() if rec.state == "failed"}
        fold.fold(state, row)
        for stream in self._streams:
            stream.put_nowait(row)
        ctx.world.publish_row(row)
        if event in SNAPSHOT_EVENTS or any(rec.state == "failed" and task_id not in failed for task_id, rec in state.tasks.items()):
            ctx.world.snapshot()
        return row

    def _save_rest(self) -> None:
        """Gives the disk the rows that it refused, oldest first. It counts as good again when it has taken the last of them."""
        while self._unwritten:
            self._log.append(self._unwritten[0])
            del self._unwritten[0]
            self._disk_ok = not self._unwritten

    def _open_log(self, mission_id: str, folder: str) -> None:
        ctx, old_log = self.ctx, self._log
        with suppress(Exception):
            self._save_rest()
        try:
            self._log = MissionLog.create(Path(folder), mission_id)
        except (OSError, sqlite3.Error) as error:
            raise DiskRefused(f"The log of mission {mission_id} cannot be made: {error}") from error
        if self._unwritten:
            log.error("The disk did not take the last %d rows of mission %s. They are lost.", len(self._unwritten), self._mission_id)
        if old_log:
            old_log.close()
        self._unwritten, self._disk_ok, self._mission_id = [], True, mission_id
        if ctx.state.mission_id != mission_id:  # a mission after an ended one starts from nothing
            old = ctx.mem
            ctx.state = fold.start(self._budgets)
            feeds = {name: mono for name, mono in old.waits.items() if name.startswith("feed:")}  # a closed feed stays closed
            # Every mission counts its looks and its tasks from 1, so a note about look o510 or task t13 says nothing here.
            replies = {name: reply for name, reply in old.replies.items() if not name.startswith(("match:", "taken:"))}
            ctx.mem = Memory(executive_epoch=old.executive_epoch, planner_gen=old.planner_gen + 1, map_session=old.map_session,
                             composer_grant=old.composer_grant, replies=replies, zones=old.zones,
                             model_versions=old.model_versions, waits=feeds)

    async def rows_after(self, after: int) -> AsyncIterator[dict]:
        """The rows of the open mission after `after`, then every new one as it is written."""
        stream: asyncio.Queue = asyncio.Queue()
        self._streams.append(stream)
        try:
            last, mission_id = after, self.ctx.state.mission_id
            past = [*(self._log.rows(after) if self._log else []), *(row for row in self._unwritten if row["seq"] > after)]
            for row in past:
                last = row["seq"]
                yield row
            while (row := await stream.get()) is not None:
                if row["mission_id"] != mission_id:  # the next mission counts from 1 again
                    last, mission_id = 0, row["mission_id"]
                if row["seq"] > last:
                    last = row["seq"]
                    yield row
        finally:
            self._streams.remove(stream)

    rows = rows_after

    # Jobs

    def _start_job(self, name: str, coroutine: Awaitable[ev.Event]) -> None:
        self._drop_job(name)
        task = self._jobs[name] = asyncio.ensure_future(coroutine)
        task.add_done_callback(lambda done: self._job_done(name, done))

    def _drop_job(self, name: str) -> None:
        if task := self._jobs.pop(name, None):
            task.cancel()

    def _job_done(self, name: str, task: asyncio.Task) -> None:
        if self._jobs.get(name) is task:
            del self._jobs[name]
        if task.cancelled():
            return
        if error := task.exception():
            self.put(_JobFailed(name, error))
        elif isinstance(event := task.result(), ev.Event):
            self.put(event)

    # Events

    async def _handle(self, event: ev.Event) -> Any:
        ctx = self.ctx
        if found := HANDLERS.get(type(event)):
            if isinstance(event, ev.RobotRecord):
                await self._follow(event.record["robot_id"])
            answer = await getattr(part(found[0]), found[1])(ctx, *(v for name, v in vars(event).items() if name != "reply"))
            if isinstance(event, ev.AgentHello):  # every hello is followed by a session, also right after a failed one
                ctx.mem.tried.pop(flow.name_of(flow.SendSession(event.robot_id)), None)
            return answer
        match event:
            case ev.Tick():
                with suppress(Exception):  # a disk that still refuses is asked again at the next tick
                    self._save_rest()
                try:
                    await part("track").on_tick(ctx)
                finally:  # a fault in one of them keeps neither of the others from its work
                    try:
                        await dispatch.watch_holds(ctx)
                    finally:
                        await resend.on_tick(ctx)
            case ev.Suspend(act=act):
                await part("suspend").suspend(ctx, "lead_hold", act=act)
            case ev.End(act=act):
                await part("ending").begin(ctx, "ended_by_lead", act)
            case ev.HandUpAnswer(attempt_id=attempt_id, answer=answer):
                part("handups").check_lead_answer(ctx.state, attempt_id, answer)
                await dispatch.send_answer(ctx, attempt_id, answer)
            case ev.AgentBye(robot_id=robot_id):
                await part("track").on_stream(ctx, robot_id, False)
            case ev.ComposerStream(is_open=is_open):
                ctx.fleet.composer_ok = is_open
            case ev.WorldChange(change=change):
                await dispatch.on_change(ctx, change)
            case ev.WorldObservation(observation=observation):
                ctx.mem.observations[observation["observation_id"]] = observation
            case ev.WorldView(view=picture):
                ctx.mem.pictures[picture["picture_id"]] = picture["file"]
            case ev.RobotPose(pose=pose):
                dispatch.on_pose(ctx, pose)
            case ev.PlannerDone(gen=gen, result=result):
                if gen == ctx.mem.planner_gen:  # the result of a job that was dropped in the meantime counts for nothing
                    await part("intake").on_planner_done(ctx, gen, result)
            case ev.ModelChecked(slot=slot):
                if ctx.state.state in dispatch.OPEN:
                    passed = (slot.get("last_check") or {}).get("passed")
                    said = "passed its check" if passed else "did not pass its check" if passed is False else "was set"
                    ctx.write("model_checked", f"The model for the job {slot['job']} {said}: {slot.get('model_id', 'none')}."[:200],
                              message=slot)
            case ev.HandUpModelDone(attempt_id=attempt_id, result=result, answer=answer):
                attempt = ctx.state.attempts.get(attempt_id)
                if ctx.state.state != "executing" or not attempt or attempt.state != "input_required" or not attempt.hand_up:
                    return None  # the question was answered or taken back in the meantime
                if result == "answered":  # "passed": the question stays open for the lead
                    await dispatch.send_answer(ctx, attempt_id, answer)
                elif result == "quiet":
                    await part("suspend").suspend(ctx, "model_outage", robot_id=attempt.robot_id, attempt_id=attempt_id)
            case _JobFailed(name=name, error=error):
                if isinstance(error, MapLost):
                    raise error
                await self._failed(f"the job {name}", error)
                if name == "close":  # no answer will come: the checklist goes on without it
                    await part("ending").on_closed(ctx, None)
        return None

    async def _run(self, step: flow.Step) -> None:
        module, name, *more = STEPS[type(step)]
        await getattr(part(module), name)(self.ctx, *vars(step).values(), *more)


@dataclass(frozen=True)
class _JobFailed(ev.Event):
    """A job ended with an exception instead of its event."""

    name: str
    error: BaseException


def _id_of(event: ev.Event) -> str | None:
    """The id of an operator's page, with the kind of the event, because lease and view requests number on their own."""
    for value in vars(event).values() if hasattr(event, "reply") else ():
        if isinstance(value, dict):
            for field in ID_FIELDS:
                if field in value:
                    return f"{type(event).__name__}.{field}:{value[field]}"
    return None
