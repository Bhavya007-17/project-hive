"""Answers of the two models that look right and prove nothing."""

import json

import pytest

from hive_composer.match import find, meaning

from . import test_match_meaning as made
from .test_match_meaning import read  # noqa: F401

OTHER_LINE = 'declare_parameter("command_timeout", 0.5);'


@pytest.mark.parametrize("quote", [
    {"lines": [1, 14], "quote": OTHER_LINE},
    {"lines": [9, 12], "quote": OTHER_LINE},
], ids=["the whole file", "a range that ends at the place"])
async def test_a_wide_range_does_not_make_a_quote_of_another_line_one_of_the_place(read, tmp_path, quote):  # noqa: F811
    _, done, _ = await made.run(read, tmp_path, made.campus(second={"file": made.CODE} | quote))
    assert done["matches"][0]["level"] == "L1"


@pytest.mark.parametrize("quote", ["(", ",", "10"])
async def test_a_quote_that_stands_everywhere_proves_nothing(read, tmp_path, quote):  # noqa: F811
    _, done, _ = await made.run(read, tmp_path, made.campus(second=made.QUOTE | {"quote": quote}))
    assert done["matches"][0]["level"] == "L1"


async def test_a_value_that_stands_in_private_files_reaches_no_model(read, tmp_path):  # noqa: F811
    """The code is public, the name that it uses comes from a parameter file that is not."""
    calls, secret = [], "/plant_seven/cmd_vel"
    facts = json.loads(json.dumps(read.facts))
    facts["inputs"].append({"id": "param_file1", "kind": "param_file", "path": "robot.yaml", "content_hash": "sha256:" + "5" * 64})
    fact = next(one for one in facts["facts"] if one["kind"] == "topic" and "cmd_vel" in str(one["value"]))
    fact["value"] = secret
    fact["sources"].append({"kind": "param_file", "input": "param_file1", "file": "robot.yaml", "lines": [3, 3],
                            "quote": f"command_topic: {secret}"})
    shelf, _ = made.library()
    found = find.match(facts, shelf, "wheeled_base")
    assert fact["id"] in {one["fact"] for one in found["unmatched"]}
    with made.PretendCampus(made.campus(calls=calls)) as service:
        client = made.ModelClient(made.CALLER, made.FixedSlots(*(made.slot(job, model, service.endpoint)
                                                                 for job, model in made.MODELS.items())), service.keys())
        try:
            await meaning.add(found, facts, shelf, "wheeled_base", read.cleaned.folders, (made.PUBLIC,), client, made.MODELS,
                              lambda jobs, code: ([[1.0]] * len(jobs), [[1.0]] * len(code)), tmp_path / "m",
                              say=lambda _: None, wait_s=0.0)
        finally:
            await client.aclose()
    assert not [text for text in calls if secret in text]
