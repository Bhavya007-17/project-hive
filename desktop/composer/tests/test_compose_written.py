"""A run with models, on the pretend campus: hints from documents and the body prompt. No real call."""

import json

import pytest
from hive_composer import compose
from hive_composer.outputs import agent_package
from hive_composer.service import work

import hive_models.clean_copy
from hive_common.models import ModelClient
from hive_models import body_prompt
from hive_models.body_prompt import WRITER
from hive_models.code_readers import CHECKER, READER
from hive_models.pretend_campus import DEEPSEEK, GLM, PretendCampus, Reply
from hive_models.slots import CALLER, FixedSlots, slot

from .robots import made_up
from .test_compose import settings

TEXT = "You are a robot with a base."
MODELS = {READER: DEEPSEEK, CHECKER: GLM, WRITER: DEEPSEEK}


@pytest.fixture(autouse=True)
def no_scanner(monkeypatch):
    monkeypatch.setattr(hive_models.clean_copy, "scan", lambda program, folder: [])


def run(tmp_path, public, answers=(), calls=None, robot="silent_lidar"):
    tmp_path.mkdir(exist_ok=True)
    message = made_up.message(robot, tmp_path)
    addresses = frozenset(one["repo"] for one in message["inputs"] if "repo" in one) if public else frozenset()

    def reply(body):
        (calls if calls is not None else []).append(body)
        return Reply(json.dumps({"text": TEXT}))

    with PretendCampus(reply) as service:
        client = ModelClient(
            CALLER, FixedSlots(*[slot(job, model, service.endpoint) for job, model in MODELS.items()]), service.keys()
        )
        network = {message["robot_id"]: {"host_name": "robot.hive.lan", "ip": "10.42.0.11", "ros_domain_id": 11}}
        given = settings(network=network, uploads=tmp_path, public=addresses, client=client, models=MODELS)
        order = work.Order("c1", message["robot_id"], 1, message, answers=answers)
        built, _ = compose.compose(order, tmp_path / "work", given)
    return built


def test_public_code_gets_a_body_prompt_that_a_person_is_asked_about(tmp_path):
    built = run(tmp_path, public=True)
    assert built.package["body_prompt"] == TEXT
    (question,) = [one for one in built.bundle["questions"] if one["kind"] == "body_prompt"]
    assert "draft" in question["asks"]


def only_rows(call, package):
    """Whether a question to the writer holds the fixed rules and the rows of finished facts, and nothing else."""
    rules, text = (one["content"] for one in call["messages"])
    rows = agent_package.checked_rows(package["facts"], package["limits"])
    wanted = [f"{row['id']} = {row['value']} {row.get('unit', '')}".rstrip() for row in rows]
    return rules.startswith(body_prompt.RULES) and text == "FACTS:\n" + "\n".join(wanted)


def test_private_code_gets_a_prompt_from_finished_facts_and_no_other_model_is_asked(tmp_path):
    calls = []
    built = run(tmp_path, public=False, calls=calls)
    assert built.package["body_prompt"] == TEXT
    (call,) = calls
    assert only_rows(call, built.package)


def test_an_uploaded_parameter_file_does_not_stop_the_prompt_and_only_the_rows_go_out(tmp_path):
    calls = []
    built = run(tmp_path, public=True, calls=calls, robot="gray_camera_drone")
    assert any("content_hash" in one for one in made_up.message("gray_camera_drone", tmp_path)["inputs"])
    assert built.package["body_prompt"] == TEXT
    written = [call for call in calls if call["messages"][0]["content"].startswith(body_prompt.RULES)]
    assert len(written) == 1 and only_rows(written[0], built.package)
    assert "CA_ROTOR" not in json.dumps(calls) and ".params" not in json.dumps(calls)


def test_a_rejected_prompt_is_not_in_the_next_package(tmp_path):
    (question,) = [one for one in run(tmp_path / "a", public=True).bundle["questions"] if one["kind"] == "body_prompt"]
    said = {"question": question, "answer": "reject", "choice": "", "by": "Tester", "at": 2.0}
    built = run(tmp_path / "b", public=True, answers=(said,))
    assert "body_prompt" not in built.package
    assert not [one for one in built.bundle["questions"] if one["kind"] == "body_prompt"]


def test_a_confirmed_prompt_stays_and_is_not_asked_again(tmp_path):
    (question,) = [one for one in run(tmp_path / "a", public=True).bundle["questions"] if one["kind"] == "body_prompt"]
    said = {"question": question, "answer": "confirm", "choice": "", "by": "Tester", "at": 2.0}
    built = run(tmp_path / "b", public=True, answers=(said,))
    assert built.package["body_prompt"] == TEXT
    assert not [one for one in built.bundle["questions"] if one["kind"] == "body_prompt"]


def test_a_number_of_no_fact_gives_no_prompt(tmp_path, monkeypatch):
    async def refused(*given):
        return {"text": None, "why": "3 drafts were refused. The last one: No fact has 7."}

    monkeypatch.setattr(agent_package, "write_prompt", refused)
    built = run(tmp_path, public=True)
    assert "body_prompt" not in built.package
    assert any("drafts were refused" in one["says"] for one in built.bundle["warnings"])


@pytest.mark.parametrize("chosen", [MODELS, {READER: DEEPSEEK, CHECKER: GLM}], ids=["all three", "no writer"])
def test_the_three_chosen_models_are_taken_and_a_missing_writer_stops_nothing(tmp_path, monkeypatch, chosen):
    slots = FixedSlots(*[slot(job, model) for job, model in chosen.items()])
    monkeypatch.setenv("HIVE_SLOTS", str(tmp_path / "slots.json"))
    monkeypatch.setenv("CREDENTIALS_DIRECTORY", str(tmp_path))
    monkeypatch.setattr(compose, "SlotReader", lambda path: slots)
    monkeypatch.setattr(compose.Keys, "load", lambda *given: None)
    monkeypatch.setattr(compose, "ModelClient", lambda *given: "client")
    assert compose._campus() == ("client", chosen)
