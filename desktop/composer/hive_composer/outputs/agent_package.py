"""composer.agent-package: the one file, package.json, that every reader of a robot gets, with its hash.

It only puts together what the other steps made, and refuses parts that do not fit each other. A model writes one thing,
the body prompt, from checked facts and limits and never from code; a program checks every number in it, and a person
approves it in the review.
"""

from __future__ import annotations

import re

from hive_common import pages
from hive_models import body_prompt
from hive_models.code_readers import Asker

from .. import shapes
from .gap_report import stops
from .remote_list import NOTES

USABLE = ("confirmed", "set_by_rule")
NAMED = ("topic", "service", "action")  # the kinds whose value is a name, which a campus model may read
NAME = re.compile(r"/?\w+(/\w+)*", re.ASCII)
GRANTED = ("granted_pending_test", "tested")


class BadPackage(ValueError):
    """The parts do not fit each other or the page. The text says which."""


def checked_rows(facts: list[dict], limits: list[dict]) -> list[dict]:
    """What the body prompt may say: the settled facts and the limits, each as id, value and unit. The creep speed that
    Hive keeps to while the robot has no known limit says nothing about the robot, so it stays out."""
    rows = [
        {key: one[key] for key in ("id", "value", "unit") if key in one}
        for one in facts
        if one["status"] in USABLE and _sayable(one)
    ]
    for limit in (one for one in limits if one["source"].get("stated_by") != NOTES):
        rows += [
            {"id": f"{limit['id']}.{side}", "value": limit[side], "unit": limit["unit"]}
            for side in ("min", "max")
            if side in limit
        ]
    return rows


def _sayable(fact: dict) -> bool:
    """A number or a name. Any other text is a piece of the code, which may be private, and stays out."""
    value = fact.get("value")
    if isinstance(value, str):
        return fact["kind"] in NAMED and bool(NAME.fullmatch(value))
    values = value if isinstance(value, list) else [value]
    return all(isinstance(one, (int, float)) for one in values)


async def write_prompt(asker: Asker, facts: list[dict], limits: list[dict]) -> dict:
    """{"text": the draft or None, "why": one sentence}."""
    return await body_prompt.draft(asker, checked_rows(facts, limits))


def build(
    *,
    robot_id: str,
    body: str,
    version: int,
    created_at: float,
    inputs: list,
    software: list,
    parts: list,
    facts: list,
    streams: list,
    skills: list,
    limits: list,
    remote_control: dict,
    join: dict,
    gaps: list,
    cannot: list,
    parent_version: int | None = None,
    prompt: str | None = None,
) -> dict:
    """hive.package/v1. `gaps` are the lists of all steps; the same id twice has to say the same.

    Motion cards and worked examples stay empty until the tests ran."""
    _unique(facts=facts, streams=streams, limits=limits, parts=parts, inputs=inputs)
    _unique("skill", skills=skills)
    _fit(skills, streams, limits, join, robot_id)
    _points(parts, limits, remote_control, join)
    _obeyed(skills, gaps := _once(gaps))
    package = {
        "schema": "hive.package/v1",
        "robot_id": robot_id,
        "body": body,
        "version": version,
        "created_at": created_at,
        "calibrated": False,
        "inputs": inputs,
        "software": software,
        "parts": parts,
        "facts": facts,
        "streams": streams,
        "skills": skills,
        "limits": limits,
        "remote_control": remote_control,
        "join": join,
        "gaps": gaps,
        "cannot": cannot,
        "motion_card": [],
        "worked_examples": [],
    }
    if parent_version is not None:
        package["parent_version"] = parent_version
    if prompt is not None:
        if wrong := body_prompt.without_a_fact(prompt, checked_rows(facts, limits)):
            raise BadPackage(f"The body prompt has numbers that no fact and no limit has: {', '.join(wrong)}."[:300])
        package["body_prompt"] = prompt
    package["package_hash"] = shapes.content_hash(package)
    if wrong := pages.errors(package, "hive.package/v1"):
        raise BadPackage(wrong[0][:300])
    return package


def _unique(key: str = "id", **lists: list) -> None:
    """Whoever looks a row up by its id would find one of two, and nobody knows which."""
    for name, rows in lists.items():
        ids = [one[key] for one in rows]
        if double := sorted({one for one in ids if ids.count(one) > 1}):
            raise BadPackage(f"{name}: {double[0]} stands there twice."[:300])


def _fit(skills: list, streams: list, limits: list, join: dict, robot_id: str) -> None:
    """A skill that is granted on something that is not there would be a made-up ability."""
    have_streams, have_limits = {one["id"] for one in streams}, {one["id"] for one in limits}
    if join["robot_id"] != robot_id:
        raise BadPackage(f"The join record is of {join['robot_id']}, not of {robot_id}.")
    for card in skills:
        if card["state"] not in GRANTED:
            continue
        for word, wanted, have in (
            ("stream", card["needs_streams"] + card["proof_streams"], have_streams),
            ("limit", card["limits"], have_limits),
        ):
            if lacking := sorted(set(wanted) - have):
                raise BadPackage(f"{card['skill']} is granted, and the {word} {', '.join(lacking)} is not there.")
        if card["needs_motion_grant"] and not join["may_command"]:
            raise BadPackage(f"{card['skill']} is granted and moves the robot, and Hive may only read this robot.")


def _points(parts: list, limits: list, remote_control: dict, join: dict) -> None:
    """A row or a button that points at nothing would hold for nothing."""
    known = {one["id"] for one in parts}
    if lost := sorted({one["applies_to"] for one in limits if "applies_to" in one} - known):
        raise BadPackage(f"A limit holds for {', '.join(lost)}, which is no part of this robot.")
    inputs, rows = {one["id"] for one in join["command_inputs"]}, {one["id"] for one in limits}
    for control in remote_control["controls"]:
        if control["input"] not in inputs:
            raise BadPackage(f"The button {control['id']} uses no command input of the join record.")
        if lacking := sorted(set(control["limits"]) - rows):
            raise BadPackage(f"The button {control['id']} names the limit {', '.join(lacking)}, which is not there.")


def _obeyed(skills: list, gaps: list) -> None:
    """A gap that stops a skill is obeyed. That every blocked one has a gap is the gap report's check."""
    for card in skills:
        reason = next((gap for gap in gaps if stops(gap, card)), None)
        if card["state"] in GRANTED and reason is not None and reason["blocks"] != "nothing":
            raise BadPackage(f"{card['skill']} is granted, and the gap {reason['id']} stops it.")


def _once(gaps: list) -> list:
    kept: dict[str, dict] = {}
    for gap in gaps:
        if kept.setdefault(gap["id"], gap) != gap:
            raise BadPackage(f"Two different gaps have the id {gap['id']}.")
    return list(kept.values())
