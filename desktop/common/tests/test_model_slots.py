import json
import os
import pickle

import pytest

from hive_common import pages
from hive_common.model_slots import Keys, SlotReader

ARC = "https://llm-api.arc.vt.edu/api/v1"
OTHER = "https://other.example/v1"
SECRET = "test-key-7f3a"


def slot(job="decide", **over):
    return {"schema": "hive.model_slot/v1", "job": job, "endpoint": ARC, "model_id": "example-model", "runs_on": "campus",
            "chosen_by": "Sam"} | over


def write(path, slots):
    beside = path.with_suffix(".tmp")
    beside.write_text(json.dumps(slots), "utf-8")
    os.replace(beside, path)


def test_the_robot_slot_wins_over_the_common_one(tmp_path):
    path = tmp_path / "slots.json"
    write(path, [slot(robot_id="drone-01", model_id="quick"), slot(), slot("planner", model_id="plans")])
    reader = SlotReader(path)
    assert reader.slot("decide", "drone-01")["model_id"] == "quick"
    assert reader.slot("decide", "rover-01")["model_id"] == "example-model"
    assert reader.slot("decide")["model_id"] == "example-model"
    assert reader.slot("planner", "drone-01")["model_id"] == "plans"
    assert reader.slot("veto") is None
    for one in reader.all():
        pages.check(one)


def test_the_file_is_read_again_after_a_change(tmp_path):
    path = tmp_path / "slots.json"
    reader = SlotReader(path)
    assert reader.all() == [] and reader.problem is None
    write(path, [slot()])
    assert reader.slot("decide")["model_id"] == "example-model"
    write(path, [slot(model_id="another")])
    assert reader.slot("decide")["model_id"] == "another"
    path.unlink()
    assert reader.slot("decide") is None


@pytest.mark.parametrize("text", ["{broken", "{}", json.dumps([slot(), slot()]), json.dumps([slot(runs_on="desktop")]), "[3]",
                                  "[" * 100_000, json.dumps([slot(model_id="\ud83d")]), json.dumps([slot(consent={"by": "Sam", "at": 1e999})])],
                         ids=range(8))
def test_a_broken_file_gives_no_model_and_says_so(tmp_path, text, caplog):
    path = tmp_path / "slots.json"
    path.write_text(text, "utf-8")
    reader = SlotReader(path)
    assert reader.all() == []
    assert "slots.json cannot be used" in reader.problem and reader.problem in caplog.text
    write(path, [slot()])
    assert reader.slot("decide") and reader.problem is None


def test_a_key_in_the_file_is_not_shown(tmp_path, caplog):
    path = tmp_path / "slots.json"
    path.write_text(json.dumps([slot(model_id=["Bearer sk-1234567890abcdef"])]), "utf-8")
    reader = SlotReader(path)
    assert reader.all() == [] and "cannot be used" in reader.problem
    assert "sk-1234567890abcdef" not in reader.problem + caplog.text


@pytest.mark.parametrize("field", ["endpoint", "job", "runs_on"])
def test_a_key_in_the_wrong_field_is_not_shown_even_without_a_known_beginning(tmp_path, caplog, field):
    """The text of the format check repeats the value. Only the place and the rule may be told."""
    path = tmp_path / "slots.json"
    path.write_text(json.dumps([slot(**{field: "Zq8vK3nT5wLx2RbY9cHd"})]), "utf-8")
    reader = SlotReader(path)
    assert reader.all() == [] and field in reader.problem
    assert "Zq8vK3nT5wLx2RbY9cHd" not in reader.problem + caplog.text


@pytest.mark.parametrize("text", [SECRET, f"ARC_API_KEY={SECRET}\n", f'\nexport KEY="{SECRET}"\n'])
def test_key_files(tmp_path, text):
    (tmp_path / "arc").write_text(text, "utf-8")
    keys = Keys.load(tmp_path, {"arc": ARC, "hokieai": OTHER})
    assert keys.header(ARC) == {"Authorization": f"Bearer {SECRET}"}
    assert keys.header(ARC + "/") == keys.header(ARC)
    assert not keys.has(OTHER)


def test_hokieai_gets_its_key_in_its_own_header(tmp_path):
    """Seen on December 30, 2026: with `Authorization: Bearer` HokieAI answers 401, with `api-key` it takes the key."""
    for name in ("arc", "hokieai"):
        (tmp_path / name).write_text(f"{SECRET}-{name}", "utf-8")
    keys = Keys.load(tmp_path, {"arc": ARC, "hokieai": OTHER})
    assert keys.header(ARC) == {"Authorization": f"Bearer {SECRET}-arc"}
    assert keys.header(OTHER) == keys.header(OTHER + "/") == {"api-key": f"{SECRET}-hokieai"}


@pytest.mark.parametrize("address", [
    OTHER, "http://llm-api.arc.vt.edu/api/v1", ARC + "/x", ARC + "//", "https://llm-api.arc.vt.edu.evil.example/api/v1",
    "https://llm-api.arc.vt.edu:444/api/v1", "https://LLM-api.arc.vt.edu/api/v1", "https://llm-api.arc.vt.edu", "",
])
def test_a_changed_address_never_gets_the_key(address):
    keys = Keys({ARC: SECRET})
    assert not keys.has(address)
    with pytest.raises(KeyError) as wrong:
        keys.header(address)
    assert SECRET not in str(wrong.value)


def test_no_key_leaves_by_accident():
    keys = Keys({ARC: SECRET})
    assert ARC in repr(keys) and SECRET not in repr(keys) and SECRET not in str(keys)
    assert keys.clean(f"bad key {SECRET}") == "bad key [key]"
    with pytest.raises(TypeError):
        pickle.dumps(keys)


def test_missing_and_bad_key_files(tmp_path):
    assert not Keys.load(None, {"arc": ARC}).has(ARC)
    (tmp_path / "arc").write_text("KEY=\n", "utf-8")
    assert not Keys.load(tmp_path, {"arc": ARC}).has(ARC)
    assert not Keys.load(tmp_path, {"arc": ""}).has("")
    (tmp_path / "arc").write_text(f"{SECRET} and more", "utf-8")
    with pytest.raises(ValueError) as wrong:
        Keys.load(tmp_path, {"arc": ARC})
    assert SECRET not in str(wrong.value)


def test_a_key_file_without_an_address_is_said(tmp_path, caplog):
    (tmp_path / "hokieai").write_text(SECRET, "utf-8")
    keys = Keys.load(tmp_path, {"arc": ARC, "hokieai": ""})
    assert keys.addresses() == [] and "hokieai.json" in caplog.text and SECRET not in caplog.text
