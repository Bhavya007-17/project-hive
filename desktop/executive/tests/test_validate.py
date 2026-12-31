import sys
from dataclasses import replace
from pathlib import Path

import pytest

from hive_exec import prompt
from hive_exec.compile import compile_plan
from hive_exec.testing import build
from hive_exec.validate import _SORTS, _Names, check_draft, check_plan, phrase

sys.path.append(str(Path(__file__).parent))  # pytest's import mode "importlib" does not add it
from test_cards import facts, first, fleet, flight, frame_of, plan_1

TASKS = {task["task_id"]: task for task in plan_1()["tasks"]}
CLASS = {"pred": "class", "args": ["target", "box"], "fresh": {"after": "move_end", "max_age": "M-age-relation"}, "prover": "executive"}


def _draft():
    return build.derive_draft(plan_1())


def _task(page, task_id):
    return next(task for task in page["tasks"] if task["task_id"] == task_id)


def _check_of(task_id, number, **over):
    """An edit of a draft: replaces fields of one success check."""
    return lambda draft: _task(draft, task_id)["success"][number].update(over)


def _set(task, /, **over):
    return lambda draft: _task(draft, task).update(over)


def _goal(**over):
    return lambda draft: draft["goal_checks"][0].update(over)


def _repeat_goal(draft):
    draft["goal_checks"] = (draft["goal_checks"] * 2)[:5]


def _many_looks(draft):
    """Eleven more looks between t5 and t6 put 18 tasks into stage 2."""
    look = _task(draft, "t5")
    extra = [{**look, "task_id": f"t{n}", "after": [f"t{n - 1}" if n > 30 else "t5"], "only_if_unproven": f"t{n - 1}" if n > 30 else "t5"}
             for n in range(30, 41)]
    place = draft["tasks"].index(look) + 1
    draft["tasks"][place:place] = extra


FINDINGS = [
    # ids and order
    (_set("t4", task_id="t3"), "The id t3 is used 2 times."),
    (_set("t2", after=["t55"]), "t2 waits for t55, but there is no such task."),
    (_set("t4", only_if_unproven="t55"), "t4 runs only if t55 ends unproven, but there is no such task."),
    (_set("t4", only_if_unproven="t4"), "t4 runs only if it ends unproven itself."),
    (_set("t2", after=["t3"]), "These tasks wait for each other in a circle: t2, t3, t4, t5, t6, t7, t8, t9, t10, t11, t12, t13, t14, "
                               "t15, t16, t17, t18, t19."),
    (_set("t2", only_if_unproven="t15"), "These tasks wait for each other in a circle: t2, t3, t4, t5, t6, t7, t8, t9, t10, t11, t12, "
                                         "t13, t14, t15, t16, t17, t18, t19."),
    (_set("t14", only_if_unproven="t5"), "t14 runs only if t5 ends unproven, but only a look may be left out."),
    # sizes
    (_repeat_goal, "The goal has 5 checks. At most 4 are allowed."),
    (_many_looks, "Stage 2 has 18 tasks. At most 16 are allowed."),
    # arguments of checks
    (_check_of("t12", 0, args=["rover-01", "{pose}"]), "t12: the check at needs 3 arguments and got 2."),
    (_check_of("t12", 2, args=["rover-01", "mule-01"]), "t12: the check still needs 1 argument and got 2."),
    (_check_of("t12", 0, args=["rover-01", "{pose}", "M-no-such"]), "t12: at needs the id of a margin, and M-no-such is none."),
    (_check_of("t12", 0, args=["rover-01", "{pose}", "near"]), "t12: at needs the id of a margin, and near is none."),
    (_check_of("t12", 0, args=["rover-07", "{pose}", "M-at-tol"]), "t12: rover-07 is not a known robot."),
    (_check_of("t16", 0, args=["mule-01", "kitchen", "M-at-tol"]), "t16: kitchen is not a known place."),
    (_check_of("t13", 0, args=["mule-01/shelf", "rover-01", "M-deck-gap"]), "t13: mule-01/shelf is not a known part."),
    (_check_of("t12", 1, args=["box_99", "rover-01"]), "t12: box_99 is not a known object."),
    (_check_of("t1", 0, args=["garden", "M-coverage"]), "t1: garden is not a known zone."),
    (_check_of("t12", 2, fresh={"after": "move_end", "max_age": "M-age-never"}), "t12: there is no margin M-age-never."),
    (_check_of("t11", 0, fresh={"after": "person_done", "after_task": "t44", "max_age": "M-age-relation"}),
     "t11: the check pose_known counts from t44, but there is no such task."),
    (_goal(args=["target", "kitchen"]), "The goal: kitchen is not a known zone."),
    (_check_of("t12", 0, args=["rover-01", "{pose}", "M--x"]), "t12: at needs the id of a margin, and M--x is none."),
    (_check_of("t12", 0, args=["rover-01", "{pose}", "M-deck-gap"]),
     "t12: at needs a margin that is one number, and M-deck-gap is a range."),
    (_check_of("t13", 0, args=["mule-01/deck", "rover-01", "M-at-tol"]),
     "t13: docked needs a margin that is a range, and M-at-tol is one number."),
    (_check_of("t2", 0, args=["drone-01", "M-sigma-yaw", "M-sigma-pose"]), "t2: pose_known needs a margin in m, and M-sigma-yaw is in rad."),
    (_check_of("t2", 0, args=["drone-01", "M-sigma-pose", "M-deadline"]), "t2: pose_known needs a margin in rad, and M-deadline is in times."),
    (_check_of("t12", 0, args=["rover-01", "{pose}", "M-coverage"]), "t12: at needs a margin in m, and M-coverage is in share 0 to 1."),
    (_check_of("t1", 0, args=["search_area", "M-at-tol"]), "t1: mapped needs a margin in share 0 to 1, and M-at-tol is in m."),
    (_check_of("t3", 0, args=["target", "M-pts-min"]), "t3: located needs a margin in m, and M-pts-min is in points."),
    (_set("t10", success=[{**TASKS["t3"]["pre"][0], "args": ["arena-rules@1"]}]), "t10: arena-rules@1 is not a known set of floor rules."),
    (_check_of("t4", 0, args=["target", "box_99"]), "t4: box_99 is not a known object."),
    (_set("t10", success=[{**TASKS["t10"]["success"][0], "pred": "clear", "args": ["home_base", "rover-01", "rover-09"]}]),
     "t10: rover-09 is not a known thing."),
    # words for the object
    (_check_of("t3", 1, args=["target", "green"]), "t3: no sensor can say that something is green."),
    (_check_of("t3", 2, args=["target", "crate"]), "t3: no sensor can say that something is crate."),
    # shapes and robots
    (_set("t16", success=[TASKS["t16"]["success"][1]]),
     "t16 is a robot's task with the checks still. Hive knows no task that proves this."),
    (_check_of("t16", 0, args=["mule-01", "{pose}", "M-at-tol"]), "t16 must name the zone to stop in, not {pose}."),
    (_set("t7", only_if_unproven="t6"),
     "t7 confirms the box that t6 points at, so its \"only_if_unproven\" must name the look before t6."),
    (_set("t5", only_if_unproven="t3"), "t5 runs only if t3 ends unproven, so it must also wait for t3: name t3 in its \"after\"."),
    (_set("t3", person="pilot_ready"), "t3 is a robot's task, so it may not name a step for a person."),
    (_check_of("t18", 2, args=["target", "home_base"]), "t18 needs the part home_base, and there is none of that name."),
    (_check_of("t11", 0, args=["drone-01", "M-mule-place", "M-mule-place-yaw"]),
     "t11 looks at drone-01 as a second witness of its place. Hive does that only for a robot with a deck."),
    (_check_of("t13", 0, args=["mule-01/deck", "mule-01", "M-deck-gap"]), "t13 docks mule-01 beside itself."),
    (_check_of("t15", 0, args=["target", "rover-01/gripper"]), "t15 sets the box on rover-01/gripper, and that is no deck."),
    # what only the agent of a robot can prove
    (lambda draft: _task(draft, "t18")["success"].append(CLASS), "t18 asks the Executive to prove class, and only the agent of a robot can do that."),
    (_check_of("t14", 0, prover="executive"), "t14 asks the Executive to prove held_by, and only the agent of a robot can do that."),
    (lambda draft: draft["goal_checks"].append(CLASS), "The goal: only the agent of a robot can prove class, and that does not count for the goal."),
    (lambda draft: _task(draft, "t18")["success"].pop(1), "The goal: only the agent proves color, in t3, and that does not count for the goal."),
    # a person's step
    (lambda draft: _task(draft, "t9").pop("person"), "t9 is a person's step, but it does not say which one."),
    (_set("t9", success=[TASKS["t8"]["success"][0]]), "t9 is a person's step, and nothing can prove landed after it with the prover self."),
    (_set("t9", success=[{**TASKS["t9"]["success"][0], "prover": "self"}]),
     "t9 is a person's step, and nothing can prove pose_known after it with the prover self."),
    (_set("t9", success=[{**TASKS["t9"]["success"][0], "negate": True}]),
     "t9 is a person's step, and nothing can prove the opposite of pose_known after it."),
]


@pytest.mark.parametrize(("edit", "finding"), FINDINGS, ids=lambda v: v if isinstance(v, str) else "")
def test_a_wrong_draft_gets_one_sentence(edit, finding):
    draft = _draft()
    edit(draft)
    assert finding in _wrong(check_draft(draft, fleet(), facts()), finding)


def _wrong(found, finding):
    """What the findings say is wrong, without the way out that follows it when there is one."""
    return [finding if said.startswith(f"{finding} ") else said for said in found]


def _with_flight(task: dict) -> dict:
    """The good draft with a flight between the pilot's step and the search."""
    draft = _draft()
    search = _task(draft, "t3")
    draft["tasks"].insert(draft["tasks"].index(search), {k: v for k, v in task.items() if k != "robot_id"})
    search["after"] = [task["task_id"]]
    return draft


@pytest.mark.parametrize("task", [flight("take_off", "t50", "t2"), flight("fly", "t50", "t2")], ids=["take_off", "fly"])
def test_a_flight_may_be_a_task_of_its_own(task):
    plan, found = compile_plan(_with_flight(task), frame_of(plan_1()), fleet(), facts())
    assert found == []
    made = _task(plan, "t50")
    assert made["robot_id"] == "drone-01" and "pre" in made  # code adds the checks that every robot's task begins with
    assert check_plan(plan, fleet(), facts()) == []


def _fly(*args, without=()):
    task = flight("fly", "t50", "t2")
    task["success"] = [c | ({"args": ["drone-01", *args, "M-at-tol"]} if c["pred"] == "at" and args else {})
                       for c in task["success"] if c["pred"] not in without]
    return task


@pytest.mark.parametrize(("task", "said"), [
    (_fly("{pose}"), "t50 must name the zone to fly to, not {pose}."),
    (_fly("home_base"), "t50 flies over home_base, and the drone must stay out of the air there."),
    (_fly(without=("airborne",)), "t50"),
], ids=["pose", "home", "not-airborne"])
def test_a_wrong_flight_is_one_finding_that_names_the_way_out(task, said):
    """One mistake, one finding: the tasks after it are not blamed for what the flight does wrong."""
    [found] = check_draft(_with_flight(task), fleet(), facts())
    assert found.startswith(said) and len(found) > len(said) + 10


@pytest.mark.parametrize("pred", ["still", "landed", "airborne"])
@pytest.mark.parametrize("prover", ["self", "executive"])
def test_a_persons_step_with_another_check_reads_what_such_a_step_carries(pred, prover):
    """Models tried one check after the other, because the finding only said which one is wrong."""
    draft = _draft()
    args = ["drone-01", "landing_pad"] if pred == "landed" else ["drone-01"]
    _task(draft, "t9")["success"] = [TASKS["t9"]["success"][0] | {"pred": pred, "args": args, "prover": prover}]
    found = check_draft(draft, fleet(), facts())
    assert all("pose_known of the robot that the step is about, counted from person_done, with the prover executive" in said for said in found)
    assert found or (pred, prover) == ("still", "executive")  # code can prove that one, too


def test_the_finding_on_an_unknown_task_lists_every_sort_there_is():
    for name, form in prompt.FORMS.items():
        if name != "person":
            kind = form.task["kind"]
            preds = {check["pred"] for check in form.task["success"]}
            assert any(set(sort.split(" and ")) <= preds for sort in _SORTS[kind].split("; ")), name


def test_a_good_draft_and_a_good_plan_have_no_findings():
    assert check_draft(_draft(), fleet(), facts()) == []
    assert check_plan(plan_1(), fleet(), facts()) == []


def test_the_projection_is_part_of_the_check():
    draft = _draft()
    draft["tasks"] = [t for t in draft["tasks"] if t["task_id"] != "t13"]
    _task(draft, "t14")["after"] = ["t12"]
    found = check_draft(draft, fleet(), facts())
    assert "t15 sets the box on mule-01/deck, but that deck does not stand beside rover-01." in first(found)


def test_an_id_of_a_finished_task_is_not_used_again():
    found = check_draft(_draft(), fleet(), facts(done={"t1": TASKS["t1"]}))
    assert found == ["The id t1 belongs to a finished task. Use a new id."]


def test_a_task_may_wait_for_a_finished_one():
    draft = _draft()
    draft["tasks"] = draft["tasks"][1:]
    assert check_draft(draft, fleet(), facts(done={"t1": TASKS["t1"]})) == []


def test_the_goal_checks_may_not_change_after_the_first_approval():
    pins = plan_1()["goal_checks"]
    assert check_draft(_draft(), fleet(), facts(goal_pins=pins[::-1])) == []
    changed = "The goal checks differ from those the lead approved. They may not change: repeat the approved ones exactly."
    assert changed in check_draft(_draft(), fleet(), facts(goal_pins=pins[:2]))
    other = [{**pins[0], "args": ["target", "search_area"]}, *pins[1:]]
    assert changed in check_draft(_draft(), fleet(), facts(goal_pins=other))
    twice = _draft() | {"goal_checks": [pins[0], pins[0], pins[1]]}
    assert changed in check_draft(twice, fleet(), facts(goal_pins=[pins[0], pins[1], pins[1]]))


def test_no_robot_can_do_it_names_each_reason():
    rover, mule, drone = fleet()
    found = check_draft(_draft(), [replace(rover, skills=rover.skills - {"pick"}), mule, drone], facts())
    assert found == ["No robot can do t14. rover-01: Its skill pick is paused. mule-01: It has no skill pick. drone-01: It has no skill pick. "
                     "Plan without t14, or reject the goal when it needs t14."]


def test_an_empty_fleet_is_said_once_per_task():
    found = check_draft(_draft(), [], facts())
    assert "No robot can do t3. No robot is ready. Plan without t3, or reject the goal when it needs t3." in found


def test_an_answer_that_is_no_plan():
    assert check_draft(build.example("executive", "plan_draft--cannot"), fleet(), facts()) == ["The answer holds no plan."]
    draft = _draft()
    del draft["tasks"][0]["words"]
    assert check_draft(draft, fleet(), facts()) == ["The plan does not fit its page. t1: 'words' is a required property"]


def test_an_answer_of_the_wrong_kind_is_a_finding_and_no_error():
    assert check_draft(_draft() | {"tasks": 5}, fleet(), facts()) == ["The plan does not fit its page. $.tasks: 5 is not of type 'array'"]
    assert check_draft([], fleet(), facts()) == ["The plan does not fit its page. $: [] is not of type 'object'"]
    assert check_plan(plan_1() | {"tasks": True}, fleet(), facts()) == [
        "The plan does not fit its page. $.tasks: True is not of type 'array'"]


def test_too_many_tasks_are_counted_and_not_quoted():
    draft = _draft()
    draft["tasks"] = [{**TASKS["t1"], "task_id": f"t{n}"} for n in range(1, 32)]
    draft["tasks"] = [{k: v for k, v in t.items() if k in ("task_id", "kind", "words", "success")} for t in draft["tasks"]]
    assert check_draft(draft, fleet(), facts()) == [
        "The plan has 31 tasks. At most 30 are allowed. Leave out what the goal does not need."]
    plan = plan_1()
    plan["tasks"] = [{**TASKS["t1"], "task_id": f"t{n}"} for n in range(1, 42)]
    assert check_plan(plan, fleet(), facts()) == [
        "The plan has 41 tasks. At most 40 are allowed. Leave out what the goal does not need."]


@pytest.mark.parametrize(("words", "finding"), [
    ("red box", []),
    ("a b c d e f", []),
    ("abcdefghij abcdefghij abcdefghij", []),
    ("a b c d e f g", ['"a b c d e f g" has more than 6 words.']),
    ("wonderfully enormous cardboard boxes", ['"wonderfully enormous cardboard boxes" has more than 32 characters.']),
    ("Red box", ['"Red box" may hold only lower-case words, no digits.']),
    ("box 17", ['"box 17" may hold only lower-case words, no digits.']),
])
def test_the_words_for_an_object(words, finding):
    assert phrase(words) == finding


# A plan again at the approval and before sending


def test_the_robot_of_a_task_must_be_ready_and_able():
    rover, mule, drone = fleet()
    found = check_plan(plan_1(), [rover, mule], facts())
    assert "t3 is for drone-01, but that robot is not ready." in found
    found = check_plan(plan_1(), [rover, replace(mule, skills=mule.skills - {"dock_to"}), drone], facts())
    assert "t13 is for mule-01, but that robot cannot do it now. Its skill dock_to is paused." in found


def test_a_goal_that_was_approved_with_a_check_of_the_agent_can_still_be_planned():
    """It may not change any more, so the finding would leave no plan at all."""
    pins = [*plan_1()["goal_checks"], CLASS]
    assert check_draft(_draft() | {"goal_checks": pins}, fleet(), facts(goal_pins=pins)) == []


def test_a_goal_that_only_the_agent_can_prove_is_no_mistake():
    """Such a goal has no better check. The plan says so in `cannot_prove`, and the lead decides."""
    draft = _draft()
    draft["tasks"] = draft["tasks"][:14]
    held = _task(draft, "t14")["success"][0] | {"prover": "executive"}
    assert check_draft(draft | {"goal_checks": [held]}, fleet(), facts()) == []


def test_a_plan_is_checked_again_for_its_goal_and_its_order():
    pins = plan_1()["goal_checks"]
    assert check_plan(plan_1(), fleet(), facts(goal_pins=pins[:2])) == [
        "The goal checks differ from those the lead approved. They may not change: repeat the approved ones exactly."]
    assert first(check_plan(plan_1(), fleet(), facts(box_place="deck"))) == ["t14 grips the box, but the box is on the deck."]
    plan = plan_1()
    _task(plan, "t12")["success"][0]["args"][0] = "rover-07"
    assert "t12: rover-07 is not a known robot. Take a name from the facts." in check_plan(plan, fleet(), facts())
    plan = plan_1()
    _task(plan, "t2")["after"] = ["t55"]
    assert check_plan(plan, fleet(), facts()) == [
        't2 waits for t55, but there is no such task. Take t55 out of its "after" or name another task.']


def test_a_running_plan_is_checked_only_for_what_is_left():
    # t4 to t7 were skipped, because t3 had already tied the box; t8 is over, so nothing waits for them any more.
    done = {t: TASKS[t] for t in ("t1", "t2", "t3", "t8", "t9", "t10", "t11")}
    now = facts(done=done, target_known=True, goal_pins=plan_1()["goal_checks"])
    assert check_plan(plan_1(), fleet(), now) == []
    drone_gone = check_plan(plan_1(), fleet("rover-01", "mule-01"), now)
    assert "t18 is for drone-01, but that robot is not ready." in drone_gone
    assert not any(finding.startswith(("t3 ", "t4 ")) for finding in drone_gone)


def test_a_plan_with_more_than_16_tasks_in_a_stage():
    plan = plan_1()
    for task in plan["tasks"]:
        task["stage"] = 1
    assert "Stage 1 has 19 tasks. At most 16 are allowed. Leave out what the goal does not need." in check_plan(plan, fleet(), facts())
    for task in plan["tasks"][16:]:
        task["stage"] = 2
    assert check_plan(plan, fleet(), facts()) == []  # 16 are allowed


def test_a_plan_with_five_stages():
    plan = plan_1()
    for number, task in enumerate(plan["tasks"]):
        task["stage"] = number % 5 + 1
    assert "The plan has 5 stages. At most 4 are allowed." in check_plan(plan, fleet(), facts())


def test_a_check_of_no_list_is_a_finding_and_no_crash():
    check = {**TASKS["t12"]["success"][0], "pred": "is_happy"}
    assert _Names(fleet(), facts(), {"t12"}).check("t12", check) == [
        "t12: Hive knows no check is_happy. Take one from the list of checks."]
    draft = _draft()
    _task(draft, "t12")["success"][0]["pred"] = "is_happy"
    [finding] = check_draft(draft, fleet(), facts())
    assert "is_happy" in finding
