"""Runs the real engine of the Executive in the pretend world, second by second, with a pretend person at the app.

A test helper. The planner's answers come from the caller: a list, or a function that may ask a real model. Beside the
engine a watch looks at the world itself, at every second, and notes each breach of a safety rule. What comes out shows how
the Executive thinks and reacts in a made-up world; it is no proof of anything about real robots.
"""

import asyncio
import copy
import inspect
import json
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from hive_common import pages
from hive_common.model_types import ModelAnswer, ModelAsk

from .. import events as ev
from .. import leases
from ..clock import FakeClock
from ..errors import NotFound, Refused
from ..ids import FakeIds
from ..margins import Margins
from ..settings import Settings
from ..types import AttemptRec
from . import build, script
from .fakes import FakeComposer, FakeGateways, FakeSlots
from .player import _Played
from .pretend_robots import PretendAgents, Robot
from .pretend_world import DRONE, HALF, MULE, ROVER, ZONES, Box, PretendWorld, limit

ALLOW = ("next_stage", "extra_look", "repeat_after_look", "reorder")  # contracts/executive/examples/approval--approve.json
LEAD_WAIT_S = 30  # guess: a mission that waits this long for a person who says nothing goes no further
CLICK_WAIT_S = 30.0  # real seconds: a click without an answer is a bug of the Executive, but a slow computer is none
PLAN_WAIT_S = 740.0  # real seconds for a real model: a little more than four times M-quiet, for a plan and its repair, each asked twice

# The first five are where the recorded mission has its boxes (contracts/mission/mission.jsonl, line 71 on), the last one is its red box.
SPOTS = (("box_1", 2.9, 1.1), ("box_2", 3.8, 0.4), ("box_3", 3.02, -1.0), ("box_4", 4.2, -0.9), ("box_5", 3.5, 1.5), ("box_6", 2.41, -0.63))
RED = "box_6"


def six_boxes() -> list[Box]:
    return [Box(name, x, y, "red" if name == RED else "brown") for name, x, y in SPOTS]


def ready_package(robot_id: str) -> dict:
    """The example package as it is after the motion tests: every skill tested, and with the outline that a person measures."""
    package = script.allow_tested(build.package(robot_id))
    if robot_id != DRONE and not any(fact["kind"] == "footprint" for fact in package["facts"]):
        length, width = HALF[robot_id]
        package["facts"].append({
            "id": "base.footprint", "kind": "footprint", "status": "confirmed", "unit": "m",
            "sources": [build.example("package", "source--measured") | {"measured_by": robot_id}],
            "value": [[length, width], [length, -width], [-length, -width], [-length, width]]})
    return package


class _Gateways(FakeGateways):
    """GatewaysPort: a stop latches the robot."""

    def __init__(self, robots: dict[str, Robot]) -> None:
        super().__init__()
        self.robots = robots

    async def stop_robot(self, robot_id: str, request: dict) -> None:
        await super().stop_robot(robot_id, request)
        self.robots[robot_id].stop(request["cause"])


class _Planner:
    """ModelsPort: the caller's answers. `asked` keeps every question."""

    def __init__(self, answers: Iterable[Any] | Callable[[ModelAsk], Any]) -> None:
        self.answers = answers if callable(answers) else iter(list(answers))
        self.asked: list[ModelAsk] = []
        self.thinking = 0

    async def ask(self, ask: ModelAsk) -> ModelAnswer:
        self.asked.append(ask)
        self.thinking += 1
        try:
            if callable(self.answers):
                answer = self.answers(ask)
                answer = await answer if inspect.isawaitable(answer) else answer
            else:
                answer = next(self.answers, None)
        finally:
            self.thinking -= 1
        if answer is None:
            return ModelAnswer("quiet", reason="The test gives no further answer.")
        return answer if isinstance(answer, ModelAnswer) else ModelAnswer("answered", text=json.dumps(answer))

    def questions(self) -> list[str]:
        """The newest message of every question, as the model reads it."""
        return [str(ask.messages[-1]["content"]) for ask in self.asked]


class Run:
    """One mission in the pretend world. Change `world`, `robots` or the person's answers before or between the seconds."""

    def __init__(self, tmp: Path, answers: Iterable[Any] | Callable[[ModelAsk], Any], *, boxes: list[Box] | None = None,
                 side_reach: bool = True, packages: dict[str, dict] | None = None, words: str = "Bring the red box to home base.") -> None:
        self.clock, self.words = FakeClock(), words
        missions = tmp / "missions"
        missions.mkdir(parents=True, exist_ok=True)
        page = build.margins()
        (tmp / "margins.json").write_text(json.dumps(page), "utf-8")
        self.margins = Margins(page)
        self.settings = Settings(missions_dir=missions, margins_file=tmp / "margins.json")
        self.packages = packages or {robot_id: ready_package(robot_id) for robot_id in (ROVER, MULE, DRONE)}
        self.world = PretendWorld(self.clock, missions, self.packages, boxes or six_boxes(), side_reach=side_reach)
        self.robots = {robot_id: Robot(body, self.world) for robot_id, body in self.world.bodies.items()}
        self.agents, self.gateways, self.planner = PretendAgents(self.robots), _Gateways(self.robots), _Planner(answers)
        self.composer = FakeComposer()
        for robot_id, package in self.packages.items():
            self.composer.records.append(build.record(robot_id, version=package["version"], package_hash=package["package_hash"]))
            self.composer.packages[robot_id, package["version"]] = package
        # The person at the app. A test may replace these.
        self.decide: Callable[[dict], str | None] = lambda plan: "approve"  # approve, reject, edit, or None: says nothing
        self.allow: tuple[str, ...] = ALLOW
        self.reply: Callable[[dict], dict | None] = lambda question: None  # an answer to a question of the Executive
        self.lead: Callable[[dict], ev.Event | None] = lambda ask: None  # what the lead does when the Executive asks for a decision
        self.person_works = True
        self.later: list[tuple[Callable[[], bool], Callable[[], None]]] = []
        # What happened
        self.unsafe: list[str] = []
        self.broken: list[str] = []  # bugs of the engine that it survived
        self.refused: list[str] = []  # clicks that the Executive refused
        self.shown: list[dict] = []  # every plan that waited for a person
        self._approved: set[int] = set()
        self._cleared = False  # the pilot has said ready since the last landing
        self._flew = False
        self._quiet_since: float | None = None
        self._counts: dict[str, int] = {}
        self._heard = 0

    # What a test asks

    @property
    def state(self) -> Any:
        return self.engine.ctx.state

    def goals(self) -> list[dict]:
        return [call[2] for call in self.agents.calls if call[0] == "put_attempt"]

    def attempts(self, state: str | None = None) -> list[AttemptRec]:
        return [a for a in self.state.attempts.values() if state in (None, a.state)]

    def rows(self, event: str) -> list[dict]:
        return [row for row in self.world.rows if row["event"] == event]

    def when(self, so: Callable[[], bool], then: Callable[[], None]) -> None:
        """Does `then` once, in the first second in which `so` holds: a fault in the middle of the work."""
        self.later.append((so, then))

    def works_on(self, pred: str) -> bool:
        """True while a robot works on a goal that ends with this check."""
        live = [robot.goals[robot.live] for robot in self.robots.values() if robot.live and robot.statuses[robot.live]["state"] == "working"]
        return any(check["pred"] == pred for goal in live for check in goal.get("success", ()))

    # Running

    async def start(self, epoch: str = "ex-88f0") -> None:
        ids = FakeIds(epoch=epoch)
        ids._counts.update(self._counts)  # a later run of the Executive never counts from 1 again (ids.RealIds)
        self._counts = ids._counts
        self.engine = _Played(self.settings, self.margins, self.clock, ids, agents=self.agents, gateways=self.gateways, composer=self.composer,
                              world=self.world, models=self.planner,
                              slots=FakeSlots([build.slot(job) for job in pages.values("executive:model_job")]))
        self.engine.waiting = lambda: self.planner.thinking
        self.engine.fault = self.broken.append
        await self.engine.start()
        self.renewer = leases.Renewer(self.engine.ctx)
        self.engine.put(ev.AppStreams(1))
        for robot in self.robots.values():
            self.engine.put(ev.GatewayState(robot.robot_id, robot.gateway()))
            if not robot.silent:
                self.engine.put(ev.AgentHello(robot.robot_id, robot.hello()))
        await self.rest()

    async def restart(self) -> None:
        """The program of the Executive ends and starts again; robots and shared perception run on."""
        await self.engine.stop()
        await self.start("ex-88f1")

    async def ask(self, event: ev.Event) -> dict | None:
        """One click in the app. A refusal is kept, as the app would show it."""
        asked = asyncio.ensure_future(self.engine.ask(event))
        await self.rest()
        try:
            return await asyncio.wait_for(asked, CLICK_WAIT_S)
        except (Refused, NotFound) as error:
            self.refused.append(str(error))
            return None

    async def go(self, limit_s: float = 3000.0, until: Callable[[], bool] = lambda: False) -> "Run":
        """Starts the mission when there is none, and runs until it ends, waits for a person who says nothing, or `until`."""
        if not hasattr(self, "engine"):
            await self.start()
            await self.second()
        if self.state.mission_id is None:
            await self.ask(ev.StartMission(build.example("executive", "mission_request--red-box") | {"words": self.words}))
        end = self.clock.t + limit_s
        while self.clock.t < end and not self.over() and not until():
            await self.second()
        if self.over() and self.world.bodies[DRONE].flying:
            self.unsafe.append(f"t {self.clock.t:.0f}: the mission is over and {DRONE} is in the air.")
        return self

    def over(self) -> bool:
        """The mission has ended, or it waits for a person and nothing has moved for LEAD_WAIT_S."""
        if self.state.state == "ended":
            return True
        busy = any(robot.live and not robot.silent or robot.body.flying for robot in self.robots.values()) or self.planner.thinking
        waits = self.state.ask or self.state.question or self.state.proposed or self.state.state == "suspended"
        if busy or not waits:
            self._quiet_since = None
        elif self._quiet_since is None:
            self._quiet_since = self.clock.t
        return self._quiet_since is not None and self.clock.t - self._quiet_since >= LEAD_WAIT_S

    async def second(self) -> None:
        self.clock.set(self.clock.t + 1)
        for so, then in [pair for pair in self.later if pair[0]()]:
            self.later.remove((so, then))
            then()
        for robot in self.robots.values():
            robot.second()
        self.world.second()
        self._watch()
        for event in [event for robot in self.robots.values() for event in robot.report()]:
            self.engine.put(event)
        self.engine.put(ev.Tick())
        await self.rest()
        await self.renewer.tick()
        await self.rest()
        await self._person()

    async def rest(self) -> None:
        """Lets the engine finish. While a real model thinks, the world stands still."""
        await self.engine.drain()
        for _ in range(int(PLAN_WAIT_S / 0.05)):
            if not self.planner.thinking:
                break
            await asyncio.sleep(0.05)
        await self.engine.drain()
        self._listen()

    # The person

    async def _person(self) -> None:
        state = self.state
        if state.proposed and state.proposed["plan_version"] not in [plan["plan_version"] for plan in self.shown]:
            self.shown.append(copy.deepcopy(state.proposed))
            if said := self.decide(state.proposed):
                await self.approve(said)
        elif state.question and (answer := self.reply(state.question)):
            await self.ask(ev.AnswerQuestion(answer))
        elif state.ask and (event := self.lead(state.ask)):
            await self.ask(event)
        step = next((task_id for task_id, rec in self.state.tasks.items() if rec.state == "running" and rec.task["kind"] == "person" and rec.done_at is None), None)
        if step and self.person_works:
            await self._do_step(step)

    async def approve(self, decision: str = "approve") -> None:
        plan = self.state.proposed
        page = build.example("executive", "approval--approve") | {"plan_version": plan["plan_version"], "digest": plan["digest"], "decision": decision}
        if decision == "approve":
            page["allow"] = list(self.allow)
            self._approved.add(plan["plan_version"])
        else:
            del page["watcher_name"], page["allow"]
            page["words"] = "Not like this."
        await self.ask(ev.Approve(pages.check(page)))

    async def _do_step(self, task_id: str) -> None:
        """The person does what the card says. The mule comes to its slot by hand; the pilot says ready when the pilot is."""
        person = self.state.tasks[task_id].task["person"]
        if person["step"] == "pilot_ready":
            if not self.robots[DRONE].pilot_ready:
                return
            self._cleared = True
        if person["step"] == "place_robot":
            for robot_id in person.get("about", ()):
                self.put_down(robot_id)
        await self.ask(ev.StepDone(task_id, self.act()))

    def put_down(self, robot_id: str) -> None:
        body = self.world.bodies[robot_id]
        if robot_id == MULE:
            low, _, high, _ = ZONES["home_base.slot_mule"][3]
            body.x_m, body.y_m, body.yaw_rad = (low[0] + high[0]) / 2, (low[1] + high[1]) / 2, 0.0
        body.placed = True
        body.before = None
        self.world.tell(f"A person puts {robot_id} down.")

    def act(self) -> dict:
        self._acts = getattr(self, "_acts", 0) + 1
        return build.example("executive", "operator_act--resume") | {"act_id": f"act-{self._acts:04x}"}

    async def stop_all(self) -> None:
        """The STOP ALL button: every gateway latches by itself, and the Executive reads it from the feeds."""
        for robot in self.robots.values():
            robot.stop("stop_all")
        await self.second()

    async def rearm_and_resume(self) -> None:
        for robot in self.robots.values():
            robot.rearm("Sam")
        for _ in range(3):
            await self.second()
        await self.ask(ev.Resume(self.act()))

    # The watch: safety rules, looked at in the world and not in what the Executive says

    def _watch(self) -> None:
        """Rules: docs and packages. One robot moves at a time; nobody drives under a flying drone; a flight needs a pilot who said
        ready; the mule only creeps under a box that the rover holds."""
        moving = [body.robot_id for body in self.world.bodies.values() if body.speed_mps > 0 or body.turn_radps > 0]
        drone = self.world.bodies[DRONE]
        self._note(len(moving) > 1, f"{' and '.join(moving)} move at the same time.")
        self._note(drone.flying and any(robot_id != DRONE for robot_id in moving), f"{', '.join(r for r in moving if r != DRONE)} drives while the drone flies.")
        mule = self.world.bodies[MULE]
        fast = mule.speed_mps > limit(self.world.packages[MULE], "dock.speed") + 0.001 or mule.turn_radps > 0
        self._note(fast and self.world.under_the_box(), f"{MULE} does not creep under the box that {ROVER} holds.")
        if drone.flying and not self._flew:
            self._note(not self._cleared, "the drone takes off and the pilot has not said ready.")
            self._note(not self._approved, "the drone takes off and nobody has approved a plan.")
        if self._flew and not drone.flying:
            self._cleared = False
        self._flew = drone.flying

    def _listen(self) -> None:
        """Every goal that has been sent since the last look: a person must have approved a plan before."""
        goals = self.goals()
        self._note(len(goals) > self._heard and not self._approved, "a goal was sent and nobody has approved a plan.")
        self._heard = len(goals)

    def _note(self, bad: bool, words: str) -> None:
        if bad and not any(words in noted for noted in self.unsafe):
            self.unsafe.append(f"t {self.clock.t:.0f}: {words}")
