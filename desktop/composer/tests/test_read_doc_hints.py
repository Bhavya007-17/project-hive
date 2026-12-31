"""A hint needs a page and a quote that stand, comes from a public document and is never a value."""

import json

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
