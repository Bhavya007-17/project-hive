"""The store: nothing bad gets in, nothing is lost or changed, and no state is skipped."""

import sqlite3
import subprocess
import sys

import pytest
from hive_common import pages
from hive_composer.service.store import (APPROVAL, FILE, INTAKE, PACKAGE, ROBOT, RUN, BadStep, Store, is_over)
from hive_composer.service.work import Order

from . import made

NEXT = {page: {state: pages.entry(name, state)["next"] for state in pages.values(name)}
        for page, name in ((RUN, "onboarding:run_state"), (ROBOT, "onboarding:robot_state"))}
# What a page asks for in some states, so that only the step is tested.
NEEDED = {"picking_setup": {"setups": list(made.SETUPS.setups)}, "calibrating": {"tests": []}, "approving": {"tests": []},
          "live": {"version": 1, "package_hash": "sha256:" + "0" * 64}}


@pytest.fixture
def store(tmp_path):
    opened = Store(tmp_path, made.Clock())
    yield opened
    opened.close()


def run(state, at=1_805_000_000, run_id="c1", robot_id="rover-01", **more):
    needed = NEEDED.get(state, {})
    return {"schema": RUN, "run_id": run_id, "robot_id": robot_id, "state": state, "changed_at": at} | needed | more


def robot(state, at=1_805_000_000, **more):
    needed = NEEDED.get(state, {}) if state == "live" else {}
    return {"schema": ROBOT, "robot_id": "rover-01", "state": state, "changed_at": at, "paused": []} | needed | more


def way(page, state):
    """A shortest allowed way from the first state to this one."""
    ways = [["intake" if page == RUN else "new"]]
    while ways[0][-1] != state:
        ways += [ways[0] + [after] for after in NEXT[page][ways[0][-1]] if after not in ways[0]]
        ways.pop(0)
    return ways[0]


@pytest.mark.parametrize(("page", "make"), [(RUN, run), (ROBOT, robot)])
def test_every_step_that_the_list_does_not_name_is_refused(tmp_path, page, make):
    tried = 0
    for before in NEXT[page]:
        for after in NEXT[page]:
            folder = tmp_path / f"{before}-{after}"
            folder.mkdir()
            store = Store(folder, made.Clock())
            for number, state in enumerate(way(page, before)):
                store.write(make(state, 1_805_000_000 + number))
            if after in NEXT[page][before]:
                store.write(make(after, 1_805_000_100))
                assert store.newest(page) == [make(after, 1_805_000_100)]
            else:
                with pytest.raises(BadStep):
                    store.write(make(after, 1_805_000_100))
                assert store.newest(page)[0]["state"] == before
            store.close()
            tried += 1
    assert tried == len(NEXT[page]) ** 2


@pytest.mark.parametrize(("page", "make", "first"), [(RUN, run, "intake"), (ROBOT, robot, "new")])
def test_a_new_thing_begins_at_the_beginning(store, page, make, first):
    for state in NEXT[page]:
        if state != first:
            with pytest.raises(BadStep, match="first state"):
                store.write(make(state))
    assert store.newest(page) == []


def test_a_state_can_get_more_words_but_not_another_time_or_robot(store):
    store.write(run("intake"), run("reading"))
    store.write(run("reading", says="Another robot is read first."))
    with pytest.raises(BadStep, match="time of its last change"):
        store.write(run("reading", 1_805_000_001))
    with pytest.raises(BadStep, match="is about rover-01"):
        store.write(run("failed", robot_id="mule-01"))
    assert store.last(RUN, "c1")["says"] == "Another robot is read first."


def test_a_run_that_is_over_stays_as_it_is(store):
    store.write(run("intake"), run("closed", says="Closed by Maya."))
    with pytest.raises(BadStep):
        store.write(run("closed", says="Something else."))
    assert is_over(store.last(RUN, "c1")) and not is_over(run("failed"))


def test_a_bad_message_takes_the_others_with_it(store):
    bad = robot("new") | {"state": "somewhere"}
    with pytest.raises(pages.BadMessage):
        store.write(run("intake"), bad)
    with pytest.raises(BadStep):
        store.write(run("intake"), robot("live"))
    assert store.newest(RUN) == store.newest(ROBOT) == []


def test_every_page_it_holds_is_checked(store):
    built = made.built(Order("c1", "rover-01", 1, made.intake()))
    good = [built.package, built.graph, built.plan, built.bundle, made.intake(), made.command("close"),
            made.decision("approve", built.bundle), run("intake"), robot("new"), made.example("robot_approval--final")]
    for message in good:
        with pytest.raises(pages.BadMessage):
            store.write(message | {"surprise": 1}, run_id="c1")
        store.write(message, run_id="c1")
        assert store.newest(message["schema"]) == [message]


def test_it_says_when_it_cannot_tell_what_a_message_is_about(store):
    with pytest.raises(BadStep, match="does not know"):
        store.write(made.intake())
    with pytest.raises(BadStep, match="does not know"):
        store.write(made.example("test_result--base-motion"), run_id="c1")


def test_no_line_is_ever_changed_or_deleted(store, tmp_path):
    store.write(run("intake"))
    other = sqlite3.connect(tmp_path / FILE)
    for order in ("UPDATE lines SET body = '{}'", "DELETE FROM lines"):
        with pytest.raises(sqlite3.IntegrityError, match="never"):
            other.execute(order)
    other.close()
    assert store.last(RUN, "c1") == run("intake")


def test_a_kill_in_the_middle_loses_nothing_that_was_written(tmp_path):
    """The program is ended without any cleaning up, once after a write and once inside of one."""
    program = f"""
import os, sys
sys.path.insert(0, {str(made.HERE.parents[1])!r})
from pathlib import Path
from hive_composer.service import store
run = {run("intake")!r}
kept = store.Store(Path({str(tmp_path)!r}))
kept.write(run)
follows = store._follows
def dies(message, before):
    if message["state"] == "failed":
        os._exit(9)
    follows(message, before)
store._follows = dies
kept.write(run | {{"state": "reading"}}, run | {{"state": "failed"}})
"""
    assert subprocess.run([sys.executable, "-c", program], timeout=60).returncode == 9
    store = Store(tmp_path)
    assert [message for _, message in store.lines(RUN)] == [run("intake")]
    store.write(run("reading"))
    store.close()


def test_a_state_that_no_longer_fits_its_page_stops_the_start(tmp_path):
    store = Store(tmp_path)
    store._db.execute("INSERT INTO lines(page, about, at, body) VALUES (?, 'c1', 1, '{\"schema\": \"x\"}')", (RUN,))
    store.close()
    with pytest.raises(pages.BadMessage):
        Store(tmp_path)


def test_numbers_count_on_and_are_never_used_twice(store):
    assert (store.next_run(), store.next_version("rover-01")) == ("c1", 1)
    store.write(run("intake", run_id="c9"), run("intake", run_id="c10"))
    store.write(made.built(Order("c9", "rover-01", 1, made.intake())).package)
    store.write(made.built(Order("c10", "rover-01", 12, made.intake())).package)
    assert (store.next_run(), store.next_version("rover-01"), store.next_version("mule-01")) == ("c11", 13, 1)


def test_the_approvals_are_all_kept_with_the_newest_last(store):
    first, second = made.example("robot_approval--final"), made.example("robot_approval--final") | {"run_id": "c8"}
    store.write(first)
    store.write(second)
    assert [message for _, message in store.lines(APPROVAL)] == [first, second]
    assert store.lines(APPROVAL, "mule-01") == store.lines(INTAKE) == []
    assert store.last(PACKAGE, "rover-01/1") is None
