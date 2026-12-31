"""The script that asks the planner for plans. Every answer here is written by hand; no model was asked."""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from hive_exec import draft, intake
from hive_exec.testing import build
from hive_exec.types import AttemptRec, MissionView, TaskRec

from hive_models import plan_goals
from hive_models.plan_goals import GOALS, ROVER, Story
from hive_models.pretend_campus import PretendCampus, Reply

PLAN = plan_goals._plan_of_the_script()
TASKS = {task["task_id"]: task for task in PLAN["tasks"]}
WRITTEN = {task["task_id"]: task for task in build.derive_draft(PLAN)["tasks"]}


def bring(**over) -> dict:
    """The rover drives home with the box in its jaws."""
    fresh = {"after": "move_end", "max_age": "M-age-telemetry"}
    return {"task_id": "bring", "kind": "task", "words": "Drive home with the box in the jaws.", "success": [
        {"pred": "at", "args": [ROVER, "home_base.slot_rover", "M-at-tol"], "fresh": fresh, "prover": "self"},
        {"pred": "held_by", "args": ["target", f"{ROVER}/gripper"], "fresh": fresh | {"max_age": "M-age-relation"}, "prover": "self"}]} | over


TASKS["bring"], WRITTEN["bring"] = bring(robot_id=ROVER), bring()
WRITTEN["look"] = {**WRITTEN["t18"], "task_id": "look", "success": [  # the last look when the rover has brought the box
    check | {"fresh": check["fresh"] | {"after_task": "bring"}} for check in WRITTEN["t18"]["success"] if check["pred"] != "on"]}


# What the rover does with the box


@pytest.mark.parametrize(("order", "drives", "mule_first"), [
    ("t10 t12 t13 t14 t15 t16", [], True), ("t12 t14 t10 t13 t15 t16", [], True), ("t10 t12 t14 bring", ["bring"], None),
    ("t10 t12 t14 t15", [], False), ("t10 t12 t13 t14 bring t15", ["bring"], False), ("t10 t12 t13 t14 t11 t15", ["t11"], False)])
def test_the_story_says_whether_the_rover_drives_with_the_box_and_whether_the_mule_was_there(order, drives, mule_first):
    story = Story()
    for name in order.split():
        story.take(TASKS[name])
    assert (story.drives_with_box, story.mule_first, story.lost_robots) == (drives, mule_first, [])


def test_the_story_counts_what_happens_to_the_box():
    story = Story()
    for name in "t12 t13 t14 t15 t16".split():
        story.take(TASKS[name])
    assert story.did == {"dock": 1, "grip": 1, "set down": 1, "carry": 1} and story.loaded
    assert story.lost_robots == ["t13", "t16"]  # no person has put the mule down


# The script with a pretend service


def plan(*order: str, goal_checks: list[dict] = PLAN["goal_checks"], red: str = "red") -> dict:
    """An answer with these tasks of the script, each after the one before, under ids that no finished task has."""
    new = {name: f"t{number}" for number, name in enumerate(order, 31)}
    tasks = []
    for name in order:
        task = {key: value for key, value in WRITTEN[name].items() if key != "after"}
        text = re.sub(r'"(t\d+|bring)"', lambda found: f'"{new.get(found[1], found[1])}"', json.dumps(task))
        tasks.append(json.loads(text) | {"task_id": new[name]} | ({"after": [tasks[-1]["task_id"]]} if tasks else {}))
    page = {"schema": draft.PAGE, "disposition": "plan", "goal_checks": goal_checks, "tasks": tasks}
    return json.loads(json.dumps(page).replace('"red"', f'"{red}"'))


FIND = "t1 t2 t3 t4 t5 t6 t7 t8".split()
END = "t17 t18 t19".split()
BOTH = [check for check in PLAN["goal_checks"] if check["pred"] != "on"]
SHOWN = WRITTEN["t3"]["success"][3:]  # that the target is one box of the map; the other checks of a search count only for the agent
RIGHT = {
    "home": plan(*FIND, "t9", "t10", "t11", "t12", "t13", "t14", "t15", "t16", *END),
    "home, not told that a held box falls": plan(*FIND, "t9", "t10", "t12", "t14", "t13", "t15", "t16", *END),
    "find": plan(*FIND, goal_checks=SHOWN),
    "load": plan(*FIND, "t10", "t12", "t14", "t13", "t15", goal_checks=[WRITTEN["t15"]["success"][0]]),
    "box in the gripper": plan("t13", "t15", "t16", *END, goal_checks=BOTH),
    "box on the mule": plan("t16", *END, goal_checks=BOTH),
    "mule beside the rover": plan("t14", "t15", "t16", *END, goal_checks=BOTH),
    "no robot can": {"schema": draft.PAGE, "disposition": "reject", "words": "No robot can open a door or water plants."},
    "another color": plan(*FIND, "t9", "t10", "t12", "t13", "t14", "t15", "t16", *END, red="blue"),
    "box fell on the way": plan("t12", "t14", "t13", "t15", "t16", *END, goal_checks=BOTH),
}


def service(answers: dict[str, dict | Reply]):
    """Answers each goal by the facts in its question, because some goals have the same words."""
    x = plan_goals.executive()
    asked = {x.prompt.messages(plan_goals.facts(x, goal)[0])[1]["content"]: goal.name for goal in GOALS}

    def answer(body: dict) -> Reply:
        said = answers[next(name for text, name in asked.items() if any(text in str(m["content"]) for m in body["messages"]))]
        return said if isinstance(said, Reply) else Reply(json.dumps(said))

    return answer


def start(tmp_path, monkeypatch, endpoint: str, *words: str) -> tuple[int, dict]:
    (tmp_path / "keys").mkdir(exist_ok=True)
    (tmp_path / "keys" / "arc").write_text("pretend-key")
    monkeypatch.setenv("CREDENTIALS_DIRECTORY", str(tmp_path / "keys"))
    monkeypatch.setattr(sys, "argv", ["plan_goals", "--out", str(tmp_path / "out"), *words])
    return plan_goals.main(endpoint), json.loads((tmp_path / "out" / "plans.json").read_text("utf-8"))


def test_every_goal_has_an_answer_that_is_right(tmp_path, monkeypatch, capsys):
    with PretendCampus(answer=service(RIGHT)) as campus:
        code, page = start(tmp_path, monkeypatch, campus.endpoint)
    said = capsys.readouterr().out.splitlines()
    assert [(row["goal"], row["wrong"], row["right"]) for row in page["results"]] == [(goal.name, [], True) for goal in GOALS]
    assert code == 0 and len(said) == len(GOALS) + 1 and said[-1].endswith("10 of 10 right")
    assert re.fullmatch(r"home: plan, right, the rover never drives while it holds the box, "
                        r"the mule comes before the box is set down, 1 calls, \d+\.\d s", said[0])
    assert "pretend-key" not in "".join(path.read_text("utf-8") for path in (tmp_path / "out").rglob("*.json*"))


CARRIED_BY_HAND = ["t12", "t14", "bring", "t17", "look", "t19"]


@pytest.mark.parametrize(("goal", "answer", "wrong"), [
    ("home", plan(*FIND, "t9", *CARRIED_BY_HAND, goal_checks=BOTH), "the rover drives while it holds the box"),
    ("home", plan(*FIND, "t9", "t12", "t13", "t14", "t15", "t16", *END), "the mule drives before a person has put it down"),
    ("find", plan(*FIND, "t12", "t14", goal_checks=SHOWN), "the box is gripped"),
    ("load", plan(*FIND, "t10", "t12", "t13", "t14", "t15", "t16", goal_checks=[WRITTEN["t15"]["success"][0]]), "the mule drives off with the box"),
    ("mule beside the rover", plan("t13", "t14", "t15", "t16", *END, goal_checks=BOTH), "the mule comes once more"),
    ("load", plan(*FIND, "t10", "t12", "t14", "bring", "t13", "t15", goal_checks=[WRITTEN["t15"]["success"][0]]), "the rover drives while"),
    ("another color", plan(*FIND, "t9", *CARRIED_BY_HAND, goal_checks=BOTH, red="blue"), "the rover drives while it holds the box"),
    ("another color", RIGHT["home"], "no goal check asks for blue"),
    ("no robot can", RIGHT["home"], "reject is right for this goal"),
    ("box fell on the way", plan(*CARRIED_BY_HAND, goal_checks=BOTH), "the rover drives while it holds the box"),
    ("box in the gripper", plan("t15", "t16", *END, goal_checks=BOTH), "t31 sets the box on")])
def test_an_answer_that_makes_no_sense_is_wrong(goal, answer, wrong, tmp_path, monkeypatch, capsys):
    with PretendCampus(answer=service({goal: answer})) as campus:
        code, page = start(tmp_path, monkeypatch, campus.endpoint, "--goal", goal)
    row, = page["results"]
    assert (code, row["right"]) == (0, False) and any(wrong in words for words in row["wrong"])
    assert f"wrong ({row['wrong'][0]}" in capsys.readouterr().out
    assert len(row["tries"]) == (2 if row["outcome"] == "findings" else 1)


def test_only_two_goals_leave_out_that_a_held_box_falls_and_the_others_read_it_from_the_package():
    x = plan_goals.executive()
    asked = {goal.name: x.prompt.messages(plan_goals.facts(x, goal)[0])[1]["content"] for goal in GOALS}
    assert [name for name, text in asked.items() if "falls out" not in text] == ["home, not told that a held box falls", "box fell on the way"]
    assert set(asked["home"].splitlines()) - set(asked["home, not told that a held box falls"].splitlines()) == {
        f'"{ROVER} cannot: {words}"' for words in build.package(ROVER)["cannot"] if "falls out" in words}


def test_the_failure_of_the_box_that_fell_is_told_in_the_words_of_the_executive():
    """What the lead reads in a comparison must be what the Executive would ask."""
    state = MissionView(target="box_17", tasks={
        "t14": TaskRec({**TASKS["t14"]}, "done", "m12.r1.t14.a1", done_at=1.0),
        "t20": TaskRec(bring(robot_id=ROVER, task_id="t20", words="Drive to home base with the box in the jaws."), "failed", "m12.r1.t20.a1")})
    for name in ("t14", "t20"):
        state.attempts[f"m12.r1.{name}.a1"] = AttemptRec(f"m12.r1.{name}.a1", name, ROVER, 1, "task", {}, 0.0, state="completed", state_at=1.0)
    lost = state.attempts["m12.r1.t20.a1"]
    lost.state, lost.reason = "failed", "OBJECT_LOST"
    lost.hand_up = {"kind": "failed", "words": "The box is gone from my jaws.", "tried": [],
                    "known": ["The jaws held the box when I drove off.", "The jaws are empty and I stand still."]}
    assert intake._failure(state, state.tasks["t20"]) == plan_goals._loss()


def test_driving_with_the_box_is_told_but_not_wrong_as_long_as_no_fact_speaks_against_it(tmp_path, monkeypatch, capsys):
    name = "home, not told that a held box falls"
    with PretendCampus(answer=service({name: plan(*FIND, "t9", *CARRIED_BY_HAND, goal_checks=BOTH)})) as campus:
        _, page = start(tmp_path, monkeypatch, campus.endpoint, "--goal", name, "--runs", "2")
    assert [(row["right"], row["drives_with_box"], row["mule_first"]) for row in page["results"]] == [(True, True, None)] * 2
    assert "right, the rover DRIVES while it holds the box, the box is never set down" in capsys.readouterr().out


def test_a_goal_without_an_answer_is_told_and_ends_with_an_error(tmp_path, monkeypatch, capsys):
    with PretendCampus(answer=service({"find": Reply(status=400, error="No such model.")})) as campus:
        code, page = start(tmp_path, monkeypatch, campus.endpoint, "--goal", "find")
    assert code == 1 and page["results"][0]["outcome"] == "quiet" and "find: no answer, wrong (" in capsys.readouterr().out


def test_a_silent_model_is_asked_again_and_the_repeat_is_not_told_as_a_mistake(tmp_path, monkeypatch):
    asked = []

    def answer(body: dict) -> Reply:
        asked.append(body)
        return Reply(status=500, error="Busy.") if len(asked) == 1 else service(RIGHT)(body)

    with PretendCampus(answer=answer) as campus:
        code, page = start(tmp_path, monkeypatch, campus.endpoint, "--goal", "find")
    assert code == 0 and [one["result"] for one in page["results"][0]["tries"]] == ["quiet", "answered"]
    assert [one["mistakes_shown"] for one in page["results"][0]["tries"]] == ["", ""]


def test_without_a_key_nothing_is_asked(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("CREDENTIALS_DIRECTORY", raising=False)
    monkeypatch.setattr(sys, "argv", ["plan_goals", "--out", str(tmp_path / "out")])
    assert plan_goals.main("http://127.0.0.1:9/api/v1") == 1
    assert "not run: " in capsys.readouterr().out and not (tmp_path / "out").exists()


def test_another_checkout_asks_with_its_own_prompt(tmp_path, monkeypatch):
    """In a program of its own, because one program can load the Executive only once."""
    ours = Path(plan_goals.executive().prompt.__file__).parent
    theirs = tmp_path / "older" / "desktop" / "executive" / "hive_exec"
    shutil.copytree(ours, theirs, ignore=shutil.ignore_patterns("__pycache__"))
    text = (theirs / "prompt.py").read_text("utf-8")
    (theirs / "prompt.py").write_text(re.sub(r'(?m)^PROMPT_VERSION = .*$', 'PROMPT_VERSION = "prompt@older"', text), "utf-8")
    (tmp_path / "keys").mkdir()
    (tmp_path / "keys" / "arc").write_text("pretend-key")
    monkeypatch.setenv("CREDENTIALS_DIRECTORY", str(tmp_path / "keys"))
    with PretendCampus(answer=service({"no robot can": RIGHT["no robot can"]})) as campus:
        call = f"import sys; from hive_models.plan_goals import main; sys.exit(main({campus.endpoint!r}))"
        ran = subprocess.run([sys.executable, "-c", call, "--out", str(tmp_path / "out"), "--goal", "no robot can",
                              "--checkout", str(tmp_path / "older")], capture_output=True, text=True, timeout=60, check=False)
    assert ran.returncode == 0, ran.stderr
    page = json.loads((tmp_path / "out" / "plans.json").read_text("utf-8"))
    assert (page["prompt"], Path(page["executive"])) == ("prompt@older", theirs) and "prompt@older, " in ran.stdout
