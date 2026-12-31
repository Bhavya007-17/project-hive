"""Made-up messages and a made-up reader for the tests of the service. The robot is the example of contracts/."""

import copy
import json
from pathlib import Path

from hive_composer.service.work import Built, Order, Setups, hash_of

HERE = Path(__file__).resolve()
CONTRACTS = HERE.parents[4] / "contracts"
SETUPS = Setups(({"setup_id": "with_arm", "title": "bringup.launch.py use_arm:=true"},
                 {"setup_id": "base_only", "title": "bringup.launch.py use_arm:=false"}))
QUESTIONS = [
    {"item_id": "q1", "kind": "l2_match", "asks": "Is /grip the command input of the gripper?", "about": "gripper.command_input",
     "skills": ["pick", "place"]},
    {"item_id": "q2", "kind": "conflict", "asks": "Which rate is right?", "skills": [], "choices": [
        {"choice": name, "says": says, "source": {"kind": "code_line", "input": "code1", "file": "a.py", "lines": [1, 1],
                                                  "quote": says}} for name, says in (("first", "20 Hz"), ("second", "50 Hz"))]}]


def example(name: str, folder: str = "onboarding") -> dict:
    return json.loads((CONTRACTS / folder / "examples" / f"{name}.json").read_text("utf-8"))


def intake(robot_id: str = "rover-01", **more) -> dict:
    return example("intake--rover") | {"robot_id": robot_id} | more


def matches(drafts: bool = False) -> dict:
    return json.loads((HERE.parents[1] / "shapes/matches.json").read_text("utf-8")) | {"drafts": drafts}


def built(order: Order, questions=None, drafts: bool = False, **changes) -> Built:
    """Files that belong together and to this order. `changes` are put into the package."""
    about = {"robot_id": order.robot_id, "version": order.version}
    inputs = [{"id": f"{one['kind'].removesuffix('_file')}1", "kind": one["kind"], "path": one["path"],
               "content_hash": one.get("content_hash", "sha256:" + "1" * 64)} | ({"commit": one["commit"]} if "commit" in one else {})
              for one in order.intake["inputs"]]
    package = example("package--rover-01", "package") | about | {"inputs": inputs} | changes
    package = _hashed(package | ({"parent_version": order.parent_version} if order.parent_version else {}), "package_hash")
    graph = example("expected_graph--rover") | about
    plan = _hashed(example("test_plan--rover") | about | {"run_id": order.run_id}, "plan_hash")
    bundle = {"schema": "hive.review_bundle/v1", "run_id": order.run_id, **about, "package_hash": package["package_hash"],
              "graph_hash": hash_of(graph, "graph_hash"), "plan_hash": plan["plan_hash"],
              "questions": copy.deepcopy(QUESTIONS if questions is None else questions), "warnings": []}
    return Built(package, graph, plan, _hashed(bundle, "bundle_hash"), matches(drafts))


def _hashed(message: dict, own: str) -> dict:
    return message | {own: hash_of(message, own)}


def command(word: str, **more) -> dict:
    return {"schema": "hive.run_command/v1", "command": word, "by": "Maya"} | more


def decision(verdict: str, bundle: dict, **more) -> dict:
    return {"schema": "hive.review_decision/v1", "bundle_hash": bundle["bundle_hash"], "plan_hash": bundle["plan_hash"],
            "verdict": verdict, "by": "Maya"} | more


class Clock:
    """A second passes with every look."""

    def __init__(self) -> None:
        self.at = 1_805_000_000.0

    def __call__(self) -> float:
        self.at += 1
        return self.at
