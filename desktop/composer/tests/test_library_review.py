"""The review list, and the approve command: it refuses without a terminal. Every approval here is made-up test data."""

import copy
import io
import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from hive_composer import library, shapes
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


def test_named_drafts_are_the_only_ones_asked_about(made_up, tmp_path):
    named = list(library.load(drafts=True, folder=made_up).bricks)[1]
    said = []
    assert review.approve(made_up, answers("made-up tester", "y"), said.append, work=tmp_path, only=[named]) == 1
    assert list(library.load(folder=made_up).bricks) == [named] and named in said[0]
    with pytest.raises(review.NotAPerson, match="no.such.brick"):  # a slip of the pen is said before the first question
        review.approve(made_up, answers("made-up tester"), said.append, work=tmp_path, only=[named, "no.such.brick"])


def test_a_draft_that_changed_after_somebody_checked_it_is_refused(made_up, tmp_path):
    name, brick = next(iter(library.load(drafts=True, folder=made_up).bricks.items()))
    sign = shapes.content_hash(brick).removeprefix("sha256:")[:8]
    with pytest.raises(review.NotAPerson, match="changed since somebody checked it: " + name):
        review.approve(made_up, answers(), print, work=tmp_path, only=[f"{name}@00000000"])
    with pytest.raises(review.NotAPerson, match="changed"):  # a part of the sign is no sign
        review.approve(made_up, answers(), print, work=tmp_path, only=[f"{name}@{sign[:3]}"])
    ask = answers("made-up tester", "y")
    for twice in ([f"{name}@00000000", f"{name}@{sign}"], [f"{name}@{sign}", f"{name}@00000000"]):
        with pytest.raises(review.NotAPerson, match="changed"):
            review.approve(made_up, answers("made-up tester", "y"), lambda text: None, work=tmp_path, only=twice)
    assert review.approve(made_up, ask, lambda text: None, work=tmp_path, only=[f"{name}@{sign}"]) == 1


def test_a_draft_that_changes_while_the_command_waits_is_not_shown(made_up, tmp_path):
    name, brick = next(iter(library.load(drafts=True, folder=made_up).bricks.items()))
    sign, file, said = shapes.content_hash(brick).removeprefix("sha256:")[:8], made_up / "bricks" / "a.yaml", []
    later = [thing | {"what": "Something else."} for thing in yaml.safe_load(file.read_text(encoding="utf-8"))]

    def ask(question):
        file.write_text(yaml.safe_dump(later), encoding="utf-8")
        return "made-up tester"

    with pytest.raises(review.NotAPerson, match="changed"):
        review.approve(made_up, ask, said.append, work=tmp_path, only=[f"{name}@{sign}"])
    assert not said and yaml.safe_load(file.read_text(encoding="utf-8")) == later


def test_no_name_no_approval(made_up):
    with pytest.raises(review.NotAPerson):
        review.approve(made_up, answers("  "), print)


def test_the_list_is_grouped_by_role_and_counts_what_waits(made_up, tmp_path):
    listed = review.review_list(made_up, work=tmp_path)
    assert "2 of 2 bricks and 0 of 0 modules wait" in listed
    assert "ROLE base.velocity_command" in listed and "base.cpp:20" in listed


def leaves(value, path=()):
    if isinstance(value, dict | list) and value:
        for key, part in value.items() if isinstance(value, dict) else enumerate(value):
            yield from leaves(part, (*path, key))
    else:
        yield path, value


def other(value):
    if isinstance(value, bool):
        return not value
    if isinstance(value, int | float):
        return value + 1
    return f"{value}_changed" if isinstance(value, str) else "changed"


def test_every_value_that_the_hash_covers_is_shown(tmp_path):
    everything = library.load(drafts=True)
    for thing in [*everything.bricks.values(), *everything.modules.values()]:
        shown = review.everything_hashed(thing, tmp_path)
        for path, value in leaves({key: part for key, part in thing.items() if key != "approved"}):
            changed = copy.deepcopy(thing)
            at = changed
            for key in path[:-1]:
                at = at[key]
            at[path[-1]] = other(value)
            if "lines" not in path:  # another line number shows another line
                assert review.everything_hashed(changed, tmp_path) != shown, (thing["id"], path)


def test_an_edit_by_somebody_else_is_not_overwritten(made_up, tmp_path):
    path = made_up / "bricks" / "a.yaml"

    def ask(question):
        if question.startswith("Approve"):
            path.write_text(path.read_text(encoding="utf-8") + "# edited meanwhile\n", encoding="utf-8")
            return "y"
        return "made-up tester"

    with pytest.raises(review.NotAPerson, match="changed"):
        review.approve(made_up, ask, lambda text: None, work=tmp_path)
    assert path.read_text(encoding="utf-8").endswith("# edited meanwhile\n")


def test_the_prompt_asks_for_the_first_name_only(made_up, tmp_path):
    asked = []
    review.approve(made_up, lambda question: asked.append(question) or "q", lambda text: None, work=tmp_path)
    assert "first name" in asked[0]
