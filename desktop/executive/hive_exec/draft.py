"""The answer of the planner model: the form it is asked for, and reading what came back."""

import json
import re
from functools import lru_cache
from typing import Any

from hive_common import model_wire, pages

PAGE = "hive.plan_draft/v1"
MAX_FINDINGS = 20  # chosen; one mistake that runs through the whole plan must not fill the repair question
_DROPPED = ("$id", "$schema", "title", "description", "allOf")
_TASK = re.compile(r"^\$\.tasks\[(\d+)\]")
_CHECK = re.compile(r"^\$\.(?:tasks\[(\d+)\]\.success|goal_checks)\[(\d+)\]\.args$")


def schema() -> dict:
    """hive.plan_draft/v1 as plain JSON Schema for a model service: every list written out, no reference to another page.

    The rules that hang on another field (`allOf` with `if`) are left out: services that force the form of an answer do
    not know them. parse() tests them. The descriptions are left out because the prompt explains each field.
    """
    return json.loads(_schema())


@lru_cache
def _schema() -> str:
    return json.dumps(_plain(_page(PAGE)))


def _page(name: str) -> dict:
    file = name.removeprefix("hive.").removesuffix("/v1")
    return json.loads((pages.FOLDER / "executive" / f"{file}.schema.json").read_text("utf-8"))


def _plain(part: Any) -> Any:
    if isinstance(part, list):
        return [_plain(item) for item in part]
    if not isinstance(part, dict):
        return part
    if "$ref" in part:
        return _plain(_page(part["$ref"].removeprefix("/")))
    made = {}
    for key, value in part.items():
        if key == "properties":
            made[key] = {name: _plain(field) for name, field in value.items()}  # a field may be called "title"
        elif key == "x-list":
            made["enum"] = pages.values(value)
        elif not key.startswith("x-") and key not in _DROPPED:
            made[key] = _plain(value)
    if "properties" in made:
        made["additionalProperties"] = False
    return made


def parse(text: str) -> tuple[dict | None, list[str]]:
    """The draft and no findings, or no draft and what is wrong with it, one sentence each."""
    data = model_wire.read_json(text)
    if data is None:
        return None, [f"The answer is not one JSON object. {_why_not(text)}".strip()]
    found = list(dict.fromkeys(_sentence(data, error) for error in pages.errors(data, PAGE)))
    return (None, found[:MAX_FINDINGS]) if found else (data, [])


def _why_not(text: str) -> str:
    """Where the JSON breaks. Empty when there is nothing that looks like an object."""
    start = text.find("{")
    if start < 0:
        return ""
    try:
        json.JSONDecoder().raw_decode(text, start)
    except json.JSONDecodeError as error:
        return f"Line {error.lineno}, column {error.colno}: {error.msg}."
    except RecursionError:
        return "It is nested too deep."
    return ""


def _sentence(draft: dict, error: str) -> str:
    """One error of the page, with the id of the task in the place of its number."""
    path, _, words = error.partition(": ")
    if counted := _arguments(draft, path):
        return counted
    if found := _TASK.match(path):
        path = f"{_task_name(draft, int(found[1]))}{path[found.end():]}"
    else:
        path = path.removeprefix("$.").replace("$", "The answer")
    return f"{path}: {words[:300]}."  # the text may quote the whole wrong value


def _task_name(draft: dict, number: int) -> str:
    task = draft["tasks"][number]
    return str(task.get("task_id", f"tasks[{number}]")) if isinstance(task, dict) else f"tasks[{number}]"


def _arguments(draft: dict, path: str) -> str | None:
    """A check with the wrong number of arguments. The page finds it too, but it cannot say which ones are needed."""
    if not (found := _CHECK.match(path)):
        return None
    task, number = found.groups()
    check = (draft["tasks"][int(task)]["success"] if task else draft["goal_checks"])[int(number)]
    if check.get("pred") not in pages.values("executive:check") or not isinstance(check["args"], list):
        return None
    wanted = pages.entry("executive:check", check["pred"])["args"]
    who = _task_name(draft, int(task)) if task else "The goal"
    return f"{who}: the check {check['pred']} takes {', '.join(wanted)}, and the answer gives {json.dumps(check['args'])}."
