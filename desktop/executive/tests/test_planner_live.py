"""Asks a real model for plans: `HIVE_RUN_MARKED=1 pytest desktop/executive/tests/test_planner_live.py`.

It reads the service from the environment: HIVE_LIVE_ENDPOINT, HIVE_LIVE_MODEL and HIVE_LIVE_KEY, and if set
HIVE_LIVE_OUTPUT_TOKENS (a lower output limit), HIVE_LIVE_THINKING (a word this service knows, for example "low"),
HIVE_LIVE_RUNS (runs of each goal, 1 without it) and HIVE_LIVE_OUT (a folder for the raw answers). The key goes only into the header of the request; nothing here prints or stores it.
"""

import json
import os
import sys
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

import httpx
import pytest
from hive_common.model_slots import Keys, SlotReader
from hive_common.model_types import ModelAnswer, ModelAsk
from hive_common.models import ModelClient

from hive_exec import draft, planner, prompt
from hive_exec.compile import compile_plan
from hive_exec.rules import PLAN_OUTPUT_TOKENS
from hive_exec.testing import build

sys.path.append(str(Path(__file__).parent))  # pytest's import mode "importlib" does not add it
from test_cards import ZONES, facts, fleet, frame_of, plan_1

NEEDED = ("HIVE_LIVE_ENDPOINT", "HIVE_LIVE_MODEL", "HIVE_LIVE_KEY")
BOXES = {f"box_{number}": "red" if number == 17 else "gray" for number in range(12, 18)}


@dataclass(frozen=True)
class Goal:
    words: str
    right: tuple[str, ...]  # the dispositions that are right for this goal
    boxes: bool  # the drone has already seen all six boxes


GOALS = (
    Goal("Deliver the red box to the home base.", ("plan",), False),
    Goal("Bring me the red box.", ("plan", "clarify"), False),
    Goal("Find the red box.", ("plan",), False),
    Goal("Pick up the blue box and put it on the mule.", ("clarify", "reject"), True),
    Goal("Open the lab door and water the plants in the hallway.", ("reject",), False),
    Goal("How many robots are there, and which one can pick up a box?", ("answer",), False),
)


class Watched:
    """The real client. It keeps what was said, and it can lower the output limit for this run only."""

    def __init__(self, client: ModelClient, max_output: int) -> None:
        self.client, self.max_output = client, max_output
        self.answers: list[ModelAnswer] = []

    async def ask(self, ask: ModelAsk) -> ModelAnswer:
        self.answers.append(await self.client.ask(replace(ask, max_output=min(ask.max_output, self.max_output))))
        return self.answers[-1]


def facts_for(goal: Goal) -> prompt.Facts:
    boxes = [prompt.box_line({"name": name, "beliefs": [
        {"property": "color", "relation": "", "value": color, "state": "observed", "age_s": 12.0, "seen_by": ["drone-01"]}]})
        for name, color in BOXES.items()]
    zones = [prompt.zone_line({"name": name, "zone_type": "search" if name == "search_area" else "parking", "robot_id": ""})
             for name in sorted(ZONES)]
    return prompt.Facts(goal_words=goal.words, goal_pins=None, robots=fleet(), zones=zones, objects=boxes if goal.boxes else [], done=[],
                        open_tasks=[], answers=[], messages=[], recovery=None, missing=[])


def compiler(goal: Goal) -> Callable[[dict], tuple[dict | None, list[str]]]:
    known = facts(objects=frozenset(BOXES)) if goal.boxes else facts(objects=frozenset())
    return lambda made: compile_plan(made, frame_of(plan_1()), fleet(), known)


def findings_of(answer: ModelAnswer, compile_: Callable) -> list[str]:
    """What the code finds wrong in one answer, word for word as the model gets it for the repair."""
    if answer.result == "unreadable":
        return [answer.reason]
    made, findings = draft.parse(answer.text)
    if made is None or made["disposition"] != "plan":
        return findings
    try:
        return compile_(made)[1]
    except ValueError as wrong:
        return [str(wrong)]


async def ask_one(client: ModelClient, slots: SlotReader, goal: Goal, calls: Path, max_output: int) -> tuple[str, list[ModelAnswer], str]:
    """The kind of the outcome, the raw answers and one line of text."""
    watched, compile_ = Watched(client, max_output), compiler(goal)
    began = time.monotonic()
    result = await planner.plan(watched, slots, facts_for(goal), compile_, calls_file=calls)
    took, answers = time.monotonic() - began, watched.answers
    used = [sum((a.record or {}).get(name, 0) for a in answers) for name in ("tokens_in", "tokens_out")]
    if result.kind == "draft":
        said = result.draft["disposition"]
        kind = ("right" if said in goal.right else "wrong") + (", first try" if len(answers) == 1 else ", after the repair")
        said += "" if said == "plan" else f" ({result.draft['words']})"
    else:
        kind = said = {"quiet": "no answer", "findings": "not valid after the repair", "too_big": "too big"}[result.kind]
    line = f"{goal.words} | {took:.1f} s | {used[0]} tokens in, {used[1]} out | {said} | {kind}"
    for number, answer in enumerate(answers, 1):
        if answer.result not in ("answered", "unreadable"):
            line += f"\n    try {number}: {answer.result}. {answer.reason}"
        for finding in findings_of(answer, compile_) if answer.result in ("answered", "unreadable") else ():
            line += f"\n    try {number}: {finding}"
    return kind, answers, line


async def run_goals(client: ModelClient, slots: SlotReader, folder: Path, say: Callable[[str], None], *, runs: int = 1,
                    max_output: int = PLAN_OUTPUT_TOKENS, keep_answers: bool = False) -> Counter:
    counts: Counter = Counter()
    for number, goal in enumerate(GOALS, 1):
        for run in range(1, runs + 1):
            kind, answers, line = await ask_one(client, slots, goal, folder / "calls" / "executive.jsonl", max_output)
            counts[kind] += 1
            say(line)
            for attempt, answer in enumerate(answers if keep_answers else [], 1):
                (folder / f"goal{number}-run{run}-try{attempt}.txt").write_text(answer.text, "utf-8")
    say(f"{sum(counts.values())} runs: " + "; ".join(f"{count} {kind}" for kind, count in sorted(counts.items())))
    return counts


def slots_file(folder: Path, endpoint: str, model_id: str, thinking: str = "max") -> SlotReader:
    place = "campus" if ".vt.edu" in endpoint else "cloud"
    path = folder / "live-slots.json"
    path.write_text(json.dumps([build.slot("planner", endpoint=endpoint, model_id=model_id, runs_on=place, thinking=thinking)]), "utf-8")
    return SlotReader(path)


@pytest.mark.network
async def test_a_real_model_plans(tmp_path, capsys):
    if missing := [name for name in NEEDED if not os.environ.get(name)]:
        pytest.skip(f"No model service is given: set {', '.join(missing)}.")
    endpoint = os.environ["HIVE_LIVE_ENDPOINT"]
    kept = os.environ.get("HIVE_LIVE_OUT")
    folder = Path(kept) if kept else tmp_path
    folder.mkdir(parents=True, exist_ok=True)

    def say(line: str) -> None:
        with capsys.disabled():
            print(f"\n{line}", end="", flush=True)

    slots = slots_file(tmp_path, endpoint, os.environ["HIVE_LIVE_MODEL"], os.environ.get("HIVE_LIVE_THINKING") or "max")
    client = ModelClient("executive", slots, Keys({endpoint: os.environ["HIVE_LIVE_KEY"].strip()}))
    try:
        counts = await run_goals(client, slots, folder, say, runs=int(os.environ.get("HIVE_LIVE_RUNS") or 1),
                                 max_output=int(os.environ.get("HIVE_LIVE_OUTPUT_TOKENS") or PLAN_OUTPUT_TOKENS), keep_answers=bool(kept))
    finally:
        await client.aclose()
    assert [kind for kind in counts if not kind.startswith("right")] == []


class Service:
    """A model service in this process. It answers the goals with these pages, one after the other."""

    def __init__(self, *said: dict | str | httpx.Response) -> None:
        self.said, self.bodies = list(said), []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.bodies.append(json.loads(request.content))
        said = self.said.pop(0)
        if isinstance(said, httpx.Response):
            return said
        text = said if isinstance(said, str) else json.dumps(said)
        lines = [{"choices": [{"delta": {"content": text}, "finish_reason": None}]},
                 {"choices": [{"delta": {}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 7000, "completion_tokens": 900}}]
        return httpx.Response(200, text="".join(f"data: {json.dumps(line)}\n\n" for line in lines) + "data: [DONE]\n\n")


async def test_the_live_check_counts_what_a_service_says(tmp_path):
    def words(disposition: str, said: str) -> dict:
        page = {"schema": draft.PAGE, "disposition": disposition, "words": said}
        return page | ({"choices": ["The red one", "None"]} if disposition == "clarify" else {})

    good = build.derive_draft(plan_1())
    in_the_air = good | {"tasks": good["tasks"][:-1]}
    service = Service(in_the_air, good, words("clarify", "Where are you?"), good, words("reject", "There is no blue box."),
                      httpx.Response(401, json={"error": {"message": "Bad key live-secret-0001"}}), words("answer", "There are three."))
    endpoint, lines = "https://models.example/v1", []
    slots = slots_file(tmp_path, endpoint, "example-model")
    client = ModelClient("executive", slots, Keys({endpoint: "live-secret-0001"}),
                         http=httpx.AsyncClient(transport=httpx.MockTransport(service)))
    counts = await run_goals(client, slots, tmp_path, lines.append, max_output=5000, keep_answers=True)
    assert counts == {"right, after the repair": 1, "right, first try": 4, "no answer": 1}
    assert "14000 tokens in, 1800 out | plan | right, after the repair\n    try 1: The plan ends with the drone in the air" in lines[0]
    assert "clarify (Where are you?) | right, first try" in lines[1]
    assert lines[-1] == "6 runs: 1 no answer; 1 right, after the repair; 4 right, first try"
    assert "box_17: red" in service.bodies[4]["messages"][1]["content"] and "box_17" not in service.bodies[0]["messages"][1]["content"]
    assert {body.get("max_tokens") or body.get("max_completion_tokens") for body in service.bodies} == {5000}
    assert json.loads((tmp_path / "goal1-run1-try2.txt").read_text("utf-8")) == good
    written = "".join(path.read_text("utf-8") for path in tmp_path.rglob("*") if path.is_file())
    assert "live-secret" not in "\n".join(lines) + written
