import json
import sys
from pathlib import Path

import jsonschema
import pytest
from hive_common import pages

from hive_exec import draft
from hive_exec.testing import build

sys.path.append(str(Path(__file__).parent))  # pytest's import mode "importlib" does not add it
from test_cards import plan_1


def whole() -> dict:
    return build.derive_draft(plan_1())


def objects_in(part) -> list[dict]:
    """Every object of the schema that lists fields."""
    if isinstance(part, dict):
        return ([part] if "properties" in part else []) + [found for value in part.values() for found in objects_in(value)]
    return [found for value in part for found in objects_in(value)] if isinstance(part, list) else []


def test_the_schema_has_no_own_keys_and_no_reference():
    text = json.dumps(draft.schema())
    assert '"x-' not in text and "$ref" not in text and "$id" not in text
    assert '"allOf"' not in text and '"if"' not in text  # a service that forces the form of an answer does not know them
    assert all(part["additionalProperties"] is False for part in objects_in(draft.schema()))
    assert len(objects_in(draft.schema())) >= 4  # the draft, a task, a check and "fresh"


def test_the_schema_writes_out_the_lists():
    check = draft.schema()["properties"]["goal_checks"]["items"]["properties"]
    assert check["pred"]["enum"] == pages.values("executive:check")
    assert draft.schema()["properties"]["disposition"]["enum"] == ["plan", "clarify", "reject", "answer"]


def test_the_schema_is_a_fresh_copy():
    draft.schema()["properties"].clear()
    assert draft.schema()["properties"]


def test_the_schema_takes_every_good_draft():
    files = sorted((pages.FOLDER / "executive" / "examples").glob("plan_draft--*.json"))
    assert files
    for page in (whole(), *(json.loads(f.read_text("utf-8")) for f in files)):
        jsonschema.validate(page, draft.schema())
        assert draft.parse(json.dumps(page)) == (page, [])


@pytest.mark.parametrize("text", [
    "{}", "```json\n{}\n```", "```\n{}\n```", "Here is the plan:\n```json\n{}\n```\nIt has all steps."])
def test_a_draft_is_read_plain_and_from_a_block(text):
    assert draft.parse(text.replace("{}", json.dumps(whole(), indent=1))) == (whole(), [])


@pytest.mark.parametrize("text, said", [
    ("I cannot do that.", "The answer is not one JSON object."),
    ("", "The answer is not one JSON object."),
    ("[]", "The answer is not one JSON object."),
    ('{"schema": }', "The answer is not one JSON object. Line 1, column 12: Expecting value."),
    ('{"schema": "hive.plan_draft/v1", "disposition": "plan", "tasks": [', "The answer is not one JSON object. Line 1, column"),
])
def test_an_answer_that_is_no_json_says_where_it_breaks(text, said):
    made, findings = draft.parse(text)
    assert made is None and len(findings) == 1 and findings[0].startswith(said)


def test_a_mistake_is_named_with_its_task():
    page = whole()
    page["tasks"][5]["robot_id"] = "rover-01"
    del page["tasks"][2]["words"]
    made, findings = draft.parse(json.dumps(page))
    assert made is None
    ids = [page["tasks"][i]["task_id"] for i in (2, 5)]
    assert any(f.startswith(f"{ids[0]}: ") and "words" in f for f in findings)
    assert any(f.startswith(f"{ids[1]}: ") and "robot_id" in f for f in findings)


def test_a_plan_without_tasks_is_a_mistake():
    page = whole()
    del page["tasks"]
    assert draft.parse(json.dumps(page)) == (None, ["The answer: 'tasks' is a required property."])


def test_a_check_with_too_few_arguments_says_which_ones_it_takes():
    page = whole()
    task = next(t for t in page["tasks"] if any(c["pred"] == "at" for c in t["success"]))
    check = next(c for c in task["success"] if c["pred"] == "at")
    check["args"] = check["args"][:1]
    _, findings = draft.parse(json.dumps(page))
    wanted = ", ".join(pages.entry("executive:check", "at")["args"])
    assert findings == [f"{task['task_id']}: the check at takes {wanted}, and the answer gives {json.dumps(check['args'])}."]


def test_a_word_that_a_list_of_the_check_page_lacks_is_a_mistake():
    page = whole()
    page["goal_checks"][0]["pred"] = "delivered"
    page["tasks"][3]["success"][0] |= {"prover": "nobody", "fresh": {"after": "sunrise", "max_age": "M-age-pose"}}
    made, findings = draft.parse(json.dumps(page))
    task = page["tasks"][3]["task_id"]
    assert made is None
    assert findings == ["goal_checks[0].pred: 'delivered' is not in the list executive:check.",
                        f"{task}.success[0].fresh.after: 'sunrise' is not in the list executive:anchor.",
                        f"{task}.success[0].prover: 'nobody' is not in the list executive:prover."]


def test_one_mistake_everywhere_does_not_fill_the_repair():
    page = whole()
    for task in page["tasks"]:
        task |= {"robot_id": "rover-01", "stage": 1, "kind": "fly"}
    _, findings = draft.parse(json.dumps(page))
    assert 0 < len(findings) <= draft.MAX_FINDINGS
