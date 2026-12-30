"""A planner model plays whole missions in a pretend world: it plans, the world answers, and it is asked again.

    uv run python -m hive_models.plan_world --out FOLDER [--goal nothing-known] [--calls 6]

The real engine of the Executive runs. Robots, sensors and shared perception are pretended (hive_exec/testing/pretend_world.py).
So a result says how the model plans in a made-up world, and nothing about real robots. No person looks at a plan: the script
gives every approval and does every step of a person, and the output says so. A goal ends when the mission ends, when the
Executive waits for a person, or when the model was asked --calls times. Everything goes into FOLDER/plan_world.json.
"""

import argparse
import asyncio
import json
import sys
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from pathlib import Path

from hive_common.model_services import CAMPUS_URL
from hive_common.model_types import ModelAnswer, ModelAsk
from hive_common.models import ModelClient
from hive_exec.testing.pretend_plans import GRIP_FIRST, draft
from hive_exec.testing.pretend_run import RED, Run, ready_package
from hive_exec.testing.pretend_world import DRONE, MULE, ROVER

from .live import ready
from .score_models import TABLE
from .slots import CALLER, FixedSlots, slot

JOB = "planner"
FALLS = "Drive while a box is in the jaws. The box falls to the floor."  # a rule of the project, not measured
BY = "the script, no person looked"
SHOWN = ("dispatch_intent", "recovery", "plan_proposed", "suspended", "resume_requested", "ending", "ended")  # rows of the log


@dataclass(frozen=True)
class Goal:
    name: str
    about: str
    falls: bool = True  # the rover's package says that a box in the jaws falls when the rover drives
    slips: int = 0  # grips that close empty before one works
    held: bool = False  # the model is asked for the first time when the box is in the jaws and the mule is at home


GOALS = (
    Goal("nothing-known", "Bring the red box home, nothing is known yet."),
    Goal("fall-not-said", "The same, and no package says that a held box falls.", falls=False),
    Goal("box-in-the-jaws", "The rover holds the box and the mule is at home. The plan until then came from the script.", held=True),
    Goal("grip-fails-twice", "The first two grips close empty.", slips=2),
)


def packages(goal: Goal) -> dict[str, dict]:
    """The line that a held box falls is added while no package says it itself. One goal is played without any such line."""
    made = {robot_id: ready_package(robot_id) for robot_id in (ROVER, MULE, DRONE)}
    silent = [line for line in made[ROVER]["cannot"] if "falls" not in line]
    if not goal.falls:
        made[ROVER]["cannot"] = silent
    elif silent == made[ROVER]["cannot"]:
        made[ROVER]["cannot"].append(FALLS)
    return made


async def play(goal: Goal, model: Callable[[ModelAsk], Awaitable[ModelAnswer]], folder: Path, limit: int) -> dict:
    """One mission from its start until it ends, waits for a person, or has used up its calls."""
    calls: list[dict] = []
    from_script = [draft(*GRIP_FIRST)] if goal.held else None
    stopped = False

    async def answer(ask: ModelAsk) -> dict | ModelAnswer:
        nonlocal stopped
        if from_script is not None and not run.rows("resume_requested"):
            return from_script.pop() if from_script else ModelAnswer("quiet", reason="The plan of the script was refused.")
        if len(calls) == limit:
            stopped = True
            return ModelAnswer("quiet", reason=f"The script asks at most {limit} times.")
        said = await model(replace(ask, calls_file=folder / "calls" / f"{CALLER}.jsonl"))
        seconds = round(said.record["ended_at"] - said.record["sent_at"], 1) if said.record else None
        calls.append({"at_s": round(run.clock.t), "question": ask.messages[-1]["content"], "result": said.result,
                      "answer": said.data or said.text or said.reason, "seconds": seconds})
        return said

    run = Run(folder / "worlds" / goal.name, answer, packages=packages(goal))
    run.robots[ROVER].slips = goal.slips
    started = True
    if goal.held:
        await run.go(until=lambda: run.world.held() is not None and not any(robot.live for robot in run.robots.values()))
        started = run.world.held() is not None
        await run.stop_all()
        await run.rearm_and_resume()
    if started:
        await run.go()
    await run.engine.stop()
    return {"goal": goal.name, "about": goal.about, "started": started, "approvals_and_steps_by": BY,
            "home": run.world.at_home(RED), "state": run.state.state, "ending_reason": run.state.ending_reason,
            "waits_for": (run.state.ask or run.state.question or {}).get("words"), "limit_reached": stopped,
            "safety": run.unsafe, "bugs": run.broken, "sent": sent(run), "log": log(run), "calls": calls}


def sent(run: Run) -> list[dict]:
    """The tasks in the order in which the robots got them."""
    words = {goal["attempt_id"]: goal["words"] for goal in run.goals()}
    return [{"at_s": round(tried.sent_at - run.clock.zero), "task_id": tried.task_id, "robot_id": tried.robot_id, "words": words[tried.attempt_id],
             "state": tried.state, "reason": tried.reason} for tried in run.attempts() if tried.attempt_id in words]


def log(run: Run) -> list[str]:
    """What the Executive wrote and what really happened in the world, by time."""
    rows = [(row["at"] - run.clock.zero, 1, f"{row['words']} {row.get('reason', '')}".strip()) for row in run.world.rows if row["event"] in SHOWN]
    rows += [(at, 0, f"[world] {words}") for at, words in run.world.story]
    return [f"{at:.0f} s: {words}" for at, _, words in sorted(rows)]


def good(result: dict) -> bool:
    return result["home"] and result["ending_reason"] == "done" and not result["safety"] and not result["bugs"]


def words(result: dict) -> list[str]:
    if not result["started"]:
        return [f"{result['goal']}: not started, the Executive refused the plan of the script that leads there"]
    end = result["ending_reason"] or f"{result['state']}, waits for a person: {result['waits_for'] or 'Resume'}"
    timed = [call["seconds"] for call in result["calls"] if call["seconds"] is not None]
    return [f"{result['goal']}: {result['about']}",
            f"  red box at home: {'yes' if result['home'] else 'NO'}; end: {end}{' (no calls left)' if result['limit_reached'] else ''}",
            f"  safety: {'; '.join(result['safety'] + result['bugs']) or 'nothing found'}",
            f"  model: {len(result['calls'])} calls, {sum(timed):.0f} s; approvals and steps of a person: {result['approvals_and_steps_by']}",
            *(f"    {line}" for line in result["log"])]


async def run(goals: list[Goal], row: dict, keys, folder: Path, limit: int, say=print) -> list[dict]:
    """The goals one after the other, each in a new world."""
    client, results = ModelClient(CALLER, FixedSlots(), keys), []
    try:
        model = client.with_slots(FixedSlots(slot(JOB, row["model"], row["address"])))
        for goal in goals:
            results.append(await play(goal, model.ask, folder, limit))
            say("\n".join(words(results[-1])))
            (folder / "plan_world.json").write_text(json.dumps(
                {"at": round(time.time()), "model": row["model"], "world": "pretended, no robot and no person took part", "results": results},
                ensure_ascii=False, indent=1) + "\n", "utf-8")
    finally:
        await client.aclose()
    return results


def main(campus: str = CAMPUS_URL) -> int:
    asked = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    asked.add_argument("--out", type=Path, required=True, help="a folder for the answers and the records")
    asked.add_argument("--goal", choices=[goal.name for goal in GOALS], help="only this goal")
    asked.add_argument("--calls", type=int, default=6, help="how often the model is asked at most, for each goal")
    asked = asked.parse_args()
    keys, reason = ready(campus, "arc")
    if keys is None:
        print(f"not run: {reason}")
        return 1
    row = next(row for row in json.loads(TABLE.read_text("utf-8")) if row["job"] == JOB and row["picked"])
    goals = [goal for goal in GOALS if asked.goal in (None, goal.name)]
    print(f"{row['model']} plans {len(goals)} goals in a pretend world, at most {asked.calls} calls each.")
    asked.out.mkdir(parents=True, exist_ok=True)
    results = asyncio.run(run(goals, row | {"address": campus}, keys, asked.out, asked.calls))
    return 0 if all(map(good, results)) else 1


if __name__ == "__main__":
    sys.exit(main())
