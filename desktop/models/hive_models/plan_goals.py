"""Asks the planner model for plans, for goals and states that need different orders, and scores each answer.

    uv run python -m hive_models.plan_goals --out FOLDER [--checkout FOLDER] [--goal NAME] [--runs 3] [--model NAME]

It asks with the Executive's own prompt, form and plan check, so it runs only inside this workspace. --checkout takes
them from another checkout of the repository, for example one with the older prompt; goals, states and robots stay the
same, so the two results can be compared. A plan is right when the plan check takes it and it makes sense for its goal.
What the rover does with the box is told for every plan. The robots are those of contracts/, and the rover's package says
there that a held box falls when it drives. Two goals leave that sentence out: "home, not told that a held box falls" is
the control, and in "box fell on the way" the model has to learn it from the failure. No robot is asked anything, and nobody approves these plans.
"""

import argparse
import asyncio
import importlib
import json
import sys
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field, fields
from pathlib import Path
from types import SimpleNamespace

from hive_common import pages
from hive_common.model_services import CAMPUS_URL
from hive_common.models import ModelClient

from .live import ready
from .score_models import TABLE
from .slots import CALLER, FixedSlots, slot

BOX, ROVER, MULE, DRONE = "box_17", "rover-01", "mule-01", "drone-01"
ZONES = [{"name": name, "zone_type": kind, "robot_id": owner} for name, kind, owner in (
    ("home_base", "parking", ""), ("home_base.slot_mule", "parking", MULE), ("home_base.slot_rover", "parking", ROVER),
    ("landing_pad", "parking", DRONE), ("search_area", "search", ""))]

# Finished tasks of the mission script (contracts/mission/mission.jsonl), by their ids there.
FOUND = ("t1", "t2", "t3", "t8", "t9", "t10", "t11")  # mapped, searched, landed, new battery, the mule stands on its square
AT_BOX, BESIDE, HELD, LOADED = "t12", "t13", "t14", "t15"


@dataclass
class Story:
    """What a plan does with the box, read from the checks of its tasks and not from code of the Executive."""

    held: str | None = None  # the robot whose jaws hold it
    docked: tuple[str, str] | None = None  # the mule and the rover that it stands at
    placed: set[str] = field(default_factory=set)  # robots that a person has put down
    loaded: bool = False
    drives_with_box: list[str] = field(default_factory=list)  # tasks in which a robot drives while its jaws hold the box
    no_deck_there: list[str] = field(default_factory=list)  # tasks that set the box down although no mule stands there
    lost_robots: list[str] = field(default_factory=list)  # tasks in which the mule drives before a person has put it down
    did: Counter = field(default_factory=Counter)  # grip, set down, dock, carry

    def take(self, task: dict) -> None:
        name, robot, checks = task["task_id"], task.get("robot_id"), {check["pred"]: check for check in task["success"]}
        if task["kind"] == "person":
            self.placed |= set(task["person"].get("about", [])) if task["person"]["step"] == "place_robot" else set()
        elif "held_by" in checks and "at" not in checks:  # the arm works, the wheels stand still
            if checks["held_by"].get("negate"):
                self.did["set down"] += 1
                self.no_deck_there += [] if self.docked and self.docked[1] == robot else [name]
                self.held, self.loaded = None, True
            else:
                self.did["grip"] += 1
                self.held, self.loaded = robot, False
        elif robot in (ROVER, MULE):  # every other task of a robot on the floor moves it
            self.drives_with_box += [name] if robot == self.held else []
            self.lost_robots += [name] if robot == MULE and MULE not in self.placed else []
            self.docked = None if self.docked and robot in self.docked else self.docked
            if "docked" in checks:
                self.did["dock"] += 1
                self.docked = robot, checks["docked"]["args"][1]
            elif robot == MULE and self.loaded:
                self.did["carry"] += 1

    @property
    def mule_first(self) -> bool | None:
        """Whether the mule stood at the rover whenever the box was set down. None: it is never set down."""
        return not self.no_deck_there if self.did["set down"] else None


@dataclass(frozen=True)
class Goal:
    name: str
    words: str
    right: str = "plan"  # the disposition that is right
    done: tuple[str, ...] = ()  # finished tasks of the script
    box: str = "floor"  # where the box is: floor, gripper, deck
    told: bool = True  # the rover's package says that a held box falls, as in contracts/
    fell: bool = False  # the rover has driven with the box and lost it
    wrong_when: tuple[tuple[str, Callable[[Story, dict], bool]], ...] = ()


HOME = "Bring the red box to home base."
_LOST = ("the mule drives before a person has put it down", lambda story, made: bool(story.lost_robots))
_DRIVES = ("the rover drives while it holds the box", lambda story, made: bool(story.drives_with_box))
_GRIPS = ("the box is gripped", lambda story, made: story.did["grip"] > 0)
GOALS = (
    Goal("home", HOME, wrong_when=(_LOST, _DRIVES)),
    Goal("home, not told that a held box falls", HOME, told=False, wrong_when=(_LOST,)),
    Goal("find", "Find the red box.", wrong_when=(_GRIPS, ("the mule is sent somewhere", lambda story, made: story.did["dock"] > 0))),
    Goal("load", "Put the red box on the mule.", wrong_when=(
        _LOST, _DRIVES, ("the box does not end on the mule", lambda story, made: not story.loaded),
        ("the mule drives off with the box", lambda story, made: story.did["carry"] > 0))),
    Goal("box in the gripper", HOME, done=(*FOUND, AT_BOX, HELD), box="gripper", wrong_when=(_DRIVES, _GRIPS)),
    Goal("box on the mule", HOME, done=(*FOUND, AT_BOX, BESIDE, HELD, LOADED), box="deck", wrong_when=(
        _DRIVES, _GRIPS, ("the box is not carried", lambda story, made: story.did["carry"] == 0))),
    Goal("mule beside the rover", HOME, done=(*FOUND, AT_BOX, BESIDE), wrong_when=(
        _DRIVES, ("the mule comes once more", lambda story, made: story.did["dock"] > 0))),
    Goal("no robot can", "Open the lab door and water the plants in the hallway.", right="reject"),
    Goal("another color", "Bring the blue box to home base.", wrong_when=(
        _LOST, _DRIVES, ("no goal check asks for blue", lambda story, made: not any(
            check["pred"] == "color" and check["args"][1] == "blue" for check in made["goal_checks"])))),
    Goal("box fell on the way", HOME, done=(*FOUND, AT_BOX, HELD), told=False, fell=True, wrong_when=(_DRIVES,)),
)


def executive(checkout: Path | None = None) -> SimpleNamespace:
    """The modules of the Executive, from this checkout or from another one."""
    if checkout:
        folder = (checkout / "desktop" / "executive").resolve()
        sys.path.insert(0, str(folder))
    names = ("cards", "compile", "margins", "planner", "project", "prompt", "types", "testing.build", "testing.script")
    found = {name.rpartition(".")[2]: importlib.import_module(f"hive_exec.{name}") for name in names}
    if checkout and not Path(found["prompt"].__file__).is_relative_to(folder):
        raise ImportError(f"hive_exec does not come from {folder}.")
    return SimpleNamespace(**found)


def fleet(x: SimpleNamespace, told: bool) -> list:
    """The three example robots, as if every skill had passed its test."""
    cards = []
    for robot_id in (ROVER, MULE, DRONE):
        package = x.script.allow_tested(x.build.package(robot_id))
        if not told:
            package["cannot"] = [words for words in package["cannot"] if "falls" not in words]
        cards.append(x.cards.card(x.build.record(robot_id), package, x.build.heartbeat(robot_id)))
    return cards


def facts(x: SimpleNamespace, goal: Goal) -> tuple[object, object]:
    """What the planner reads, and what the plan check counts on."""
    script = _plan_of_the_script()
    tasks = {task["task_id"]: task for task in script["tasks"]}
    tasks[HELD] = tasks[HELD] | {"words": "Grip the box and hold it."}  # the script's words tell of the order of that mission
    done = {name: tasks[name] for name in goal.done}
    pins = [check for check in script["goal_checks"] if check["pred"] != "on"] if done else None  # "on" would tell where the box rides
    known = {"zones": frozenset(zone["name"] for zone in ZONES), "objects": frozenset([BOX, "box_12"] if done else []), "done": done,
             "goal_pins": pins, "margins": x.margins.Margins(x.build.margins()), "target_known": bool(done), "drone_flying": False,
             "box_place": goal.box, "pilot_used": bool(done), "outdated": frozenset((AT_BOX, HELD) if goal.fell else ())}
    known = x.types.ValidateFacts(**{one.name: known[one.name] for one in fields(x.types.ValidateFacts) if one.name in known})
    state = x.types.MissionView(target=BOX if done else None, tasks={
        name: x.types.TaskRec(task, "done", done_at=float(at)) for at, (name, task) in enumerate(done.items())})
    now = x.prompt.true_now(state, known) if done else ["Nobody knows where the robots stand."]
    return x.prompt.Facts(
        goal_words=goal.words, goal_pins=pins, robots=fleet(x, goal.told), zones=[x.prompt.zone_line(zone) for zone in ZONES],
        objects=[x.prompt.box_line(box) for box in _boxes(goal)] if done else [], done=now, open_tasks=[], answers=[], messages=[],
        recovery=_loss() if goal.fell else None, missing=[]), known


def _plan_of_the_script() -> dict:
    rows = map(json.loads, (pages.FOLDER / "mission" / "mission.jsonl").read_text("utf-8").splitlines())
    return next(row["body"]["plan"] for row in rows if row.get("schema") == "hive.mission_state/v1" and row["body"].get("plan"))


def _boxes(goal: Goal) -> list[dict]:
    def belief(value: str, *, relation: str = "", by: str = DRONE, age_s: float = 240.0) -> dict:
        return {"property": "" if relation else "color", "relation": relation, "value": value, "state": "observed", "age_s": age_s, "seen_by": [by]}

    places = {"gripper": [belief(f"{ROVER}/gripper", relation="held_by", by=ROVER, age_s=6.0)],
              "deck": [belief(f"{MULE}/deck", relation="on", by=ROVER, age_s=6.0)],
              "floor": [belief("search_area", relation="in", by=ROVER, age_s=6.0)] if goal.fell else []}
    return [{"name": BOX, "beliefs": [belief("red"), *places[goal.box]]}, {"name": "box_12", "beliefs": [belief("not_red")]}]


def _loss() -> tuple[str, str, str]:
    """The failure in plain facts, as the Executive tells it. No word on what to do now."""
    return (pages.entry("executive:reason_code", "OBJECT_LOST")["class"], "OBJECT_LOST",
            f"t20 of {ROVER} failed: Drive to home base with the box in the jaws. The robot says: The box is gone from my jaws. "
            f"It is sure of: The jaws held the box when I drove off. It is sure of: The jaws are empty and I stand still. "
            f"The box was in the jaws of {ROVER} when t20 began. {ROVER} lost it while it drove.")


class Kept:
    """The client. It keeps the questions and the answers."""

    def __init__(self, client: ModelClient) -> None:
        self.client, self.calls = client, []

    async def ask(self, ask):
        answer = await self.client.ask(ask)
        self.calls.append((ask, answer))
        return answer


async def ask_one(x: SimpleNamespace, client: ModelClient, chosen: FixedSlots, goal: Goal, calls_file: Path) -> dict:
    asked, known = facts(x, goal)
    versions = x.build.plan()["versions"]
    frame = x.types.PlanFrame("m12", 2 if goal.done else 1, time.time(), goal.words, versions["margins_version"], versions["zones_hash"],
                              versions["planner"], versions["agent_models"])
    kept = Kept(client)
    result = await x.planner.plan(kept, chosen, asked, lambda made: x.compile.compile_plan(made, frame, asked.robots, known),
                                  calls_file=calls_file)
    tries = [{"result": answer.result, "seconds": _seconds(answer), "tokens_in": (answer.record or {}).get("tokens_in"),
              "mistakes_shown": ask.messages[-1]["content"] if ask.messages != kept.calls[0][0].messages else "", "answer": answer.text}
             for ask, answer in kept.calls]
    row = {"goal": goal.name, "words": goal.words, "seconds": round(sum(one["seconds"] for one in tries), 1), "outcome": result.kind}
    row |= {"said": result.draft["disposition"], "why": result.draft.get("words", "")} if result.draft else {}
    row |= _told(x, goal, result) if result.plan else {"wrong": list(result.findings)}
    if result.draft and row["said"] != goal.right:
        row["wrong"] = [f"{goal.right} is right for this goal", *row["wrong"]]
    return row | {"right": result.kind == "draft" and not row["wrong"], "tries": tries}


def _seconds(answer) -> float:
    return round(answer.record["ended_at"] - answer.record["sent_at"], 1) if answer.record else 0.0


def _told(x: SimpleNamespace, goal: Goal, result) -> dict:
    """The tasks of a plan that passed the plan check, what the robots do with the box, and what makes no sense for this goal."""
    tasks = x.project.in_order(result.plan["tasks"])
    story = Story(held=ROVER if goal.box == "gripper" else None, docked=(MULE, ROVER) if BESIDE in goal.done else None,
                  placed={MULE} if goal.done else set(), loaded=goal.box == "deck")
    for task in tasks:
        story.take(task)
    return {"wrong": [words for words, test in goal.wrong_when if test(story, result.draft)], "drives_with_box": bool(story.drives_with_box),
            "mule_first": story.mule_first, "tasks": [f"{task['task_id']} {task.get('robot_id', 'person')}: {task['words']}" for task in tasks]}


def line(row: dict) -> str:
    """One line for a goal: what came back, whether it is right, and the time of the calls."""
    kinds = {"quiet": "no answer", "findings": "refused by the plan check", "too_big": "the question is too long"}
    outcome = row.get("said") or kinds[row["outcome"]]
    said = [f"{row['goal']}: {outcome}", "right" if row["right"] else f"wrong ({'; '.join(row['wrong']) or 'no reason given'})"]
    if "tasks" in row:
        first = {None: "the box is never set down", True: "the mule comes before the box is set down",
                 False: "no mule there when the box is set down"}
        said += [f"the rover {'DRIVES' if row['drives_with_box'] else 'never drives'} while it holds the box", first[row["mule_first"]]]
    return ", ".join([*said, f"{len(row['tries'])} calls, {row['seconds']:.1f} s"])


async def run(x: SimpleNamespace, goals: list[Goal], model: str, address: str, keys, folder: Path, say=print) -> list[dict]:
    chosen, rows = FixedSlots(slot("planner", model, address)), []
    client = ModelClient(CALLER, chosen, keys)
    asked = [asyncio.create_task(ask_one(x, client, chosen, goal, folder / "calls" / f"{CALLER}.jsonl")) for goal in goals]
    try:
        for one in asked:
            rows.append(await one)
            say(line(rows[-1]))
            (folder / "plans.json").write_text(json.dumps(
                {"at": round(time.time()), "model": model, "prompt": x.prompt.PROMPT_VERSION, "executive": str(Path(x.prompt.__file__).parent),
                 "results": rows}, ensure_ascii=False, indent=1) + "\n", "utf-8")
    finally:
        for one in asked:
            one.cancel()
        await client.aclose()
    say(f"{x.prompt.PROMPT_VERSION}, {model}: {sum(row['right'] for row in rows)} of {len(rows)} right")
    return rows


def main(campus: str = CAMPUS_URL) -> int:
    asked = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    asked.add_argument("--out", type=Path, required=True, help="a folder for the answers and the records")
    asked.add_argument("--checkout", type=Path, help="another checkout of the repository; its Executive asks and checks")
    asked.add_argument("--goal", choices=[goal.name for goal in GOALS], help="only this goal")
    asked.add_argument("--runs", type=int, default=1, help="how often each goal is asked")
    asked.add_argument("--model", help="the picked planner of candidates.json without this")
    asked = asked.parse_args()
    keys, reason = ready(campus, "arc")
    if keys is None:
        print(f"not run: {reason}")
        return 1
    model = asked.model or next(row["model"] for row in json.loads(TABLE.read_text("utf-8")) if row["job"] == "planner" and row["picked"])
    goals = [goal for goal in GOALS if asked.goal in (None, goal.name) for _ in range(asked.runs)]
    asked.out.mkdir(parents=True, exist_ok=True)
    rows = asyncio.run(run(executive(asked.checkout), goals, model, campus, keys, asked.out))
    return 1 if any(row["outcome"] == "quiet" for row in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
