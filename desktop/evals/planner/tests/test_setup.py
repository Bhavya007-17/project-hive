"""Shows that the folder is set up. Put your own tests beside this file."""

import inspect_ai
import openai

import hive_planner_eval
from hive_common import pages


def test_everything_can_be_imported():
    assert hive_planner_eval.__doc__ and inspect_ai.Task and openai
    assert (pages.FOLDER / "executive/plan_draft.schema.json").is_file()
