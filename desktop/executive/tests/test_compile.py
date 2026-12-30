import copy
import hashlib
import sys
from dataclasses import replace
from pathlib import Path

import pytest
from hive_common import pages, plans

from hive_exec.compile import compile_plan, diff, finish, zones_hash
from hive_exec.testing import build

sys.path.append(str(Path(__file__).parent))  # pytest's import mode "importlib" does not add it
from test_cards import case_plan, facts, fleet, frame_of, plan_1

TASKS = {task["task_id"]: task for task in plan_1()["tasks"]}
OTHER_ZONES = "sha256:" + "0" * 64

# Where the box is and what is known when the planner makes the second plan of a case.
PLANNER_CASES = {
    "stop-all": {"box_place": "floor", "target_known": True},
    "agent-restart": {"box_place": "floor", "target_known": True},
    "model-silent": {"box_place": "floor", "target_known": True},
    "wifi-gap": {"box_place": "gripper", "target_known": True},
    "executive-restart": {"box_place": "deck", "target_known": True},
    "pilot-takes-over": {"box_place": "home", "target_known": True},
}
CODE_CASES = ("grip-fails", "box-not-on-deck", "battery-low")
BY_CODE = ("stage", "robot_id", "why_robot", "handoff_id", "needs", "pre", "hold")  # what a draft does not hold


def _open(page):
    """A plan without the two hashes that depend on the live world."""
    page = copy.deepcopy(page)
    del page["digest"], page["versions"]["zones_hash"]
    return page


def _compiled(plan, cards=None, **known):
    return compile_plan(build.derive_draft(plan), replace(frame_of(plan), zones_hash=OTHER_ZONES), cards or fleet(), facts(**known))


def test_the_draft_of_the_script_becomes_the_plan_of_the_script():
    plan, findings = _compiled(plan_1())
    assert findings == []
    assert _open(plan) == _open(plan_1())
    assert plan["versions"]["zones_hash"] == OTHER_ZONES
    same, _ = compile_plan(build.derive_draft(plan_1()), frame_of(plan_1()), fleet(), facts())
    assert same == plan_1()  # with the same zones even the digest is the same


@pytest.mark.parametrize("case_id", PLANNER_CASES)
def test_the_plans_that_the_planner_makes_in_the_cases(case_id):
    wanted = case_plan(case_id)
    done = {t: task for t, task in TASKS.items() if t not in {task["task_id"] for task in wanted["tasks"]}}
    plan, findings = _compiled(wanted, done=done, goal_pins=wanted["goal_checks"], **PLANNER_CASES[case_id])
    assert findings == []
    assert _open(plan) == _open(wanted)


@pytest.mark.parametrize("case_id", PLANNER_CASES)
def test_a_draft_that_still_waits_for_finished_tasks_gives_the_same_plan(case_id):
    wanted = case_plan(case_id)
    left = {task["task_id"] for task in wanted["tasks"]}
    tasks = [task | {"after": [*TASKS.get(task["task_id"], {}).get("after", []), *task.get("after", [])]} for task in wanted["tasks"]]
    draft = build.derive_draft(wanted | {"tasks": [task | {"after": list(dict.fromkeys(task["after"]))} for task in tasks]})
    done = {t: task for t, task in TASKS.items() if t not in left}
    plan, findings = compile_plan(draft, frame_of(wanted), fleet(), facts(done=done, **PLANNER_CASES[case_id]))
    assert findings == []
    assert plan == wanted


@pytest.mark.parametrize("case_id", CODE_CASES)
def test_finish_completes_the_plans_that_code_makes(case_id):
    wanted = case_plan(case_id)
    tasks = copy.deepcopy(wanted["tasks"])
    for task in tasks:
        for key in BY_CODE if task["task_id"] in ("t20", "t21", "t22") else ("stage",):
            task.pop(key, None)
    assert finish(tasks, wanted["goal_checks"], frame_of(wanted), fleet(), wanted["change"]) == wanted


def test_finish_says_when_no_robot_can_do_a_new_task():
    wanted = case_plan("box-not-on-deck")
    del wanted["tasks"][1]["robot_id"]
    with pytest.raises(ValueError, match="No robot can do t21. rover-01: It has no skill fly_to."):
        finish(wanted["tasks"], wanted["goal_checks"], frame_of(wanted), fleet("rover-01"), wanted["change"])


def test_finish_gives_no_plan_that_does_not_fit_its_page():
    wanted = case_plan("grip-fails")
    with pytest.raises(ValueError, match="versions.packages"):
        finish(wanted["tasks"], wanted["goal_checks"], frame_of(wanted), [], wanted["change"])


def test_a_draft_with_findings_gives_no_plan():
    plan, findings = _compiled(plan_1(), done={"t1": TASKS["t1"]})
    assert plan is None
    assert findings == ["The id t1 belongs to a finished task. Use a new id."]


def test_a_robot_task_with_a_person_step_gives_a_finding_and_no_error():
    draft = build.derive_draft(plan_1())
    draft["tasks"][2]["person"] = "pilot_ready"
    plan, findings = compile_plan(draft, frame_of(plan_1()), fleet(), facts())
    assert plan is None
    assert findings == ["t3 is a robot's task, so it may not name a step for a person. Take \"person\" out of t3."]


def test_a_plan_of_person_steps_without_any_robot_is_a_finding_and_no_error():
    check = {"pred": "arena_ok", "args": ["arena-rules@2"], "fresh": {"after": "person_done", "max_age": "M-age-box"},
             "prover": "executive"}
    step = {"task_id": "t1", "kind": "person", "words": "Move the boxes apart.", "person": "fix_layout", "success": [check]}
    draft = build.derive_draft(plan_1()) | {"goal_checks": [check], "tasks": [step]}
    plan, findings = compile_plan(draft, frame_of(plan_1()), [], facts())
    assert plan is None
    assert findings == ["The plan does not fit its page. $.versions.packages: [] should be non-empty"]
    plan, findings = compile_plan(draft, frame_of(plan_1()), fleet(), facts())
    assert (plan["tasks"][0]["person"], findings) == ({"step": "fix_layout"}, [])


def test_a_landing_alone_keeps_the_stage_of_the_flight_that_is_over():
    draft = build.derive_draft(plan_1())
    draft["tasks"] = draft["tasks"][-1:]
    done = {t: task for t, task in TASKS.items() if t != "t19"}
    known = facts(done=done, drone_flying=True, target_known=True, box_place="home")
    plan, findings = compile_plan(draft, frame_of(plan_1()), fleet(), known)
    assert findings == []
    assert plan["stages"] == [{"stage": 4, "words": "Prove from the air that it is there.", "preview": False}]
    assert plan["tasks"][0]["stage"] == 4


def test_a_look_that_waited_for_a_finished_search_stays_the_same_look():
    draft = build.derive_draft(plan_1())
    draft["tasks"] = draft["tasks"][3:]
    done = {t: TASKS[t] for t in ("t1", "t2", "t3")}
    plan, findings = compile_plan(draft, frame_of(plan_1()), fleet(), facts(done=done, drone_flying=True))
    assert findings == []
    assert (plan["tasks"][0]["after"], plan["tasks"][0]["only_if_unproven"]) == (["t3"], "t3")


def test_the_second_box_has_its_own_handoff():
    draft = build.derive_draft(plan_1())
    text = {t: f"t{int(t[1:]) + 20}" for t in ("t12", "t13", "t14", "t15", "t16")}
    draft["tasks"] = [t for t in draft["tasks"] if t["task_id"] in text]
    for task in draft["tasks"]:
        task["task_id"] = text[task["task_id"]]
        task["after"] = [text[t] for t in task["after"] if t in text]
        for check in task["success"]:
            check["args"] = [a.replace("target", "box_23") for a in check["args"]]
    done = {t: task for t, task in TASKS.items() if t in text or t == "t1"}
    known = facts(done=done, target_known=True, objects=frozenset(("box_17", "box_23")))
    plan, findings = compile_plan(draft, frame_of(plan_1()), fleet(), known)
    assert findings == []
    drive, dock, pick, place, carry = plan["tasks"]
    assert [t.get("handoff_id") for t in plan["tasks"]] == [None, "h2", "h2", "h2", None]
    assert pick["pre"][0]["args"] == ["box_23", "rover-01"]
    assert place["pre"][0]["fresh"]["after_task"] == "t33"
    assert (carry["pre"][0]["args"], carry["pre"][0]["fresh"]["after_task"]) == (["box_23", "mule-01/deck"], "t35")


def _draft_of(*task_ids, extra=()):
    """The tasks of the script in this order, each waiting for the one before, as the planner would write them."""
    draft = build.derive_draft(plan_1())
    tasks = {task["task_id"]: task for task in (*draft["tasks"], *extra)}
    draft["tasks"] = [{**{k: v for k, v in tasks[t].items() if k != "after"}, **({"after": [task_ids[i - 1]]} if i else {})}
                      for i, t in enumerate(task_ids)]
    return draft


def _bring(zone="home_base"):
    moved = {"after": "move_end", "max_age": "M-age-relation"}
    return {"task_id": "t50", "kind": "task", "words": "Drive home with the box.", "success": [
        {"pred": "at", "args": ["rover-01", zone, "M-at-tol"], "fresh": {"after": "move_end", "max_age": "M-age-telemetry"}, "prover": "self"},
        {"pred": "held_by", "args": ["target", "rover-01/gripper"], "fresh": moved, "prover": "self"}]}


def test_a_rover_that_grips_before_the_mule_comes_gets_the_right_conditions():
    plan, findings = compile_plan(_draft_of("t12", "t14", "t13", "t15", "t16"), frame_of(plan_1()), fleet(), facts(target_known=True))
    assert findings == []
    tasks = {task["task_id"]: task for task in plan["tasks"]}
    assert {t: tasks[t].get("handoff_id") for t in tasks} == {"t12": None, "t14": "h1", "t13": "h1", "t15": "h1", "t16": None}
    assert "hold" not in tasks["t14"]  # no mule is there that could move
    assert tasks["t13"]["hold"][0]["args"] == ["rover-01"]  # the rover holds the box and stands still
    assert (tasks["t15"]["pre"][0]["args"], tasks["t15"]["pre"][0]["fresh"]["after_task"]) == (["mule-01/deck"], "t13")
    assert tasks["t15"]["hold"][0]["args"] == ["mule-01"]


def test_the_grip_of_a_second_box_does_not_wait_for_a_mule_that_has_left():
    done = {t: TASKS[t] for t in ("t1", "t12", "t13", "t14", "t15", "t16")}
    draft = _draft_of("t12", "t14")
    for task in draft["tasks"]:
        task["task_id"] = f"t{int(task['task_id'][1:]) + 20}"
    draft["tasks"][1]["after"] = ["t32"]
    plan, findings = compile_plan(draft, frame_of(plan_1()), fleet(), facts(done=done, target_known=True))
    assert findings == []
    assert "hold" not in plan["tasks"][1]


def test_a_robot_that_brings_the_box_in_its_jaws():
    draft = _draft_of("t50", extra=[_bring()])
    known = facts(done={t: TASKS[t] for t in ("t12", "t14")}, target_known=True, box_place="gripper")
    plan, findings = compile_plan(draft, frame_of(plan_1()), fleet(), known)
    assert findings == []
    bring = plan["tasks"][0]
    assert (bring["robot_id"], bring["stage"]) == ("rover-01", 3)
    assert [(c["pred"], c["args"]) for c in bring["pre"]] == [("held_by", ["target", "rover-01/gripper"])]
    draft["tasks"][0]["success"][0]["args"][0] = "mule-01"
    _, findings = compile_plan(draft, frame_of(plan_1()), fleet(), known)
    assert "mule-01: It has no gripper." in " ".join(findings)


@pytest.mark.parametrize(("task_ids", "words"), [
    (("t12", "t13", "t14", "t15", "t16"), "Load it on the mule and bring it home."),
    (("t12", "t14", "t13", "t15"), "Load it on the mule."),
    (("t12", "t14", "t50"), "Drive with it in the gripper."),
    (("t12", "t14"), "Grip it and hold it."),
    (("t12",), "Move the robots into place."),
])
def test_the_stage_words_say_only_what_the_tasks_do(task_ids, words):
    plan, findings = compile_plan(_draft_of(*task_ids, extra=[_bring()]), frame_of(plan_1()), fleet(), facts(target_known=True))
    assert findings == []
    assert [stage["words"] for stage in plan["stages"]] == [words]


def test_a_goal_check_that_no_task_proves_is_said_in_the_plan():
    draft = build.derive_draft(plan_1())
    extra = {"pred": "empty", "args": ["search_area"], "fresh": {"after": "move_end", "max_age": "M-age-relation"}, "prover": "executive"}
    draft["goal_checks"].append(extra)
    plan, findings = compile_plan(draft, frame_of(plan_1()), fleet(), facts())
    assert findings == []
    assert plan["cannot_prove"] == ["No task proves that search_area is empty."]


def test_a_goal_that_only_the_agent_proves_is_said_in_the_plan():
    """The lead reads it before the approval: the Executive cannot say at the end that the goal is reached."""
    draft = _draft_of("t12", "t14")
    draft["goal_checks"] = [TASKS["t14"]["success"][0] | {"prover": "executive"}]
    plan, findings = compile_plan(draft, frame_of(plan_1()), fleet(), facts(target_known=True))
    assert findings == []
    assert plan["cannot_prove"] == ["Only the agent of a robot proves that rover-01/gripper holds target."]


def test_the_stage_words_name_the_thing_of_the_goal():
    draft = build.derive_draft(plan_1())
    for check in (*draft["goal_checks"], *(c for t in draft["tasks"] for c in t["success"])):
        if check["pred"] == "color":
            check["args"][1] = "blue"
    plan, _ = compile_plan(draft, frame_of(plan_1()), fleet(), facts())
    assert plan["stages"][1]["words"] == "Find the blue box and tie it to one LiDAR box."


def test_one_flight_is_flown_by_one_drone():
    plan, findings = _compiled(plan_1(), fleet("rover-01", "mule-01", "drone-01", "drone-02"))
    assert findings == []
    assert {t["robot_id"] for t in plan["tasks"] if t.get("robot_id", "").startswith("drone")} == {"drone-01"}
    assert next(t for t in plan["tasks"] if t["task_id"] == "t3")["why_robot"] == "Chosen from 2 robots that can."


def test_the_drone_of_the_safety_pilot_flies_and_an_unused_robot_comes_first():
    draft = build.derive_draft(plan_1())
    for task in draft["tasks"]:
        if task["task_id"] in ("t2", "t8", "t17", "t19"):
            task["success"][0]["args"][0] = "drone-02"
    cards = fleet("rover-01", "rover-02", "mule-01", "drone-01", "drone-02")
    plan, findings = compile_plan(draft, frame_of(plan_1()), cards, facts())
    assert findings == []
    robots = {t["task_id"]: t.get("robot_id") for t in plan["tasks"]}
    assert {robots[t] for t in ("t3", "t4", "t5", "t7", "t8", "t18", "t19")} == {"drone-02"}
    assert robots["t11"] == "rover-02"  # rover-01 has mapped and pointed; no check names the witness


def test_one_handoff_is_done_by_one_arm():
    draft = build.derive_draft(plan_1())
    for task in draft["tasks"]:
        if task["task_id"] in ("t12", "t13", "t14"):
            for check in task["success"]:
                check["args"] = [a.replace("rover-01", "rover-02") for a in check["args"]]
        if task["task_id"] == "t15":
            task["success"] = task["success"][:1]  # only "on the deck": no check names the gripper
    cards = fleet("rover-01", "rover-02", "mule-01", "drone-01")
    plan, findings = compile_plan(draft, frame_of(plan_1()), cards, facts())
    assert findings == []
    assert [t["robot_id"] for t in plan["tasks"] if t["task_id"] in ("t12", "t14", "t15")] == ["rover-02"] * 3


def test_a_new_plan_in_the_middle_of_a_flight_keeps_the_drone_that_flies():
    draft = build.derive_draft(plan_1())
    draft["tasks"] = draft["tasks"][3:]
    next(t for t in draft["tasks"] if t["task_id"] == "t8")["success"][0]["args"][0] = "drone-02"
    done = {t: copy.deepcopy(TASKS[t]) for t in ("t1", "t2", "t3")}
    done["t3"]["robot_id"] = "drone-02"  # the second drone made the search
    cards = fleet("rover-01", "mule-01", "drone-01", "drone-02")
    plan, findings = compile_plan(draft, frame_of(plan_1()), cards, facts(done=done, drone_flying=True))
    assert findings == []
    assert [t["robot_id"] for t in plan["tasks"] if t["task_id"] in ("t4", "t5", "t7", "t8")] == ["drone-02"] * 4


def test_a_new_plan_chooses_the_witness_that_the_first_plan_chose():
    cards = fleet("rover-01", "rover-02", "mule-01", "drone-01")
    first, _ = _compiled(plan_1(), cards)
    draft = build.derive_draft(plan_1())
    draft["tasks"] = draft["tasks"][10:]
    done = {t["task_id"]: t for t in first["tasks"][:10] if t["task_id"] not in ("t4", "t5", "t6", "t7")}
    plan, findings = compile_plan(draft, frame_of(plan_1()), cards, facts(done=done, target_known=True))
    assert findings == []
    assert plan["tasks"][0]["robot_id"] == first["tasks"][10]["robot_id"] == "rover-02"  # rover-01 made the map


def test_a_new_plan_in_the_middle_of_a_handoff_keeps_the_arm_that_holds_the_box():
    draft = build.derive_draft(plan_1())
    draft["tasks"] = [t for t in draft["tasks"] if t["task_id"] in ("t15", "t16")]
    draft["tasks"][0]["success"] = draft["tasks"][0]["success"][:1]  # only "on the deck": no check names the gripper
    done = {t: copy.deepcopy(TASKS[t]) for t in ("t1", "t12", "t13", "t14")}
    for task in done.values():
        task["robot_id"] = task["robot_id"].replace("rover-01", "rover-02")
        for check in task["success"]:
            check["args"] = [a.replace("rover-01", "rover-02") for a in check["args"]]
    cards = fleet("rover-01", "rover-02", "mule-01", "drone-01")
    plan, findings = compile_plan(draft, frame_of(plan_1()), cards, facts(done=done, target_known=True, box_place="gripper"))
    assert findings == []
    assert (plan["tasks"][0]["robot_id"], plan["tasks"][0]["handoff_id"]) == ("rover-02", "h1")


def _leaves(node, path=()):
    items = node.items() if isinstance(node, dict) else enumerate(node) if isinstance(node, list) else None
    if items is None:
        yield path
        return
    for key, value in items:
        yield from _leaves(value, (*path, key))


def test_the_digest_covers_every_field():
    plan = plan_1()
    assert plans.digest(plan) == plan["digest"]
    paths = [path for path in _leaves(plan) if path != ("digest",)]
    assert len(paths) > 400
    for path in paths:
        changed = copy.deepcopy(plan)
        node = changed
        for key in path[:-1]:
            node = node[key]
        value = node[path[-1]]
        node[path[-1]] = (not value) if isinstance(value, bool) else value + 1 if isinstance(value, (int, float)) else value + "x"
        assert plans.digest(changed) != plan["digest"], path


def test_the_page_of_every_compiled_plan_is_right():
    plan, _ = _compiled(plan_1())
    pages.check(plan)
    assert plan["digest"] == plans.digest(plan) != plan_1()["digest"]


def test_zones_hash_is_the_hash_of_the_canonical_text():
    zones = [{"name": "home_base", "source": "declared", "corners": [{"y": 0.0, "x": 1.5}]}]
    text = b'[{"corners":[{"x":1.5,"y":0}],"name":"home_base","source":"declared"}]'
    assert zones_hash(zones) == f"sha256:{hashlib.sha256(text).hexdigest()}"
    assert zones_hash(zones) != zones_hash([])


@pytest.mark.parametrize("source", [value for value in pages.values("perception:zone_source") if value != "declared"])
def test_zones_hash_counts_only_the_zones_that_stay_the_same_for_the_mission(source):
    home, other = {"name": "home_base", "source": "declared", "z_max_m": 0.0}, {"name": "landing_pad", "source": source, "z_max_m": 0.0}
    assert zones_hash([home, other]) == zones_hash([home, other | {"z_max_m": 2.0}]) == zones_hash([home])
    assert zones_hash([home | {"z_max_m": 2.0}, other]) != zones_hash([home, other])


def test_diff_names_new_gone_and_changed_tasks():
    old, new = plan_1(), case_plan("grip-fails")
    said = diff(old, new)
    assert said[0] == "New: t20, Safety pilot: take the remote and say that you are ready for a flight to look for the box."
    assert "New: t21, drone-01: Look for the red box again and take one picture of the rover, the likely box and the boxes around it." in said
    assert "Gone: t1, rover-01: Drive a lap, map the floor and park facing the boxes." in said
    assert "Changed: t14, it now waits for t24." in said
    assert not any("t16" in sentence for sentence in said)
    assert diff(old, old) == []


def test_diff_says_what_is_different_in_a_task():
    old, new = plan_1(), plan_1()
    new["tasks"][0]["words"] = "Map the floor."
    new["tasks"][1].pop("after")
    new["tasks"][2]["robot_id"] = "drone-02"
    new["tasks"][3].pop("only_if_unproven")
    new["tasks"][15]["success"].pop()
    new["goal_checks"].pop()
    assert diff(old, new) == [
        'Changed: t1, it now says "Map the floor".',
        "Changed: t2, it no longer waits for another task.",
        "Changed: t3, drone-02 does it instead of drone-01.",
        "Changed: t4, it runs in any case.",
        "Changed: t16, what proves it.",
        "Changed: what proves that the mission is done.",
    ]
