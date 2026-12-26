"""The good mission of the shared script, played through the real engine and the real app."""

import asyncio

import pytest

from hive_exec.testing import script
from hive_exec.testing.compare import expects
from hive_exec.testing.player import Player, Result


def _task(task: str, robot: str, steps: str) -> list[str]:
    """The rows of one task in the short words of FULL_LOG."""
    names = {"intent": f"dispatch_intent {task}", "receipt": f"dispatch_receipt {task}", "proof": f"proof {task}",
             "grant": f"grant {task}", "working": f"working {task}", "completed": f"completed {task}", "released": f"released {robot}",
             "grant_deck": f"grant {task} mule_deck", "revoke_deck": f"revoke {robot} mule_deck", "released_deck": f"released {robot} mule_deck"}
    return [names[step] for step in steps.split()]


FULL_LOG = [  # all 117 rows
    "mission_created", "plan_proposed", "plan_approved", "rearm_seen rover-01", "rearm_seen drone-01",
    *_task("t1", "rover-01", "intent receipt proof grant working proof completed released"),
    "arena_checked", "person_step t2", "proof t2",
    *_task("t3", "drone-01", "intent receipt proof grant working proof completed released proof"),
    *_task("t4", "drone-01", "intent receipt grant working completed released"), "arena_checked", "proof t4",
    *_task("t8", "drone-01", "intent receipt grant working proof completed released"),
    "person_step t9", "stop_seen drone-01", "rearm_seen drone-01", "proof t9", "person_step t10", "rearm_seen mule-01", "proof t10",
    *_task("t11", "rover-01", "intent receipt grant working completed released proof"),
    *_task("t12", "rover-01", "intent receipt proof grant working proof completed released"),
    *_task("t13", "mule-01", "intent receipt proof grant working proof completed released proof"),
    *_task("t14", "rover-01", "intent receipt grant working proof completed released proof"),
    *_task("t15", "rover-01", "intent receipt proof grant grant_deck working proof completed released proof revoke_deck released_deck"),
    *_task("t16", "mule-01", "intent receipt proof grant working proof completed released"),
    "person_step t17", "proof t17",
    *_task("t18", "drone-01", "intent receipt grant working completed released proof"),
    *_task("t19", "drone-01", "intent receipt grant working proof completed released"),
    "ending", "ended",
]


def _label(row: dict) -> str:
    """Event, then task or robot, then the thing that a right is for when it is not the right to move."""
    event = row["message"]["state"] if row["event"] == "agent_event" else row["event"]
    thing = row.get("grant_id", "motion-").split("-")[0]
    return " ".join(part for part in (event, row.get("task_id") or row.get("robot_id", ""), "" if thing == "motion" else thing) if part)


@pytest.fixture(scope="module")
def played(tmp_path_factory) -> Result:
    result = asyncio.run(Player(script.mission(), tmp_path_factory.mktemp("mission")).play())
    print(result.text())
    return result


def test_the_good_mission_has_nothing_missing_different_or_extra(played):
    assert played.text().splitlines()[1:] == []
    assert (played.missing, played.different, played.extra) == ([], [], [])


def test_every_line_that_the_executive_must_send_found_what_was_sent(played):
    asked = [line for line in script.mission() if expects(line)]
    assert (len(script.mission()), len(asked), played.compared) == (334, 105, 105)


def test_the_log_of_the_good_mission_is_the_full_log_of_the_design(played):
    """The rows for a click on Done are in the log and not in the list."""
    clicks = [row for row in played.rows if row["event"] == "person_step" and "operator_name" in row]
    counted = [row for row in played.rows if row not in clicks]
    assert [row["seq"] for row in played.rows] == list(range(1, len(played.rows) + 1))
    assert [row["task_id"] for row in clicks] == ["t2", "t9", "t10", "t17"]
    assert len(FULL_LOG) == 117
    assert [_label(row) for row in counted] == FULL_LOG


def test_no_idle_robot_steps_aside_in_the_good_mission(played):
    """The script has no such move: a right held by `yield:<robot>` would be a fault."""
    holders = [row["message"]["holder"] for row in played.rows if row["event"] == "grant"]
    assert len(holders) == 13
    assert [holder for holder in holders if holder.startswith("yield:")] == []
