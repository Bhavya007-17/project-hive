"""The examples in the README are run here, so that they cannot go stale."""

import asyncio
import json
import re
from pathlib import Path

import pytest
from hive_common import model_services, pages

from hive_models import made_up
from hive_models.code_readers import read_spots
from hive_models.pictures import Picture
from hive_models.pretend_campus import DEEPSEEK, GLM, PRETEND_KEY, VETO_MODEL, PretendCampus, Reply
from hive_models.right_answers import passing
from hive_models.scenes import mule_view, wrist_view
from hive_models.slots import slot

README = (Path(__file__).parents[1] / "README.md").read_text("utf-8")
ROOT = Path(__file__).parents[3]
PROOF = json.loads((ROOT / "contracts/executive/examples/proof--box-held.json").read_text("utf-8"))
MODELS = {"decide": f"{DEEPSEEK}-thinking-max", "look": DEEPSEEK, "veto": VETO_MODEL, "done_judge": GLM}
PICK = {"reason": "The box is measured.", "tool": "pick", "args": {"object": "box_17", "face": "front_back", "yaw_rad": 0}}


def block(kind: str) -> str:
    found = re.findall(rf"```{kind}\n(.*?)```", README, re.DOTALL)
    assert len(found) == 1
    return found[0]


def answer(done: str, body: dict) -> Reply:
    asked = json.dumps(body.get("messages", ""))
    if known := passing(body):
        return known
    if "questions" in body:
        return Reply(score=0.9)
    if "The box is held." in asked:
        return Reply(json.dumps({"verdict": done, "words": "The gripper is empty."}))
    if "Is anything under the gripper?" in asked:
        return Reply('{"seen": "A box.", "answer": "yes"}')
    return Reply(json.dumps(PICK))


@pytest.fixture
def brain(tmp_path, monkeypatch):
    """Runs the block of the README as it stands there, on a computer with one pretended key."""
    monkeypatch.setenv("CREDENTIALS_DIRECTORY", str(tmp_path))
    for home in ("HOME", "USERPROFILE"):  # the settings file of the person who runs the test stays closed
        monkeypatch.setenv(home, str(tmp_path))
    (tmp_path / "arc").write_text(f"ARC_API_KEY={PRETEND_KEY}\n", "utf-8")
    photo = tmp_path / "wrist.png"
    photo.write_bytes(wrist_view().png())

    def run(package, done="no_objection", models=MODELS):
        with PretendCampus(lambda body: answer(done, body)) as campus:
            monkeypatch.setattr(model_services, "CAMPUS_URL", campus.endpoint)
            slots = [slot(job, model, campus.endpoint) for job, model in models.items()]
            (tmp_path / "model-slots.json").write_text(json.dumps(slots), "utf-8")
            names = {}
            exec(compile(block("python"), "README.md", "exec"), names)
            before, after = ((Picture(mule_view(where, seed).url(), "mule-01 front camera, color.", f"o{seed}"),)
                             for where, seed in (("on_deck", 1), ("held", 2)))

            async def work():
                client, *rest = names["connect"](package["robot_id"], tmp_path / "model-slots.json")
                try:
                    return await names["brain"](client, *rest, package, tmp_path / "calls.jsonl", photo,
                                                "The box is held.", PROOF, before, after)
                finally:
                    await client.aclose()

            return asyncio.run(work())

    run.calls = tmp_path / "calls.jsonl"
    return run


def test_the_example_for_the_brain_runs_from_the_start_to_the_last_judge(brain, capsys):
    assert brain(made_up.package()) == PROOF
    calls = [json.loads(line) for line in brain.calls.read_text("utf-8").splitlines()]
    assert [call["job"] for call in calls] == ["decide", "look", "veto", "veto", "done_judge"]
    assert all(pages.check(call, "hive.model_call/v1")["call_id"].startswith("rover-01.c") for call in calls)
    said = capsys.readouterr().out
    assert "pick {'object': 'box_17'" in said and "'answer': 'yes'" in said and said.endswith("\nno_objection\n")


def test_the_example_ends_unproven_when_the_done_judge_objects(brain):
    ended = brain(made_up.package(), done="contradicted")
    assert (ended["verdict"], ended["objection"]["words"]) == ("unproven", "The gripper is empty.")


def test_the_example_holds_when_a_job_has_no_model(brain):
    assert brain(made_up.package(), models={"look": DEEPSEEK}) == "No model is chosen for the job decide."


def test_a_skill_that_is_not_tested_is_not_offered(brain):
    """The README says so, and says that the example packages have no tested skill."""
    for file in (ROOT / "contracts/package/examples").glob("package--*.json"):
        assert "tested" not in {card["state"] for card in json.loads(file.read_text("utf-8"))["skills"]}
    waiting = json.loads((ROOT / "contracts/package/examples/package--rover-01.json").read_text("utf-8"))
    assert "'pick' is not one of" in brain(waiting)


def test_the_list_of_spots_in_the_readme_is_one_that_the_reader_takes(tmp_path):
    file = tmp_path / "spots.json"
    file.write_text(block("json"), "utf-8")
    assert read_spots(file).spots[0].words.endswith("The unit of the value is Hz.")


def test_the_two_lines_for_systemd_are_the_ones_of_the_executive():
    unit = (ROOT / "desktop/executive/systemd/hive-executive.service").read_text("utf-8").splitlines()
    assert block("ini").splitlines() == [line for line in unit if line.startswith("LoadCredential=")]
