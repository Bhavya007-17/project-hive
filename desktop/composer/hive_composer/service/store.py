"""What the Composer service knows, in one file that is only added to. The newest line about a thing is how it stands now.

A message is written only when it fits its page, and a run or a robot moves only to a state that the lists allow.
Lines that belong together are written together: after a crash all of them are there, or none.
"""

import contextlib
import sqlite3
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import rfc8785
from hive_common import pages

FILE = "composer.sqlite"
RUN, ROBOT, APPROVAL = "hive.onboarding_run/v1", "hive.robot_record/v1", "hive.robot_approval/v1"
PACKAGE, GRAPH, PLAN, BUNDLE = "hive.package/v1", "hive.expected_graph/v1", "hive.test_plan/v1", "hive.review_bundle/v1"
INTAKE, COMMAND, REVIEW = "hive.intake/v1", "hive.run_command/v1", "hive.review_decision/v1"
OF_A_RUN = (RUN, PLAN, BUNDLE, INTAKE, COMMAND, REVIEW)
OF_A_VERSION = (PACKAGE, GRAPH)
OF_A_ROBOT = (ROBOT, APPROVAL)
FIRST = {RUN: "intake", ROBOT: "new"}
STATES = {RUN: "onboarding:run_state", ROBOT: "onboarding:robot_state"}
ID = {RUN: "run_id", ROBOT: "robot_id"}

_TABLE = """
CREATE TABLE IF NOT EXISTS lines(seq INTEGER PRIMARY KEY, page TEXT NOT NULL, about TEXT NOT NULL, at REAL NOT NULL,
                                 body TEXT NOT NULL) STRICT;
CREATE INDEX IF NOT EXISTS lines_about ON lines(page, about, seq);
CREATE TRIGGER IF NOT EXISTS never_changed BEFORE UPDATE ON lines BEGIN SELECT RAISE(ABORT, 'a line never changes'); END;
CREATE TRIGGER IF NOT EXISTS never_deleted BEFORE DELETE ON lines BEGIN SELECT RAISE(ABORT, 'a line is never deleted'); END;
"""
_NEWEST = "SELECT body FROM lines WHERE seq IN (SELECT MAX(seq) FROM lines WHERE page = ? GROUP BY about) ORDER BY seq"


class BadStep(ValueError):
    """The message fits its page, but it does not follow what the store holds. It was not written."""


class Store:
    """Any thread may call it. Nobody waits while a large message is checked."""

    def __init__(self, folder: Path, now: Callable[[], float] = time.time) -> None:
        """Opens <folder>/composer.sqlite or makes it. ValueError when a state in it does not fit its page any more."""
        self._now, self._lock = now, threading.Lock()
        # No open transaction except in write(); a file that another program locks may not hold up the service for long.
        self._db = sqlite3.connect(folder / FILE, timeout=1.0, isolation_level=None, check_same_thread=False)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=FULL")  # in WAL mode NORMAL may lose the last commits when the power fails
        self._db.executescript(_TABLE)
        for page in (RUN, ROBOT, APPROVAL):
            for message in self.newest(page):
                pages.check(message, page)

    def close(self) -> None:
        self._db.close()

    def write(self, *messages: dict, run_id: str = "") -> None:
        """Returns when all of them are on the disk. pages.BadMessage or BadStep when one is refused, and then none is written.

        `run_id` is for the messages of a person that do not name their run: an intake, a command, a review."""
        lines = [(message, _about(pages.check(message), run_id), rfc8785.dumps(message).decode()) for message in messages]
        with self._lock, self._together():
            for message, about, body in lines:
                if message["schema"] in STATES:
                    _follows(message, self._last(message["schema"], about))
                self._db.execute("INSERT INTO lines(page, about, at, body) VALUES (?, ?, ?, ?)",
                                 (message["schema"], about, self._now(), body))

    def last(self, page: str, about: str) -> dict | None:
        """The newest line about one thing: a run id, a robot id, or for a package and its graph "rover-01/2"."""
        with self._lock:
            return self._last(page, about)

    def text(self, page: str, about: str) -> str | None:
        """The same as it stands on the disk."""
        with self._lock:
            return self._text(page, about)

    def newest(self, page: str) -> list[dict]:
        """The newest line about each thing, the one that changed last at the end."""
        with self._lock:
            return [pages.read(body) for (body,) in self._db.execute(_NEWEST, (page,))]

    def lines(self, page: str, about: str | None = None) -> list[tuple[float, dict]]:
        """Every line of a page with the time it was written, oldest first."""
        with self._lock:
            found = self._db.execute("SELECT at, body FROM lines WHERE page = ? AND about = COALESCE(?, about) ORDER BY seq",
                                     (page, about)).fetchall()
        return [(at, pages.read(body)) for at, body in found]

    def next_run(self) -> str:
        return f"c{max((int(run['run_id'][1:]) for run in self.newest(RUN)), default=0) + 1}"

    def next_version(self, robot_id: str) -> int:
        """One higher than every version of this robot, also than one that nobody approved."""
        with self._lock:
            found = self._db.execute("SELECT DISTINCT about FROM lines WHERE page = ?", (PACKAGE,)).fetchall()
        names = [about.split("/") for (about,) in found]
        return max((int(version) for robot, version in names if robot == robot_id), default=0) + 1

    @contextlib.contextmanager
    def _together(self) -> Iterator[None]:
        self._db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self._db.execute("COMMIT")
        except BaseException:
            if self._db.in_transaction:
                self._db.execute("ROLLBACK")
            raise

    def _text(self, page: str, about: str) -> str | None:
        found = self._db.execute("SELECT body FROM lines WHERE page = ? AND about = ? ORDER BY seq DESC LIMIT 1",
                                 (page, about)).fetchone()
        return found[0] if found else None

    def _last(self, page: str, about: str) -> dict | None:
        body = self._text(page, about)
        return None if body is None else pages.read(body)


def of_version(robot_id: str, version: int) -> str:
    return f"{robot_id}/{version}"


def is_over(run: dict) -> bool:
    return not pages.entry(STATES[RUN], run["state"])["next"]


def _about(message: dict, run_id: str) -> str:
    page = message["schema"]
    if page in OF_A_VERSION:
        return of_version(message["robot_id"], message["version"])
    if page in OF_A_ROBOT:
        return message["robot_id"]
    if page in OF_A_RUN and (named := message.get("run_id", run_id)):
        return named
    raise BadStep(f"The store does not know what this {page} is about.")


def _follows(message: dict, before: dict | None) -> None:
    """Whether a run or a robot may stand like this after it stood like `before`."""
    page, state = message["schema"], message["state"]
    name = message[ID[page]]
    if before is None:
        if state != FIRST[page]:
            raise BadStep(f"{name} is new, so its first state is {FIRST[page]}, not {state}.")
        return
    if before["robot_id"] != message["robot_id"]:
        raise BadStep(f"{name} is about {before['robot_id']}, not about {message['robot_id']}.")
    after = pages.entry(STATES[page], before["state"])["next"]
    if state == before["state"] and after:
        if message["changed_at"] != before["changed_at"]:
            raise BadStep(f"{name} is still {state}, so the time of its last change stays.")
    elif state not in after:
        raise BadStep(f"{name} is {before['state']}. From there it does not go to {state}.")
