import json

import pytest

from hive_common import pages, plans

NAMES = {}
for file in pages.FOLDER.glob("*/*.schema.json"):
    NAMES[file.parent.name, file.name.removesuffix(".schema.json")] = json.loads(file.read_text("utf-8"))["$id"].removeprefix(pages.HOST)
GOOD = sorted(pages.FOLDER.glob("*/examples/*.json"))
BAD = sorted(pages.FOLDER.glob("*/examples/bad/*.json"))


def name_of(file, part):
    return NAMES[part, file.stem.split("--")[0]]


@pytest.mark.parametrize("file", GOOD, ids=lambda f: f.stem)
def test_good_examples_pass(file):
    assert pages.errors(json.loads(file.read_text("utf-8")), name_of(file, file.parts[-3])) == []


@pytest.mark.parametrize("file", BAD, ids=lambda f: f.stem)
def test_bad_examples_are_refused(file):
    with pytest.raises(pages.BadMessage):
        pages.check(json.loads(file.read_text("utf-8")), name_of(file, file.parts[-4]))


def test_every_message_of_the_mission_fits_its_page():
    lines = [json.loads(line) for line in (pages.FOLDER / "mission/mission.jsonl").read_text("utf-8").splitlines() if line.strip()]
    checked = [line for line in lines if line.get("schema", "").startswith("hive.")]
    assert len(checked) > 200
    assert [(line["n"], pages.errors(line["body"], line["schema"])) for line in checked if pages.errors(line["body"], line["schema"])] == []


def test_an_unknown_page_is_an_error_and_not_a_pass():
    assert pages.errors({"schema": "hive.nothing/v1"}) == ["$: there is no page 'hive.nothing/v1'"]
    assert pages.errors(["no", "object"]) == ["$: there is no page None"]


def test_two_equal_values_that_are_nested_very_deep_are_an_error_and_not_a_crash():
    page = json.loads((pages.FOLDER / "executive" / "examples" / "approval--approve.json").read_text("utf-8"))
    page["allow"] = json.loads(f"[{'[' * 900 + ']' * 900}, {'[' * 900 + ']' * 900}]")
    with pytest.raises(pages.BadMessage, match="nested"):
        pages.check(page)


def test_a_word_outside_its_list_is_found_inside_a_referred_page_too():
    draft = json.loads((pages.FOLDER / "executive/examples/plan_draft--first-stage.json").read_text("utf-8"))
    draft["tasks"][0]["success"][0]["pred"] = "delivered"
    assert any("'delivered' is not in the list executive:check" in error for error in pages.errors(draft))


def test_lists_carry_their_meaning():
    assert "GRASP_FAILED" in pages.values("executive:reason_code")
    assert pages.entry("executive:attempt_state", "unknown")["means"]


def test_the_digest_of_the_example_plan_is_the_one_it_carries():
    plan = json.loads((pages.FOLDER / "executive/examples/plan--red-box.json").read_text("utf-8"))
    assert plans.digest(plan) == plan["digest"]
    assert plans.digest({**plan, "words": "bring the blue box"}) != plan["digest"]
