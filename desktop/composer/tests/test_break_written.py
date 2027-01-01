"""Attacks on the two steps that ask a model to write: a campus that is away or talks nonsense, a manual that is private
beside one that is public, and an order to the model inside a manual. The campus is a made-up one on this computer."""

import json
import shutil
from functools import partial

import pytest
from hive_composer import compose, written
from hive_composer.service import work

import hive_models.clean_copy
from hive_common import pages
from hive_common.models import ModelClient
from hive_models import code_readers
from hive_models.code_readers import CHECKER, READER
from hive_models.pretend_campus import DEEPSEEK, GLM, PretendCampus, Reply
from hive_models.slots import CALLER, FixedSlots, slot

from .robots import made_up
from .test_compose import settings
from .test_read_redact import pdf

MODELS = {READER: DEEPSEEK, CHECKER: GLM, "prompt_writer": DEEPSEEK}
OPEN, OWN = "https://example.org/manuals/open", "https://example.org/manuals/own"
LINES = {OPEN: "Open manual. The payload is two kilos at most.", OWN: "Own manual. The heron lifts with its left wing."}
TEXT = "You are a robot with a base."


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(hive_models.clean_copy, "scan", lambda program, folder: [])
    monkeypatch.setattr(written, "Asker", partial(code_readers.Asker, wait_s=0.0))


def fetch(repo, commit, folder):
    if repo in LINES:
        folder.mkdir(parents=True)
        (folder / "manual.pdf").write_bytes(pdf(LINES[repo]))
    else:
        made_up.fetcher(repo, commit, folder)


def run(tmp_path, reply, public=True, closed=False, manuals=(OPEN,)):
    message = made_up.message("silent_lidar", tmp_path)
    commit = message["inputs"][0]["commit"]
    message["inputs"] += [{"kind": "user_doc", "repo": one, "commit": commit, "path": "manual.pdf"} for one in manuals]
    allowed = {one["repo"] for one in message["inputs"]} - {OWN} if public else set()
    calls = []

    def heard(body):
        calls.append(json.dumps(body))
        return reply(body)

    with PretendCampus(heard) as service:
        slots = FixedSlots(*[slot(job, model, service.endpoint) for job, model in MODELS.items()])
        client = ModelClient(CALLER, slots, service.keys(), quiet_s=2.0)
        if not closed:
            return built(tmp_path, message, client, allowed), calls
    return built(tmp_path, message, client, allowed), calls


def built(tmp_path, message, client, allowed):
    network = {message["robot_id"]: {"host_name": "robot.hive.lan", "ip": "10.42.0.11", "ros_domain_id": 11}}
    given = settings(network=network, uploads=tmp_path, public=frozenset(allowed), client=client, models=MODELS, fetcher=fetch)
    shutil.rmtree(tmp_path / "work", ignore_errors=True)
    made, _ = compose.compose(work.Order("c1", message["robot_id"], 1, message), tmp_path / "work", given)
    assert pages.errors(made.package, "hive.package/v1") == []
    return made


def good(body):
    if "DOCUMENT" in body["messages"][1]["content"]:
        quote = next(line for line in LINES.values() if line in body["messages"][1]["content"])
        return Reply(json.dumps({"hints": [{"page": 1, "about": "mass", "quote": quote}]}))
    return Reply(json.dumps({"text": TEXT}))


@pytest.mark.parametrize("reply", [
    lambda body: Reply(status=503, error="busy"), lambda body: Reply(status=401, error="no such key"),
    lambda body: Reply(status=429, error="slow down", retry_after_s=0.0), lambda body: Reply("<html>Please log in</html>"),
    lambda body: Reply(breaks_off=True, text="{"), lambda body: Reply("")],
    ids=["busy", "key refused", "too many", "a login page", "breaks off", "nothing"])
def test_a_campus_that_does_not_help_ends_in_a_sentence_and_the_package_stays(tmp_path, reply):
    made, _ = run(tmp_path, reply)
    assert "body_prompt" not in made.package
    said = {one["id"] for one in made.package["gaps"]} | {one["says"][:24] for one in made.bundle["warnings"]}
    assert "compose.prompt" in said
    assert {"compose.hints", "hint_unread1"} & said


def test_a_campus_that_is_away_ends_in_a_sentence(tmp_path):
    made, calls = run(tmp_path, good, closed=True)
    assert calls == [] and "body_prompt" not in made.package
    assert {"compose.prompt", "compose.hints"} <= {one["id"] for one in made.package["gaps"]}


def test_a_private_manual_beside_a_public_one_reaches_no_model(tmp_path):
    made, calls = run(tmp_path, good, manuals=(OPEN, OWN))
    assert any(LINES[OPEN] in one for one in calls)
    assert not any("heron" in one or "manuals/own" in one for one in calls)
    hints = [one for one in made.package["gaps"] if one.get("hint")]
    assert [one["hint"] for one in hints] == [LINES[OPEN]]
    assert all(one["blocks"] == "nothing" and one["closed_by"] == "live_test" for one in hints)


def test_a_manual_changes_no_fact_no_skill_and_never_reaches_the_writer(tmp_path):
    (tmp_path / "a").mkdir(), (tmp_path / "b").mkdir()
    without, _ = run(tmp_path / "a", good, manuals=())
    made, calls = run(tmp_path / "b", good)
    for part in ("facts", "skills", "limits", "streams", "join", "body"):
        assert made.package[part] == without.package[part], part
    writer = [one for one in calls if "FACTS:" in one]
    assert writer and not any("payload" in one or "manual" in one for one in writer)


def test_the_same_run_read_again_keeps_the_draft_that_a_person_looks_at(tmp_path):
    """Another draft in every reading would be another question each time, and the review would never end."""
    drafts = iter(["You are a robot with a base.", "You have a base.", "You are a base."])

    def reply(body):
        return good(body) if "DOCUMENT" in body["messages"][1]["content"] else Reply(json.dumps({"text": next(drafts)}))

    first, _ = run(tmp_path, reply)
    again, _ = run(tmp_path, reply)
    assert first.package["body_prompt"] == again.package["body_prompt"]
