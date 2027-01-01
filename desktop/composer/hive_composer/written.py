"""The two steps of a run that ask a model to write: hints from documents and the text about the body.

Neither gives a value or grants a skill. A hint comes from a public document only and is a gap that says what to check,
never a fact, so it never reaches the prompt. The body prompt is written from finished facts and limits, also of private
files, and is a draft that a person approves with the review bundle.
"""

import asyncio
import hashlib
from pathlib import Path

from hive_models.body_prompt import WRITER
from hive_models.code_readers import READER, Asker, Stopped

from .outputs import agent_package
from .read import doc_hints


def hints(facts: dict, cleaned, public: frozenset, client, models: dict, place: Path, campus: asyncio.Runner) -> tuple:
    """(gaps, why not). The documents of public repositories only; an upload is never one."""
    if not cleaned.documents:
        return [], ""
    repositories = {one["id"]: one.get("repository") for one in facts["inputs"]}
    if READER not in models:
        return [], "no model is chosen to read documents"
    try:
        asker = Asker(client, models, place)
        return campus.run(doc_hints.hints(cleaned, repositories, public, asker)), ""
    except Stopped as error:
        return [], str(error)


def prompt(rows: list, limits: list, client, models: dict | None, place: Path, campus: asyncio.Runner) -> tuple:
    """(text or None, why not). `rows` are the facts of the package. The writer may get finished facts of private files
    too, and nothing else: `write_prompt` passes on id, value and unit of the settled ones and of the limits."""
    if client is None or models is None:
        return None, "the call of the campus models is switched off or not set up"
    if WRITER not in models:
        return None, "no model is chosen to write the body prompt"
    try:
        drafted = campus.run(agent_package.write_prompt(Asker(client, models, place), rows, limits))
    except Stopped as error:
        return None, str(error)
    return drafted["text"], "" if drafted["text"] else drafted["why"]


def asks(text: str) -> str:
    """The question of the review about this very text. Another text is another question."""
    number = hashlib.sha256(text.encode()).hexdigest()[:12]
    return f"Does the body prompt (draft {number}) say what this robot is, and nothing else?"
