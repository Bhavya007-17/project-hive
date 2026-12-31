"""What a person types is looked through before it is stored. The words are made up; none is a real password."""

import json
import os
from pathlib import Path

import pytest
from hive_common import pages
from hive_composer.service.refused import BadMessage
from hive_composer.service.typed import refuse_secrets

PROGRAM = os.environ.get("BETTERLEAKS")
needs_filter = pytest.mark.skipif(not PROGRAM, reason="BETTERLEAKS is not set: the filter for typed words was NOT tested")
EXAMPLES = [path for path in (pages.FOLDER / "onboarding/examples").glob("*.json")
            if path.name.startswith(("intake", "review_decision", "run_command"))]


@needs_filter
@pytest.mark.parametrize("words", ["wifi_password:=Sommer2027x", "the wifi password is Sommer2027x",
                                   "https://me:Sommer2027x@github.com/a/b", "ghp_1234567890abcdefghijABCDEFGHIJ123456"])
def test_a_typed_password_is_refused_with_its_place_and_not_repeated(words):
    with pytest.raises(BadMessage) as wrong:
        refuse_secrets({"by": "Maya", "inputs": [{"path": "a"}, {"xacro_args": ["arm:=true", words]}]}, Path(PROGRAM))
    assert wrong.value.errors[0].startswith("$.inputs[1].xacro_args[1]: this looks like a password")
    assert "Sommer" not in str(wrong.value) and "ghp_" not in str(wrong.value)


@needs_filter
@pytest.mark.parametrize("example", EXAMPLES, ids=lambda path: path.stem)
def test_honest_words_pass(example):
    refuse_secrets(json.loads(example.read_text("utf-8")), Path(PROGRAM))


def test_without_the_filter_nothing_passes(tmp_path):
    with pytest.raises(BadMessage, match="did not work"):
        refuse_secrets({"by": "Maya"}, tmp_path / "gone")
