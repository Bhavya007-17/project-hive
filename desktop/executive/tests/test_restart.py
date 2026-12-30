"""A restart of the Executive in the middle of a mission, on real log files."""

import asyncio
import copy
import sqlite3

import pytest
from .test_fold import BUDGETS, script_rows

from hive_exec import ending, fold, intake, restart, suspend
from hive_exec.log import FILE, MissionLog, unfinished
from hive_exec.testing import build


def save(missions_dir, rows, mission_id="m12"):
    (missions_dir / mission_id).mkdir()
    log = MissionLog.create(missions_dir / mission_id, mission_id)
    for row in rows:
        log.append(row | {"mission_id": mission_id})
    log.close()


@pytest.fixture
def started(tmp_path):
    """Starts an Executive on the logs in tmp_path. Its rows go to the file, as in the engine."""
    logs = []

    def start():
        ctx = build.make_ctx(state=fold.start(BUDGETS))
        ctx.open_log = lambda mission_id, folder: logs.append(MissionLog.create(tmp_path / mission_id, mission_id))
        fold_only = ctx.write

        def write(event, words, **fields):
            row = fold_only(event, words, **fields)
            logs[-1].append(row)
            return row

        ctx.write = write
        return ctx, asyncio.run(restart.load(ctx, tmp_path))

    yield start
    for log in logs:
        log.close()


def rows_until(event, count, name="good"):
    """The rows of the script up to the `count`-th row of a kind."""
    rows, _ = script_rows(name)
    places = [i for i, row in enumerate(rows) if row["event"] == event]
    return rows[: places[count - 1] + 1]


def test_an_unfinished_mission_is_suspended(tmp_path, started):
    rows = rows_until("grant", 8)  # t13: the mule may drive to the rover
    save(tmp_path, rows)
    before = fold.rebuild(rows, BUDGETS)
    assert before.live_attempt()
    ctx, opened = started()
    assert opened
    assert [row["event"] for row in ctx.rows] == ["executive_started", "suspended"]
    assert ctx.rows[1]["cause"] == "executive_restart"
    assert [row["seq"] for row in ctx.rows] == [len(rows) + 1, len(rows) + 2]
    state = ctx.state
    assert (state.state, state.suspend_cause, state.mission_epoch) == ("suspended", "executive_restart", before.mission_epoch + 1)
    assert state.attempts[before.live_attempt().attempt_id].state == "unknown"
    assert state.held("motion")  # the rights stay held until the agent's heartbeat no longer lists them
    assert not {"running", "waiting"} & {rec.state for rec in state.tasks.values()}
    log = MissionLog.open(tmp_path / "m12")
    assert fold.rebuild(log.rows(), BUDGETS) == state
    log.close()


def test_the_map_session_comes_from_the_newest_goal_with_a_place(tmp_path, started):
    rows = copy.deepcopy(rows_until("dispatch_intent", 6))
    places = [row["message"]["pose_goal"]["pose"] for row in rows if "pose_goal" in row.get("message", {})]
    assert len(places) > 1
    places[-1]["map_session"] = "m12.s2"  # the map was made again in between
    save(tmp_path, rows)
    ctx, _ = started()
    assert ctx.mem.map_session == "m12.s2"


def test_the_open_ways_are_known_again(tmp_path, started):
    """The next way of the mule must replace the one that the stop of the Executive left open."""
    save(tmp_path, rows_until("dispatch_intent", 10))  # t16: the mule drives home
    ctx, _ = started()
    assert {task_id: plan["plan_id"] for task_id, plan in ctx.mem.claims.items()} == {"t16": "m12.r1.t16.a1-path"}
    assert ctx.mem.claims["t16"]["robot_id"] == "mule-01"
    assert not [note for note in ctx.mem.replies if note.startswith("handoff_spot")]  # it left the spot with this drive


def test_the_spot_beside_the_rover_is_known_again(tmp_path, started):
    save(tmp_path, rows_until("dispatch_intent", 8))  # t14: the mule stands beside the rover, and t13 is done
    ctx, _ = started()
    assert ctx.mem.claims == {}
    spot = ctx.mem.replies["handoff_spot:mule-01"]
    assert (spot["plan_id"], spot["kind"]) == ("m12.r1.t13.a1-handoff_spot", "handoff_spot")
    assert (spot["poses"][0]["x_m"], spot["poses"][0]["y_m"]) == (1.92, -0.06)  # as in line 205 of mission.jsonl


def test_without_a_goal_the_map_session_is_unknown(tmp_path, started):
    save(tmp_path, script_rows()[0][:3])
    ctx, opened = started()
    assert (opened, ctx.mem.map_session, ctx.state.state) == (True, None, "suspended")


def test_the_names_and_words_of_the_log_are_known_again(tmp_path, started):
    rows = rows_until("plan_approved", 1)
    save(tmp_path, rows)
    approval = rows[-1]["message"]
    plan = next(row["message"] for row in rows if row["event"] == "plan_proposed")
    ctx, _ = started()
    assert ctx.mem.replies[intake.APPROVER] == approval["operator_name"]
    assert ctx.mem.replies[intake.NEWEST_PLAN] == plan  # the next plan gets the number above


def test_an_open_question_keeps_its_words(tmp_path, started):
    """The planner reads its own question with the answer of the lead."""
    question = build.example("executive", "question--which-box")
    rows = rows_until("mission_created", 1)
    rows.append(build.row(len(rows) + 1, "question_asked", message=question))
    save(tmp_path, rows)
    ctx, _ = started()
    assert ctx.mem.replies[intake.asked_note(question["question_id"])] == question["words"]


def test_a_plan_that_was_shown_and_not_approved_keeps_its_number(tmp_path, started):
    rows = rows_until("plan_proposed", 1)
    save(tmp_path, rows)
    ctx, _ = started()
    assert ctx.state.plan is None and ctx.mem.replies[intake.NEWEST_PLAN]["plan_version"] == 1


def test_a_cancel_keeps_its_id(tmp_path, started):
    """An agent that gets the cancel twice takes it once."""
    rows = rows_until("dispatch_intent", 1)
    attempt_id = rows[-1]["message"]["attempt_id"]
    page = {"schema": "hive.cancel/v1", "cancel_id": "can-7", "attempt_id": attempt_id, "words": "The mission is held."}
    rows.append(build.row(len(rows) + 1, "cancel_intent", message=page, attempt_id=attempt_id))
    save(tmp_path, rows)
    ctx, _ = started()
    assert suspend.cancel_page(ctx, attempt_id, "The mission ends.") == page


def test_who_pressed_end_stands_in_the_report_after_a_restart(tmp_path, started):
    rows = rows_until("dispatch_intent", 1)
    rows.append(build.row(len(rows) + 1, "ending", end_reason="ended_by_lead", operator_name="Sam"))
    save(tmp_path, rows)
    ctx, _ = started()
    assert ctx.mem.end_points[ending.ENDED_BY] == {"name": "Sam"}


def test_a_suspended_mission_gets_no_second_suspension(tmp_path, started):
    rows = rows_until("suspended", 1, "stop-all")
    save(tmp_path, rows)
    ctx, opened = started()
    assert opened
    assert [row["event"] for row in ctx.rows] == ["executive_started"]
    assert (ctx.state.state, ctx.state.suspend_cause, ctx.state.mission_epoch) == ("suspended", "stop_all", 2)
    assert ctx.state.live_attempt().state == "unknown"


def test_an_ending_mission_goes_on_ending(tmp_path, started):
    save(tmp_path, rows_until("ending", 1, "box-not-on-deck"))
    ctx, opened = started()
    assert opened
    assert [row["event"] for row in ctx.rows] == ["executive_started"]
    assert (ctx.state.state, ctx.state.ending_reason) == ("ending", "ended_by_lead")
    assert unfinished(tmp_path) == tmp_path / "m12"


def test_without_an_unfinished_mission_the_newest_ended_one_is_shown(tmp_path, started):
    save(tmp_path, script_rows("nothing-red")[0], "m9")
    save(tmp_path, script_rows()[0], "m12")
    ctx, opened = started()
    assert (opened, ctx.rows) == (False, [])
    assert (ctx.state.mission_id, ctx.state.state, ctx.state.end["reason"]) == ("m12", "ended", "done")


def cut_out(row):
    return lambda db: (db.execute("DROP TRIGGER rows_no_delete"), db.execute("DELETE FROM rows WHERE seq = ?", (row,)))


def another_text(row, body):
    return lambda db: (db.execute("DROP TRIGGER rows_no_update"), db.execute("UPDATE rows SET body = ? WHERE seq = ?", (body, row)))


def last_text(body):
    return lambda db: another_text(db.execute("SELECT MAX(seq) FROM rows").fetchone()[0], body)(db)


@pytest.mark.parametrize("damage", [
    cut_out(5), another_text(1, "[]"), another_text(2, "{"), another_text(3, '{"event": "plan_proposed"}'), another_text(4, "[]"),
    last_text("{"), last_text("[]"), last_text("{}")])
@pytest.mark.parametrize("open_mission", [True, False])
def test_a_damaged_log_is_named_and_does_not_stop_the_start(tmp_path, started, caplog, damage, open_mission):
    save(tmp_path, rows_until("grant", 1) if open_mission else script_rows("good")[0])
    db = sqlite3.connect(tmp_path / "m12" / FILE, isolation_level=None)
    damage(db)
    db.close()
    ctx, opened = started()
    assert not opened and ctx.rows == [] and ctx.state.state is None
    if open_mission:
        assert {r.levelname for r in caplog.records} == {"ERROR"} and str(tmp_path / "m12" / FILE) in caplog.text


def test_the_first_start_has_no_mission(tmp_path, started):
    ctx, opened = started()
    assert (opened, ctx.state) == (False, fold.start(BUDGETS))
