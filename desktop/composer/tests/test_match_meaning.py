"""The search by meaning and the two models, on the made-up tiny robot and the pretend campus."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

import hive_models.clean_copy
from hive_common.models import ModelClient
from hive_composer import level
from hive_composer.match import find, meaning
from hive_composer.read import fill_gaps, pipeline
from hive_models.pretend_campus import DEEPSEEK, GLM, PretendCampus, Reply
from hive_models.slots import CALLER, FixedSlots, slot

SHAPES = Path(__file__).parent / "shapes"
PUBLIC = "https://example.org/made-up/r"
MODELS = fill_gaps.models_for(DEEPSEEK, GLM)
CODE = "tiny_base/src/tiny_base_node.cpp"
QUOTE = {"file": CODE, "lines": [12, 12], "quote": '"/cmd_vel", 10, [this](const geometry_msgs::msg::Twist& message)'}
ROLE = "base.velocity_command"


def library():
    """One brick of the robot's own code whose context this robot does not have, so structure finds nothing."""
    brick = json.loads((SHAPES / "brick.json").read_text("utf-8"))
    brick["recognizer"]["context"] = [{"in": "facts", "kind": "topic", "value": "/nowhere"}]
    role = json.loads((SHAPES / "role.json").read_text("utf-8")) | {"id": ROLE, "part": "base"}
    module = {"id": "m", "bodies": ["wheeled_base"], "roles": [{"role": ROLE, "min_level": "L3"}]}
    return SimpleNamespace(roles={ROLE: role}, bricks={brick["id"]: brick}, modules={"m": module}, drafts=True,
                           hash="sha256:" + "3" * 64), brick["id"]


@pytest.fixture
def read(tmp_path, monkeypatch):
    monkeypatch.setattr(hive_models.clean_copy, "scan", lambda program, folder: [])

    def fetch(repo, commit, folder):
        for file in (SHAPES / "tiny_robot").rglob("*"):
            if file.is_file():
                target = folder / file.relative_to(SHAPES / "tiny_robot")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(file.read_bytes())

    message = {"schema": "hive.intake/v1", "robot_id": "rover-01", "not_provided": [], "by": "Tester", "inputs": [
        {"kind": "code", "repo": PUBLIC, "commit": "1" * 40, "path": "."}]}
    return pipeline.read(message, tmp_path / "read", Path("betterleaks"), "Tiny Base", fetcher=fetch)


def campus(first=QUOTE, second=QUOTE, broke=False, other=False, nothing=False, calls=None):
    def answer(body):
        text = body["messages"][-1]["content"]
        if calls is not None:
            calls.append(text)
        if "CLAIM:" in text:
            return Reply(json.dumps({"why": "made up", "broke_it": broke}))
        place = next(line.split(":")[0] for line in text.split("PLACES:\n")[1].splitlines() if "/cmd_vel" in line)
        brick = text.split("PATTERNS:\n")[1].split(":")[0]
        quote = second if body["model"] == GLM else first
        if nothing or other and body["model"] == GLM:
            return Reply(json.dumps({"brick": None, "place": None, "sources": []}))
        return Reply(json.dumps({"brick": brick, "place": place, "sources": [quote]}))
    return answer


async def run(read, tmp_path, answer, public=(PUBLIC,)):
    shelf, brick = library()
    found = find.match(read.facts, shelf, "wheeled_base")
    assert found["matches"][0]["brick"] is None, found["matches"][0]
    with PretendCampus(answer) as service:
        client = ModelClient(CALLER, FixedSlots(*(slot(job, model, service.endpoint) for job, model in MODELS.items())),
                             service.keys())
        try:
            done = await meaning.add(found, read.facts, shelf, "wheeled_base", read.cleaned.folders, public, client,
                                     MODELS, lambda jobs, code: ([[1.0]] * len(jobs), [[1.0]] * len(code)),
                                     tmp_path / "m", say=lambda _: None, wait_s=0.0)
        finally:
            await client.aclose()
    return found, done, brick


async def test_two_models_with_true_quotes_make_l2_and_a_person_binds_it(read, tmp_path):
    before, done, brick = await run(read, tmp_path, campus())
    match = done["matches"][0]
    assert (match["level"], match["brick"], match["gap"]) == ("L2", brick, f"match.{ROLE}"), match["why"]
    assert match["endpoint"]["name"] == "/tiny/cmd_vel" and match["evidence"]
    assert not {one["fact"] for one in done["unmatched"]} & set(match["interface"])
    assert "gap" not in level.confirm(match, "Tester", 1.0)


@pytest.mark.parametrize("change", [
    {"other": True},
    {"first": QUOTE | {"quote": 'create_subscription<geometry_msgs::msg::TwistStamped>'}},
    {"second": {"file": CODE, "lines": [9, 9], "quote": 'declare_parameter("command_timeout", 0.5);'}},
    {"broke": True},
], ids=["the models disagree", "a false quote", "a quote of another place", "a reason against it holds"])
async def test_every_doubt_ends_in_a_gap(read, tmp_path, change):
    before, done, _ = await run(read, tmp_path, campus(**change))
    match = done["matches"][0]
    assert (match["level"], match["interface"], match["gap"]) == ("L1", [], f"match.{ROLE}")
    assert done["unmatched"] == before["unmatched"]


async def test_when_both_find_nothing_nothing_changes(read, tmp_path):
    before, done, _ = await run(read, tmp_path, campus(nothing=True))
    assert done == before


async def test_private_code_reaches_no_model(read, tmp_path):
    calls = []
    before, done, _ = await run(read, tmp_path, campus(calls=calls), public=())
    assert done == before and not calls
