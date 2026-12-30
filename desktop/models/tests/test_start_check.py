"""The check at the start of a robot's brain: the names, the three fixed steps, and the sentence that makes the robot hold."""

import asyncio
import json
from pathlib import Path

import pytest
from hive_common import pages
from hive_common.model_check import test_steps
from hive_common.models import ModelClient

from hive_models.pretend_campus import DEEPSEEK, GLM, MODELS, VETO_MODEL, PretendCampus, Reply
from hive_models.right_answers import passing
from hive_models.slots import FixedSlots, slot
from hive_models.start_check import JOBS, NAME_GONE, check_models

EXAMPLES = Path(__file__).parents[3] / "contracts" / "executive" / "examples"
BRAIN = {"decide": f"{DEEPSEEK}-thinking-max", "look": DEEPSEEK, "veto": VETO_MODEL, "done_judge": GLM}


def check(campus, chosen=None, keys=None, **more):
    async def work():
        slots = FixedSlots(*(slot(job, model, campus.endpoint, **more) for job, model in (BRAIN if chosen is None else chosen).items()))
        client = ModelClient("agent:rover-01", slots, keys or campus.keys())
        try:
            return await check_models(client, slots, keys or campus.keys(), "rover-01")
        finally:
            await client.aclose()

    return asyncio.run(work())


@pytest.mark.parametrize("hides_list", [False, True])
def test_a_brain_whose_models_all_pass_may_work(hides_list):
    """HokieAI hides its list, which says nothing about a name: the three steps decide alone."""
    with PretendCampus(passing, hides_list=hides_list) as campus:
        found = check(campus)
    assert found.hold == "" and [c["job"] for c in found.checks] == list(JOBS)
    assert all(c["passed"] and c["took_s"] >= 0 for c in found.checks) and len(campus.calls) == 3 * len(JOBS)


def test_the_checks_fit_into_a_heartbeat():
    with PretendCampus(passing) as campus:
        found = check(campus)
    beat = json.loads((EXAMPLES / "heartbeat--gripping.json").read_text("utf-8"))
    assert pages.errors(beat | {"model_checks": found.checks}) == []


def test_a_name_that_is_gone_makes_the_robot_hold_without_a_question():
    with PretendCampus(passing, models=tuple(m for m in MODELS if m != BRAIN["decide"])) as campus:
        found = check(campus)
    gone = found.checks[0]
    assert (gone["passed"], gone["words"]) == (False, NAME_GONE) and all(c["passed"] for c in found.checks[1:])
    assert found.hold == f"The model for decide failed its check: {NAME_GONE}"
    assert BRAIN["decide"] not in {body["model"] for _, body in campus.calls}


def test_a_refused_key_costs_no_model_call():
    with PretendCampus(passing, refuse="vpn") as campus:
        found = check(campus)
    assert "VPN is off" in found.hold and not campus.calls
    assert not any(c["passed"] for c in found.checks)


def test_one_wrong_answer_makes_the_robot_hold():
    def answer(body):
        wrong = body["model"] == DEEPSEEK and "Where is the red square" in str(body["messages"])
        return Reply('{"place": "left"}') if wrong else passing(body)

    with PretendCampus(answer) as campus:
        found = check(campus)
    assert [c["job"] for c in found.checks if not c["passed"]] == ["look"]
    assert found.hold.startswith("The model for look failed its check: Test step 2 of 3: a wrong answer")


def test_a_job_without_a_model_makes_the_robot_hold():
    with PretendCampus(passing) as campus:
        found = check(campus, {job: model for job, model in BRAIN.items() if job != "veto"})
    assert found.hold == "No model is chosen for the job veto."
    assert [c["job"] for c in found.checks] == ["decide", "look", "done_judge"]


def test_the_slot_of_another_robot_is_not_this_robots_model():
    with PretendCampus(passing) as campus:
        found = check(campus, robot_id="mule-01")
    assert found.checks == [] and found.hold == "No model is chosen for the job decide." and not campus.calls


def test_the_steps_are_those_of_the_test_button():
    with PretendCampus(passing) as campus:
        check(campus, {"decide": DEEPSEEK})
    asked = {body["messages"][-1]["content"] for _, body in campus.calls}
    assert asked == {ask.messages[-1]["content"] for ask in test_steps("decide")}
