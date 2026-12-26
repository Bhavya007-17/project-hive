"""The log file: rows are on the disk when append returns, and nobody can change them."""

import sqlite3
import time

import pytest
from hive_common import pages
from .test_fold import script_rows

from hive_exec.log import MissionLog, list_missions, unfinished
from hive_exec.testing import build

POINTS = build.example("executive", "log_event--ended")["points"]


def created(mission_id="m12"):
    request = {"schema": "hive.mission_request/v1", "request_id": "req-1", "words": f"Goal of {mission_id}.", "operator_name": "Sam"}
    return build.row(1, "mission_created", mission_id=mission_id, message=request)


def make(folder, mission_id, *, ended):
    path = folder / mission_id
    path.mkdir()
    log = MissionLog.create(path, mission_id)
    log.append(created(mission_id))
    if ended:
        log.append(build.row(2, "ended", mission_id=mission_id, end_reason="done", points=POINTS))
    log.close()


@pytest.fixture
def log(tmp_path):
    made = MissionLog.create(tmp_path, "m12")
    yield made
    made.close()


def test_a_row_is_on_the_disk_when_append_returns(log, tmp_path):
    log.append(created())
    other = sqlite3.connect(tmp_path / "mission.sqlite")
    assert other.execute("SELECT seq, event FROM rows").fetchall() == [(1, "mission_created")]
    other.close()
    assert log._db.execute("PRAGMA synchronous").fetchone() == (2,)  # 2 is FULL
    assert log._db.execute("PRAGMA journal_mode").fetchone() == ("wal",)


@pytest.mark.parametrize("sql", ["UPDATE rows SET event = 'ended'", "DELETE FROM rows"])
def test_rows_cannot_be_changed(log, sql):
    log.append(created())
    with pytest.raises(sqlite3.DatabaseError, match="only added to"):
        log._db.execute(sql)
    assert log.rows() == [created()]


def test_the_numbers_have_no_gap(log):
    for wrong in (0, 2):
        with pytest.raises((ValueError, pages.BadMessage)):
            log.append(created() | {"seq": wrong})
    log.append(created())
    for wrong in (1, 3):
        with pytest.raises(ValueError, match="does not follow row 1"):
            log.append(build.row(wrong, "executive_started"))
    assert log.last_seq() == 1


def test_a_row_that_breaks_the_page_is_refused(log):
    with pytest.raises(pages.BadMessage):
        log.append(build.row(1, "suspended"))
    assert log.last_seq() == 0


def test_the_whole_mission_comes_back_equal(log, tmp_path):
    rows, _ = script_rows()
    for row in rows:
        log.append(row)
    log.close()
    again = MissionLog.open(tmp_path)
    assert again.rows() == rows
    assert [r["seq"] for r in again.rows(after=115)] == [116, 117]
    assert again.last_seq() == 117
    again.close()


def test_open_needs_a_file_and_create_goes_on_with_one(log, tmp_path):
    with pytest.raises(FileNotFoundError):
        MissionLog.open(tmp_path / "m13")
    assert not (tmp_path / "m13").exists()
    log.append(created())
    again = MissionLog.create(tmp_path, "m12")
    again.append(build.row(2, "executive_started"))
    assert log.last_seq() == 2
    again.close()
    with pytest.raises(ValueError, match="is the log of m12, not of m13"):
        MissionLog.create(tmp_path, "m13")


def test_list_missions_newest_first(tmp_path):
    for mission_id in ("m2", "m10", "m9"):
        make(tmp_path, mission_id, ended=mission_id != "m10")
    (tmp_path / "m11").mkdir()  # a folder without a log
    (tmp_path / "m3").mkdir()
    (tmp_path / "m3" / "mission.sqlite").write_bytes(b"this is no database, only a broken file" * 40)
    found = list_missions(tmp_path)
    assert [page["mission_id"] for page in found] == ["m10", "m9", "m2"]
    assert "ended_at" not in found[0]
    assert (found[1]["words"], found[1]["end_reason"]) == ("Goal of m9.", "done")
    for page in found:
        pages.check(page, "hive.mission_summary/v1")
    assert list_missions(tmp_path / "nothing") == []


def test_a_newest_log_that_cannot_be_read_is_named_in_the_log_of_the_program(tmp_path, caplog):
    make(tmp_path, "m1", ended=False)
    assert unfinished(tmp_path) == tmp_path / "m1" and caplog.records == []
    (tmp_path / "m2").mkdir()
    (tmp_path / "m2" / "mission.sqlite").write_bytes(b"this is no database, only a broken file" * 40)
    assert unfinished(tmp_path) == tmp_path / "m1"
    [said] = caplog.records
    assert said.levelname == "ERROR" and str(tmp_path / "m2" / "mission.sqlite") in said.getMessage()


def test_unfinished(tmp_path):
    assert unfinished(tmp_path) is None
    make(tmp_path, "m1", ended=True)
    assert unfinished(tmp_path) is None
    make(tmp_path, "m2", ended=False)
    (tmp_path / "m4").mkdir()
    MissionLog.create(tmp_path / "m4", "m4").close()  # the program stopped before the first row
    assert unfinished(tmp_path) == tmp_path / "m2"
    make(tmp_path, "m3", ended=True)  # it began after m2 was over, so only the row "ended" of m2 is missing on the disk
    assert unfinished(tmp_path) is None


def test_a_file_that_another_program_locks_holds_the_executive_only_for_a_moment(log, tmp_path):
    """The right to move ends after 3 s without a new end, and nothing else runs while the file waits."""
    other = sqlite3.connect(tmp_path / "mission.sqlite", isolation_level=None)
    other.execute("BEGIN IMMEDIATE")
    began = time.monotonic()
    with pytest.raises(sqlite3.OperationalError, match="locked"):
        log.append(created())
    assert time.monotonic() - began < 2.0
    other.close()
