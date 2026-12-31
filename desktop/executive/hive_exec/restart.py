"""After a start of the Executive: opens the unfinished mission again, if there is one."""

import logging
from pathlib import Path

from hive_common import pages

from . import fold, intake, log, poses
from .ctx import Ctx
from .ending import ENDED_BY
from .rules import ENVELOPE_NAME
from .suspend import cancel_note
from .types import MissionView

_program = logging.getLogger(__name__)  # `log` is the module of the mission logs in this file

BUDGETS = ("M-budget-look-again", "M-budget-look-repeat", "M-budget-reorder")


async def load(ctx: Ctx, missions_dir: Path) -> bool:
    """True when an unfinished mission was opened. It is suspended then, and nothing moves before Resume; or it goes on ending,
    and then only a drone in the air still comes down.

    Without one, ctx.state holds the newest ended mission, so that the app still shows how it ended.
    """
    folder = log.unfinished(missions_dir)
    if folder is None:
        if (ended := log.list_missions(missions_dir)) and (read := _read(ctx, missions_dir / ended[0]["mission_id"])):
            ctx.state = read[1]
        return False
    if (read := _read(ctx, folder)) is None:
        return False
    rows, ctx.state = read
    ctx.mem.map_session = _map_session(rows)
    _remember(ctx, rows)
    poses.remember(ctx)
    ctx.open_log(ctx.state.mission_id, str(folder))
    ctx.write("executive_started", "The Executive started again and read the mission from its log.")
    if ctx.state.state not in ("suspended", "ending"):
        ctx.write("suspended", "The Executive restarted. The mission is suspended.", cause="executive_restart")
    return True


def _read(ctx: Ctx, folder: Path) -> tuple[list[dict], MissionView] | None:
    """The rows of a log and the state that they give. None for a damaged log: the start goes on without its mission."""
    try:
        mission_log = log.MissionLog.open(folder)
        try:
            rows = mission_log.rows()
        finally:
            mission_log.close()
        for number, row in enumerate(rows, 1):
            if pages.check(row, "hive.log_event/v1")["seq"] != number:
                raise ValueError(f"row {number} is missing")
        return rows, _rebuilt(ctx, rows)
    except Exception as error:  # a damaged row can break the fold in any way
        _program.error("The mission log %s is damaged, so its mission is not opened again: %r", folder / log.FILE, error)
        return None


def _rebuilt(ctx: Ctx, rows: list[dict]) -> MissionView:
    return fold.rebuild(rows, {margin: int(ctx.margins.number(margin)) for margin in BUDGETS})


def _remember(ctx: Ctx, rows: list[dict]) -> None:
    """Fills the notes that other modules keep in memory with what the rows say. The newest row counts."""
    notes = ctx.mem.replies
    for row in rows:
        page = row.get("message", {})
        match row["event"]:
            case "question_asked":
                notes[intake.asked_note(page["question_id"])] = page["words"]
            case "plan_proposed":
                notes[intake.NEWEST_PLAN] = page
            case "plan_approved" | "replan_approved" if page["decision"] == "approve" and page["operator_name"] != ENVELOPE_NAME:
                notes[intake.APPROVER] = page["operator_name"]
            case "cancel_intent":
                notes[cancel_note(page["attempt_id"])] = page
            case "ending" if "operator_name" in row:
                ctx.mem.end_points[ENDED_BY] = {"name": row["operator_name"]}


def _map_session(rows: list[dict]) -> str | None:
    """The map that the newest goal with a place was made for. The answer of open_mission is gone after a restart."""
    for row in reversed(rows):
        if row["event"] == "dispatch_intent" and "pose_goal" in row["message"]:
            return row["message"]["pose_goal"]["pose"]["map_session"]
    return None
