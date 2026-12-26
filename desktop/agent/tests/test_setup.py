"""Shows that the folder is set up. Put your own tests beside this file."""

import fastapi
from pydantic_ai import Agent
from pydantic_ai.models.test import TestModel

import hive_agent
from hive_common import pages


async def test_a_scripted_model_answers_without_a_key():
    answer = await Agent(TestModel(custom_output_text="hold")).run("What next?")
    assert answer.output == "hold"
    assert hive_agent.__doc__ and fastapi
    assert (pages.FOLDER / "executive/goal.schema.json").is_file()
