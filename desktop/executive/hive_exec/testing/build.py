"""Builders of valid pages. Each starts from an example file in contracts/ and takes overrides for the fields a test cares about.

Every page that comes out passes hive_common.pages.check. Overrides replace whole fields; they are checked by the callers' tests.
"""

import copy
import json
from collections.abc import Mapping
from functools import lru_cache
from typing import Any

from hive_common import pages

from ..clock import FakeClock
from ..ctx import Ctx
from ..ids import FakeIds
from ..margins import Margins
from ..settings import Settings
from ..types import Fleet, Memory, MissionView

EXAMPLES = pages.FOLDER


@lru_cache
def _example(part: str, name: str) -> str:
    return (EXAMPLES / part / "examples" / f"{name}.json").read_text("utf-8")


def example(part: str, name: str) -> dict:
    """A fresh copy of one example page, for example example("executive", "goal--grip")."""
    return json.loads(_example(part, name))


def _kind(robot_id: str) -> str:
    return robot_id.split("-")[0]


def goal(**over: Any) -> dict:
    return example("executive", "goal--grip") | over


def status(attempt_id: str, state: str, **over: Any) -> dict:
    return example("executive", "status--accepted") | {"attempt_id": attempt_id, "state": state} | over


def heartbeat(robot_id: str, **over: Any) -> dict:
    """An idle heartbeat of a robot whose agent is in charge and whose model answers."""
    beat = example("executive", "heartbeat--drone-waits")
    for field in ("attempt_id", "step", "hover_left_s"):
        beat.pop(field)
    return beat | {"robot_id": robot_id, "skills_off": [], "at": FakeClock().now()} | over


def gateway(robot_id: str, **over: Any) -> dict:
    """The state of a gateway that is ready: link ok, not latched, mode agent. A drone stands on the ground, fit to fly."""
    if _kind(robot_id) == "drone":
        state = example("gateway", "gateway_state--drone-not-ready")
        state["drone"] |= {"failsafes_fit": True, "misfits": [], "preflight_ok": True, "preflight_blocked": []}
    else:
        state = example("gateway", "gateway_state--rover")
        if _kind(robot_id) == "mule":
            del state["gripper"]
    return state | {"robot_id": robot_id} | over


def package(robot_id: str) -> dict:
    return example("package", f"package--{_kind(robot_id)}-01") | {"robot_id": robot_id}


def record(robot_id: str, **over: Any) -> dict:
    pack = package(robot_id)
    base = example("onboarding", "robot_record--rover-live")
    base |= {"robot_id": robot_id, "version": pack["version"], "package_hash": pack["package_hash"], "paused": []}
    return base | over


def plan(tasks: list[dict] | None = None, **over: Any) -> dict:
    page = example("executive", "plan--red-box")
    if tasks is not None:
        page["tasks"] = tasks
    return page | over


def draft(**over: Any) -> dict:
    return example("executive", "plan_draft--first-stage") | over


def margins(values: Mapping[str, float | tuple[float, float]] | None = None, **over: Any) -> dict:
    """A signed margins page that holds every margin of the list with its start value; `values` replaces some of them."""
    start = {m: pages.entry("executive:margin", m)["start"] for m in pages.values("executive:margin")}
    start |= values or {}
    page = {"schema": "hive.margins/v1", "version": "margins@1", "signed_by": "Test", "signed_at": 1798027200.0,
            "values": [{"margin": m, "value": list(v) if isinstance(v, (list, tuple)) else v, "from": "Start value of the list."}
                       for m, v in start.items()]}
    return page | over


def row(seq: int, event: str, **over: Any) -> dict:
    """A log row of mission m12. Events that need fields (suspended: cause; ended: end_reason, points) get them in `over`."""
    base = {"schema": "hive.log_event/v1", "mission_id": "m12", "seq": seq, "at": FakeClock().now() + seq,
            "event": event, "words": f"Row {seq}."}
    return base | over


def proof(attempt_id: str = "m12.r3.t8.a1", robot_id: str = "rover-01", **over: Any) -> dict:
    return example("executive", "proof--box-held") | {"attempt_id": attempt_id, "robot_id": robot_id} | over


def slot(job: str, **over: Any) -> dict:
    page = example("executive", "model_slot--decide") | {"job": job}
    if job == "cloud_perception":
        page |= {"consent": {"by": "Test", "at": 1798111000}}
    return page | over


def derive_draft(plan: dict) -> dict:
    """The hive.plan_draft/v1 that the planner would have written for a finished hive.plan/v1: only the fields a draft has."""
    schema = json.loads((EXAMPLES / "executive" / "plan_draft.schema.json").read_text("utf-8"))
    kept = set(schema["properties"]["tasks"]["items"]["properties"])
    tasks = [{k: v for k, v in task.items() if k in kept} for task in plan["tasks"]]
    for task in tasks:
        if "person" in task:
            task["person"] = task["person"]["step"]  # the draft names the step; the plan adds `about`
    return copy.deepcopy({"schema": "hive.plan_draft/v1", "disposition": "plan", "words": plan["words"],
                          "goal_checks": plan["goal_checks"], "tasks": tasks})


def make_ctx(state: MissionView | None = None, **ports: Any) -> Ctx:
    """A context with fakes. Its `write` folds into `state` and keeps the rows in `ctx.rows`; started jobs wait in `ctx.jobs`.

    Any field of Ctx can be replaced by name. The module fold is imported when the first row is written.
    """
    from .fakes import FakeAgents, FakeComposer, FakeGateways, FakeModels, FakeSlots, FakeWorld

    clock = ports.pop("clock", None) or FakeClock()
    ids = ports.pop("ids", None) or FakeIds()
    margins_ = ports.pop("margins", None) or Margins(margins())
    if state is None:
        state = MissionView(mission_id=ids.mission(), state="executing", mission_epoch=1,
                            budgets={m: int(margins_.number(m)) for m in ("M-budget-look-again", "M-budget-look-repeat", "M-budget-reorder")})
    rows: list[dict] = []
    jobs: dict[str, Any] = {}

    def drop_job(name: str) -> None:
        if coroutine := jobs.pop(name, None):
            coroutine.close()

    def start_job(name: str, coroutine: Any) -> None:
        drop_job(name)
        jobs[name] = coroutine

    made: dict[str, Any] = {
        "settings": Settings(), "margins": margins_, "clock": clock, "ids": ids,
        "agents": FakeAgents(), "gateways": FakeGateways(), "composer": FakeComposer(), "world": FakeWorld(),
        "models": FakeModels(), "slots": FakeSlots(), "state": state, "fleet": Fleet(), "mem": Memory(),
        "start_job": start_job, "drop_job": drop_job, "open_log": lambda mission_id, folder: None,
    }
    made |= ports
    ctx = Ctx(write=lambda *a, **k: {}, **made)

    def write(event: str, words: str, **fields: Any) -> dict:
        from .. import fold

        page = row(ctx.state.last_event + 1, event, words=words, mission_id=ctx.state.mission_id or ctx.ids.mission(),
                   at=ctx.clock.now(), **fields)
        pages.check(page)
        fold.fold(ctx.state, page)
        rows.append(page)
        ctx.world.publish_row(page)
        return page

    ctx.write = write
    ctx.rows = rows
    ctx.jobs = jobs
    return ctx
