"""The mission log: one SQLite file for each mission, one row for each thing that happened. Rows are only ever added."""

import json
import logging
import sqlite3
from pathlib import Path

from hive_common import pages

from . import view

_program = logging.getLogger(__name__)  # `log` is a mission log in this file

FILE = "mission.sqlite"

_TABLE = """
CREATE TABLE IF NOT EXISTS rows(seq INTEGER PRIMARY KEY, at REAL NOT NULL, event TEXT NOT NULL, body TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS rows_no_update BEFORE UPDATE ON rows BEGIN SELECT RAISE(ABORT, 'The mission log is only added to.'); END;
CREATE TRIGGER IF NOT EXISTS rows_no_delete BEFORE DELETE ON rows BEGIN SELECT RAISE(ABORT, 'The mission log is only added to.'); END;
"""


class MissionLog:
    def __init__(self, folder: Path, db: sqlite3.Connection) -> None:
        self.folder = folder
        self._db = db

    @classmethod
    def create(cls, folder: Path, mission_id: str) -> "MissionLog":
        """Makes <folder>/mission.sqlite, or opens it when the same mission already has one."""
        log = cls(folder, _connect(folder / FILE))
        log._db.executescript(_TABLE)
        first = log.rows()[:1]
        if first and first[0]["mission_id"] != mission_id:
            log.close()
            raise ValueError(f"{folder / FILE} is the log of {first[0]['mission_id']}, not of {mission_id}.")
        return log

    @classmethod
    def open(cls, folder: Path) -> "MissionLog":
        if not (folder / FILE).is_file():
            raise FileNotFoundError(f"There is no mission log at {folder / FILE}.")
        return cls(folder, _connect(folder / FILE))

    def append(self, row: dict) -> None:
        """Checks the row and returns only when it is on the disk."""
        pages.check(row, "hive.log_event/v1")
        if row["seq"] != self.last_seq() + 1:
            raise ValueError(f"Row {row['seq']} does not follow row {self.last_seq()} of the mission log.")
        body = json.dumps(row, ensure_ascii=False, separators=(",", ":"))
        self._db.execute("INSERT INTO rows(seq, at, event, body) VALUES (?, ?, ?, ?)", (row["seq"], row["at"], row["event"], body))

    def rows(self, after: int = 0) -> list[dict]:
        return [json.loads(body) for (body,) in self._db.execute("SELECT body FROM rows WHERE seq > ? ORDER BY seq", (after,))]

    def last_seq(self) -> int:
        return self._db.execute("SELECT COALESCE(MAX(seq), 0) FROM rows").fetchone()[0]

    def close(self) -> None:
        self._db.close()


def _connect(file: Path) -> sqlite3.Connection:
    # No open transaction: each INSERT commits by itself. A file that another program locks may not hold up the Executive for long.
    db = sqlite3.connect(file, timeout=1.0, isolation_level=None)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA synchronous=FULL")  # in WAL mode NORMAL may lose the last commits when the power fails
    return db


def _folders(missions_dir: Path) -> list[Path]:
    """The folders with a mission log, newest mission first."""
    found = [p for p in missions_dir.glob("m*") if p.name[1:].isdigit() and (p / FILE).is_file()]
    return sorted(found, key=lambda p: int(p.name[1:]), reverse=True)


def _read(folder: Path, sql: str) -> list[dict] | None:
    """The bodies that `sql` finds; None when the file cannot be read, so that one bad file does not hide the others."""
    try:
        log = MissionLog.open(folder)
        try:
            return [pages.check(json.loads(body), "hive.log_event/v1") for (body,) in log._db.execute(sql)]
        finally:
            log.close()
    except (sqlite3.Error, ValueError):
        return None


def list_missions(missions_dir: Path) -> list[dict]:
    """hive.mission_summary/v1 of each mission, newest first. A file that cannot be read is left out."""
    ends = "SELECT body FROM rows WHERE event IN ('mission_created', 'ended') ORDER BY seq"
    return [view.summary(rows) for folder in _folders(missions_dir)
            if (rows := _read(folder, ends)) and rows[0]["event"] == "mission_created"]


def unfinished(missions_dir: Path) -> Path | None:
    """The folder of the newest mission, if it has no row "ended". A log without any row belongs to no mission yet.

    A mission begins only after the one before it is over, so an older log without that row only lost its last rows.
    A file that cannot be read is named in the program's log: it may be the mission that a person waits for.
    """
    for folder in _folders(missions_dir):
        rows = _read(folder, "SELECT body FROM rows ORDER BY seq DESC LIMIT 1")
        if rows is None:
            _program.error("The mission log %s cannot be read. If its mission was open, it is not opened again.", folder / FILE)
        elif rows:
            return None if rows[0]["event"] == "ended" else folder
    return None
