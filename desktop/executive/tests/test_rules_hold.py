"""Random runs of the real Engine on its fakes: calls get lost, robots stop, fall silent and ask to step aside, and the
Executive starts again from its log. The rules of the Executive are checked after every step. A seed is one run."""

import json
import random
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from hive_common import pages, plans
from hive_exec import arena, dispatch, intake, leases, predicates, proof, resume
from hive_exec import events as ev
from hive_exec.engine import Engine
from hive_exec.errors import AgentUnreachable
from hive_exec.margins import Margins
from hive_exec.settings import Settings
from hive_exec.testing import build
from hive_exec.testing.fakes import FakeAgents, FakeComposer, FakeGateways, FakeModels, FakeSlots, FakeWorld
from hive_exec.types import LIVE_ATTEMPT_STATES, PlannerResult

STORY = [json.loads(line).get("body") for line in (pages.FOLDER / "mission" / "mission.jsonl").read_text("utf-8").splitlines() if line.strip()]
PLAN = next(body["plan"] for body in STORY if isinstance(body, dict) and body.get("schema") == "hive.mission_state/v1" and "plan" in body)
ACTIONS = {"go": 60, "person": 14, "resume": 8, "block": 8, "robot_stop": 1, "stop_all": 0.5, "silent": 1, "loss": 2, "restart": 1.5}


class Floor(FakeAgents):
    """The truth of the three agents, and the people around them."""

    def __init__(self, seed: int, folder) -> None:
        super().__init__()
        self.rng, self.folder, self.world, self.goals, self.outbox, self.broken = random.Random(seed), folder, FakeWorld(), {}, [], []
        self.bots = {robot_id: SimpleNamespace(id=robot_id, attempts={}, grants={}, work=None, yields="none", silent=False, latch=None)
                     for robot_id in ("rover-01", "mule-01", "drone-01")}
        self.clock, self.loss, self.open_since = self.world.clock, 0.0, None

    def must(self, ok: bool, words: str) -> None:
        self.broken += [] if ok else [words]

    def rights(self, bot, moves: bool = False) -> list[str]:
        """The rights of an agent that have not run out; with `moves`, those that let its robot move now."""
        held = [g for g, page in bot.grants.items() if page.get("expires_mono_s", self.clock.mono() + 1) > self.clock.mono()]
        return [g for g in held if bot.grants[g]["resource"] == "motion" and not bot.latch] if moves else held

    def status(self, bot, attempt_id: str, state: str | None = None) -> dict:
        """With `state` the attempt changes first, and the Executive is told."""
        if state:
            bot.attempts[attempt_id]["state"], bot.work = state, attempt_id if state in LIVE_ATTEMPT_STATES else None
            bot.grants = {g: page for g, page in bot.grants.items() if page["holder"] != attempt_id or state in LIVE_ATTEMPT_STATES}
        page = build.status(attempt_id, bot.attempts[attempt_id]["state"], robot_id=bot.id, at=self.clock.now())
        self.outbox += [ev.AgentStatus(bot.id, page)] if state else []
        return page

    def _reach(self, robot_id: str) -> None:
        """Every call to an agent comes through here. It gets lost, or the agent takes it and then the answer may get lost."""
        roll, bot, (name, _, about), state = self.rng.random(), self.bots[robot_id], self.calls[-1], self.engine.ctx.state
        attempt_id = about.get("attempt_id") if isinstance(about, dict) else about
        if name == "put_attempt":
            self.must(self.goals.setdefault(attempt_id, about) == about, f"rule 2: {attempt_id} is used for a second goal")
            self.must(getattr(state.attempts.get(attempt_id), "state", None) in LIVE_ATTEMPT_STATES, f"rule 2: the goal of {attempt_id} is sent after its end")
        if name == "put_grant" and about["resource"] == "motion" or name == "put_attempt" and attempt_id not in bot.attempts:
            goal, said = self.goals.get(about.get("holder", attempt_id), {}), [row["event"] for row in self.world.rows]
            lands = state.state == "recovering" and any(check["pred"] == "landed" for check in goal.get("success", []))  # a flying drone may land
            self.must(lands or state.state == "executing" and not state.agents_suspended, f"rule 3: {name} goes out while the mission is {state.state}")
            stop = max((i for i, event in enumerate(said) if event == "suspended"), default=0)
            self.must(lands or not stop or "resume_requested" in said[stop:], f"rule 4: {name} goes out after a stop without the click of a person")
        if roll < self.loss or name == "cancel" and attempt_id not in bot.attempts:
            raise AgentUnreachable(f"The call to {robot_id} got lost, or the agent does not know what it names.")
        if name == "put_attempt" and attempt_id not in bot.attempts:
            bot.attempts[attempt_id], bot.work = {"state": "rejected" if bot.work else "submitted", "goal": about}, bot.work or attempt_id
        elif name == "cancel" and bot.work == attempt_id:
            self.status(bot, attempt_id, "canceled")
        elif name == "put_grant" and (about["holder"].startswith("yield:") or about["holder"] == bot.work):
            bot.grants[about["grant_id"]] = about
        elif name == "revoke":
            bot.grants.pop(about, None)
        if attempt_id in bot.attempts:  # the tables from which the fake answers
            self.statuses[attempt_id] = self.status(bot, attempt_id)
            self.attempts[(robot_id, attempt_id)] = (self.statuses[attempt_id], None)
        self.live[robot_id] = [self.status(bot, bot.work)] if bot.work else []
        if roll < 2 * self.loss:
            raise AgentUnreachable(f"The answer of {robot_id} got lost.")

    async def boot(self) -> None:
        """A new run of the Executive on the same folder. It reads the log and hears every robot again."""
        composer, packages = FakeComposer(), [build.package(robot_id) for robot_id in self.bots]
        composer.records = [build.record(robot_id) for robot_id in self.bots]
        composer.packages = {(p["robot_id"], p["version"]): p | {"skills": [skill | {"state": "tested"} for skill in p["skills"]]} for p in packages}
        ids, margins = build.FakeIds(epoch=f"ex-{len(self.calls)}"), Margins(build.margins(version=PLAN["versions"]["margins_version"]))
        self.engine = Engine(Settings(missions_dir=self.folder), margins, self.clock, ids, agents=self, gateways=FakeGateways(), composer=composer,
                             world=self.world, models=FakeModels(), slots=FakeSlots())
        await self.engine.start()
        for bot in self.bots.values():
            hello = build.example("executive", "hello--reconnected") | {"robot_id": bot.id, "runtime_epoch": "rt-1", "started_at": 0.0, "last_seq": 0} | {
                "grants_held": self.rights(bot), "package_hash": build.package(bot.id)["package_hash"], "live": [self.status(bot, bot.work)] if bot.work else []}
            await self.send(ev.AppStreams(1), ev.AgentStream(bot.id, True), ev.AgentHello(bot.id, hello), *self.news(bot))

    async def send(self, *events: ev.Event) -> None:
        for event in events:
            self.engine.put(event)
        await self.engine.drain()

    def news(self, bot) -> list[ev.Event]:
        """What a robot says every second: the state of its gateway and, unless its agent is silent, a heartbeat."""
        stop = {"latched": True, "cause": bot.latch, "stop_state": "stopped"} if bot.latch else {}
        gateway = build.gateway(bot.id, sent_at=self.clock.now(), measured={"v_mps": 0, "w_radps": 0}, **stop)
        beat = build.heartbeat(bot.id, runtime_epoch="rt-1", at=self.clock.now(), yield_state=bot.yields, grants_held=self.rights(bot),
                               **({"attempt_id": bot.work} if bot.work else {}))
        return [ev.GatewayState(bot.id, gateway), *([] if bot.silent else [ev.AgentBeat(bot.id, beat)])]

    async def go(self) -> None:
        """Every agent takes one step of its work, a second passes, and the Executive hears what happened."""
        for bot in self.bots.values():
            asked = [other for other in self.bots.values() if other.yields == "asked_to_move"]
            if bot in asked and any(bot.grants[g]["holder"].startswith("yield:") for g in self.rights(bot, True)) or bot.yields == "paused" and not asked:
                bot.yields = "none"  # it has stepped aside, or the way is free again
            rec = bot.attempts.get(bot.work)
            if rec is None or bot.latch or bot.yields == "paused" or set(rec["goal"]["needs"]) - {bot.grants[g]["resource"] for g in self.rights(bot)}:
                continue
            own = [predicates.entry(check, "proved", self.clock.now()) for check in rec["goal"].get("success", []) if check["prover"] == "self"]
            self.outbox += [ev.AgentProof(bot.id, build.proof(bot.work, bot.id, checks=own))] if own and rec["state"] == "working" else []
            self.status(bot, bot.work, "completed" if rec["state"] == "working" else "working")
        await self.clock.sleep(1.0)
        said, self.outbox = self.outbox, []
        await self.send(*said, *(event for bot in self.bots.values() for event in self.news(bot)), ev.Tick())
        await leases.Renewer(self.engine.ctx).tick()

    async def step(self) -> None:
        name, bot, state = self.rng.choices(list(ACTIONS), list(ACTIONS.values()))[0], self.rng.choice(list(self.bots.values())), self.engine.ctx.state
        act = {"schema": "hive.operator_act/v1", "act_id": f"act-{self.rng.random()}", "operator_name": "Sam"}
        if name == "restart":
            await self.engine.stop()
            await self.boot()
        elif name == "person":  # the lead clicks what the app shows
            shown, plan = [task_id for task_id, rec in state.tasks.items() if rec.task["kind"] == "person" and rec.state == "running"][:1], state.proposed or state.plan
            okay = build.example("executive", "approval--approve") | {key: (plan or PLAN)[key] for key in ("plan_version", "digest")}
            await self.send(*(ev.StepDone(task_id, act) for task_id in shown), ev.Approve(okay))
        elif name == "resume" and state.state == "suspended":  # the people make every robot ready again
            for other in self.bots.values():
                other.latch, other.silent, other.yields, self.loss = None, False, "none", 0.0
            await self.go()
            await self.send(ev.Resume(act))
        elif name == "block":  # an idle robot stands in the way of the one that moves
            movers = [other for other in self.bots.values() if self.rights(other, True) and other.work]
            idle = [other for other in self.bots.values() if not other.work and not other.id.startswith("drone")]
            if movers and idle:
                self.rng.choice(idle).yields, movers[0].yields = "asked_to_move", "paused"
        elif name in ("robot_stop", "stop_all"):
            for other in self.bots.values() if name == "stop_all" else [bot]:
                other.latch = name
        elif name in ("silent", "loss"):
            bot.silent, self.loss = name == "silent" or bot.silent, 0.08 * (name == "loss" and not self.loss)
        else:
            await self.go()

    def check(self) -> None:
        """What must hold after every step. What goes out is checked where it goes out."""
        state, mono, robots = self.engine.ctx.state, self.clock.mono(), self.engine.ctx.fleet.robots
        movers = {bot.id: self.rights(bot, True) for bot in self.bots.values() if self.rights(bot, True)}
        counted = [g.grant_id for g in state.grants.values() if g.resource == "motion" and g.state != "back"]
        self.must(sum(map(len, movers.values())) <= 1 and len(counted) <= 1, f"rule 1: {movers} may move, and {counted} are out")
        self.must(all(g in counted for held in movers.values() for g in held), f"rule 7: {movers} may move, and the Executive counts {counted}")
        self.open_since = (self.open_since or mono) if state.state in ("executing", "recovering") and not state.agents_suspended else None
        for bot in self.bots.values():
            self.must(not bot.work or getattr(state.attempts.get(bot.work), "state", None) in LIVE_ATTEMPT_STATES, f"rule 7: {bot.id} works on {bot.work}, which is not live")
            busy = [g.grant_id for g in state.grants.values() if g.robot_id == bot.id and g.state == "held"] + [
                a.attempt_id for a in state.attempts.values() if a.robot_id == bot.id and a.state in ("submitted", "working") and not a.cancel_asked]
            if self.open_since and busy and bot.id in robots:
                quiet = mono - max(robots[bot.id].heartbeat_mono, self.open_since)
                self.must(not robots[bot.id].gateway["latched"] and quiet < 4.1, f"rule 4: {bot.id} is stopped or silent with {busy}, and the mission runs on")
        self.must(not self.engine._tasks[0].done(), "rule 8: the loop of the engine is dead")
        assert not self.broken, self.broken[0]


@pytest.mark.parametrize("seed", (3, 6, 11, 22, 49, 53, 144, 194))  # 3 and 6 work through the whole plan
async def test_the_rules_hold_in_a_random_run(seed, tmp_path, monkeypatch):
    run = Floor(seed, tmp_path)

    def next_plan(models, slots, facts, compile_, calls_file=None):
        tasks, newest = run.engine.ctx.state.tasks, intake._newest_plan(run.engine.ctx) or PLAN
        left = [t for t in newest["tasks"] if t["task_id"] not in tasks or tasks[t["task_id"]].state not in ("done", "skipped")]
        plan = {k: v for k, v in newest.items() if k not in ("change", "digest")} | {"plan_version": newest["plan_version"] + 1, "tasks": left}
        return PlannerResult("draft", draft={}, plan=plan | {"digest": plans.digest(plan)})

    fakes = {(proof, "run"): AsyncMock(side_effect=lambda c, a, r, checks, anchors: build.proof(a, r, checks=[predicates.entry(check, "proved", c.now) for check in checks])),
             (arena, "check_on_map"): AsyncMock(side_effect=lambda c: arena.report("m12", c.now, "map", [{"rule": "count", "verdict": "proved"}], ["o9"])),
             (dispatch, "_claimed_place"): AsyncMock(return_value=None), (intake, "_changed_since"): AsyncMock(return_value=None),
             (intake.planner, "plan"): AsyncMock(side_effect=next_plan), (arena, "in_picture"): lambda c, attempt_id: None,
             (Engine, "_every"): AsyncMock(), (resume, "PRE_WAIT_S"): 2.0}  # no timer runs; the looks after Resume find no place on the fake map
    for (where, name), fake in fakes.items():
        monkeypatch.setattr(where, name, fake)
    await run.boot()
    (tmp_path / "m12").mkdir()
    run.world.answers["open_mission"] = [{"folder": str(tmp_path / "m12")}]
    await run.send(ev.StartMission(build.example("executive", "mission_request--red-box")))
    for _ in range(200):
        await run.step()
        run.check()
    await run.engine.stop()
