"""The review list, and the approve command: it refuses without a terminal. Every approval here is made-up test data."""

import io
import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from hive_composer import library
from hive_composer.library import HERE, review

SHAPES = Path(__file__).parent / "shapes"


@pytest.fixture
def made_up(tmp_path):
    (tmp_path / "bricks").mkdir()
    (tmp_path / "modules").mkdir()
    brick = json.loads((SHAPES / "brick.json").read_text(encoding="utf-8")) | {"modules": []}
    role = json.loads((SHAPES / "role.json").read_text(encoding="utf-8")) | {"needs": []}
    (tmp_path / "roles.yaml").write_text(yaml.safe_dump([role]), encoding="utf-8")
    second = brick | {"id": "base.second"}
    (tmp_path / "bricks" / "a.yaml").write_text("# Drafts.\n" + yaml.safe_dump([brick, second]), encoding="utf-8")
    return tmp_path


def test_the_command_refuses_a_program(tmp_path):
    before = {p.name: p.read_bytes() for p in HERE.rglob("*.yaml")}
    done = subprocess.run(
        [sys.executable, "-m", "hive_composer.library.review", "approve"],
        input="somebody\ny\ny\n",
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert done.returncode == 2 and "needs a real terminal" in done.stderr
    assert {p.name: p.read_bytes() for p in HERE.rglob("*.yaml")} == before


@pytest.mark.parametrize("stdin, stdout", [(False, True), (True, False), (False, False)])
def test_both_ends_have_to_be_a_terminal(stdin, stdout):
    class Stream(io.StringIO):
        def __init__(self, tty):
            super().__init__()
            self.tty = tty

        def isatty(self):
            return self.tty

    with pytest.raises(review.NotAPerson):
        review.require_terminal(Stream(stdin), Stream(stdout))


def answers(*given):
    left = list(given)
    return lambda question: left.pop(0)


def test_only_yes_approves_and_stop_keeps_what_was_answered(made_up, tmp_path):
    said = []
    ask = answers("made-up tester", "y", "q")
    assert review.approve(made_up, ask, said.append, work=tmp_path / "no-clones", now=lambda: 1.0) == 1
    assert list(library.load(folder=made_up).bricks) == ["base.twist_from_own_driver"]
    assert (made_up / "bricks" / "a.yaml").read_text(encoding="utf-8").startswith("# Drafts.\n")
    assert review.approve(made_up, answers("made-up tester", "n"), said.append, work=tmp_path, now=lambda: 2.0) == 0
    assert len(library.load(folder=made_up).bricks) == 1


def test_no_name_no_approval(made_up):
    with pytest.raises(review.NotAPerson):
        review.approve(made_up, answers("  "), print)


def test_the_list_is_grouped_by_role_and_counts_what_waits(made_up, tmp_path):
    listed = review.review_list(made_up, work=tmp_path)
    assert "2 of 2 bricks and 0 of 0 modules wait" in listed
    assert "ROLE base.velocity_command" in listed and "base.cpp:20" in listed
