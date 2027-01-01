"""A file name that is no UTF-8 text, as Linux allows it: the file is not read, a sentence counts it, and the hash of the
copy still covers its name and its text."""

import os
from pathlib import Path

import pytest

import hive_models.clean_copy
from hive_composer.read import pipeline

pytestmark = pytest.mark.skipif(os.name == "nt", reason="NOT RUN: Windows takes no such file name")


def read(tmp_path, monkeypatch, files):
    monkeypatch.setattr(hive_models.clean_copy, "scan", lambda program, folder: [])

    def fetch(repo, commit, folder):
        for name, content in ({b"own.py": b"speed = 1\n"} | files).items():
            path = os.path.join(os.fsencode(folder), name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as file:
                file.write(content)

    message = {"schema": "hive.intake/v1", "robot_id": "rover-01", "not_provided": [], "by": "Tester", "inputs": [
        {"kind": "code", "repo": "https://example.org/made-up/r", "commit": "1" * 40, "path": "."}]}
    return pipeline.read(message, tmp_path, Path("betterleaks"), "rover-01", fetcher=fetch)


def test_a_name_that_is_no_text_is_counted_and_ends_nothing(tmp_path, monkeypatch):
    done = read(tmp_path, monkeypatch, {b"bad\xff.py": b"x = 1\n", b"dir\xfe/in.py": b"x = 2\n"})
    (gap,) = [one for one in done.facts["gaps"] if one["id"].endswith(".odd_names")]
    assert gap["text"].endswith("2, such as bad\\xff.py.") and gap["blocks"] == "nothing"
    assert not list((tmp_path / "clean").rglob("*in.py"))
    assert list(done.intake.taken[0].files) == ["own.py"]


def test_two_odd_names_and_two_texts_give_different_hashes(tmp_path, monkeypatch):
    hashes = [read(tmp_path / str(number), monkeypatch, files).intake.taken[0].content_hash for number, files in enumerate(
        [{}, {b"a\xff": b"1"}, {b"a\xfe": b"1"}, {b"a\xff": b"2"}, {b"a\\xff": b"1"}])]
    assert len(set(hashes)) == 5
