"""A hint needs a page and a quote that stand, comes from a public document and is never a value."""

import json

import pytest

from hive_common import pages
from hive_common.models import ModelClient
from hive_composer.read import doc_hints
from hive_composer.read.redact import Cleaned
from hive_models.code_readers import READER, Asker
from hive_models.pretend_campus import DEEPSEEK, PretendCampus, Reply
from hive_models.slots import CALLER, FixedSlots, slot

PUBLIC = "https://example.org/made-up/r"
CLEANED = Cleaned({}, (), (), {"user_doc1": {"manual.pdf": ["The payload is\n2 kg at most."]}})
SAID = {"hints": [{"page": 1, "about": "mass", "quote": "The payload is 2 kg at most."},
                  {"page": 1, "about": "mass", "quote": "The payload is 20 kg."},
                  {"page": 7, "about": "mass", "quote": "The payload is 2 kg"}]}


async def run(tmp_path, repositories, calls):
    def answer(body):
        calls.append(1)
        return Reply(json.dumps(SAID))

    with PretendCampus(answer) as service:
        client = ModelClient(CALLER, FixedSlots(slot(READER, DEEPSEEK, service.endpoint)), service.keys())
        try:
            asker = Asker(client, {READER: DEEPSEEK}, tmp_path, 0.0, lambda _: None)
            return await doc_hints.hints(CLEANED, repositories, [PUBLIC], asker)
        finally:
            await client.aclose()


async def test_only_a_quote_that_stands_on_its_page_becomes_something_to_check(tmp_path):
    gap, = await run(tmp_path, {"user_doc1": PUBLIC}, [])
    assert pages.errors(gap, "hive.gap/v1") == []
    assert (gap["kind"], gap["about"], gap["hint"]) == ("calibration_required", "mass", "The payload is 2 kg at most.")


async def test_an_uploaded_document_reaches_no_model(tmp_path):
    calls = []
    assert await run(tmp_path, {}, calls) == [] and calls == []


@pytest.mark.parametrize("said, gaps", [("no json at all", ["unreadable_source"]),
                                        (json.dumps({"hints": [{"page": 1, "about": "mass", "quote": "  "}]}), [])])
async def test_an_unusable_answer_is_said_and_a_blank_quote_is_no_hint(tmp_path, said, gaps):
    with PretendCampus(lambda body: Reply(said)) as service:
        client = ModelClient(CALLER, FixedSlots(slot(READER, DEEPSEEK, service.endpoint)), service.keys())
        try:
            asker = Asker(client, {READER: DEEPSEEK}, tmp_path, 0.0, lambda _: None)
            found = await doc_hints.hints(CLEANED, {"user_doc1": PUBLIC}, [PUBLIC], asker)
        finally:
            await client.aclose()
    assert [one["kind"] for one in found] == gaps
    assert all(pages.errors(one, "hive.gap/v1") == [] for one in found)


async def test_a_page_number_with_a_point_zero_ends_no_run(tmp_path):
    said = json.dumps({"hints": [{"page": 1.0, "about": "mass", "quote": "The payload is 2 kg at most."}]})
    with PretendCampus(lambda body: Reply(said)) as service:
        client = ModelClient(CALLER, FixedSlots(slot(READER, DEEPSEEK, service.endpoint)), service.keys())
        try:
            asker = Asker(client, {READER: DEEPSEEK}, tmp_path, 0.0, lambda _: None)
            gap, = await doc_hints.hints(CLEANED, {"user_doc1": PUBLIC}, [PUBLIC], asker)
        finally:
            await client.aclose()
    assert "page 1 " in gap["text"]
