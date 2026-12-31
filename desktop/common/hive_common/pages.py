"""Checks messages against the shared pages in contracts/.

A program checks every message that it receives. A message that does not fit is refused with the first error;
it is never repaired. The rules for names, units and times are in docs/formats.md.
"""

import json
import os
import pathlib
from functools import lru_cache

from jsonschema import Draft202012Validator, validators
from jsonschema.exceptions import ValidationError
from referencing import Registry
from referencing.jsonschema import DRAFT202012

HOST = "https://hive.local/"
FOLDER = pathlib.Path(os.environ.get("HIVE_CONTRACTS") or pathlib.Path(__file__).resolve().parents[3] / "contracts")


class BadMessage(ValueError):
    """The message does not fit its page. The text says where and why."""


def _read(path):
    return json.loads(path.read_text("utf-8"))


@lru_cache
def _lists():
    found = {f"{p.parent.name}:{name}": {v["value"]: v for v in entry["values"]}
             for p in FOLDER.glob("*/lists.json") for name, entry in _read(p).items()}
    if not found:
        raise FileNotFoundError(f"no shared pages in {FOLDER}; set HIVE_CONTRACTS to the contracts folder")
    return found


@lru_cache
def _judges():
    lists = _lists()

    def in_list(validator, name, value, schema):
        if isinstance(value, str) and value not in lists[name]:
            yield ValidationError(f"{value!r} is not in the list {name}")

    # A page with "$schema" that is reached through $ref would get the plain judge, which skips x-list.
    pages = [{k: v for k, v in _read(p).items() if k != "$schema"} for p in FOLDER.glob("*/*.schema.json")]
    registry = Registry().with_resources((s["$id"], DRAFT202012.create_resource(s)) for s in pages)
    judge = validators.extend(Draft202012Validator, {"x-list": in_list})
    return {s["$id"].removeprefix(HOST): judge(s, registry=registry) for s in pages}


def read(text):
    """The JSON in a text or in bytes, before check(). ValueError when it is none.

    NaN, Infinity, 1e999 and half a Unicode character pass json.loads, but cannot be stored or sent on.
    """
    try:
        message = json.loads(text)
        json.dumps(message, ensure_ascii=False, allow_nan=False).encode()
    except RecursionError as error:
        raise ValueError("the JSON is nested too deep") from error
    return message


def errors(message, name=None):
    """All errors of a message, as text. An empty list means that it fits.

    `name` is needed only for shapes that carry no "schema" field, for example hive.pose/v1.
    """
    name = name or (message.get("schema") if isinstance(message, dict) else None)
    if name not in _judges():
        return [f"$: there is no page {name!r}"]
    try:
        return [f"{e.json_path}: {e.message}" for e in _judges()[name].iter_errors(message)]
    except RecursionError:
        return ["$: it is nested too deep"]


def broken_rule(message, name):
    """Where a message breaks its page and which rule, without the value: a person can have pasted a key there. Empty: it fits."""
    try:
        wrong = next(_judges()[name].iter_errors(message), None)
    except RecursionError:
        return "it is nested too deep"
    return "" if wrong is None else f"{wrong.json_path} breaks the rule {wrong.validator}"


def check(message, name=None):
    """Return the message when it fits its page, else raise BadMessage with the first error."""
    if wrong := errors(message, name):
        raise BadMessage(wrong[0])
    return message


def values(name):
    """The words of a closed list, for example values("executive:reason_code")."""
    return list(_lists()[name])


def entry(name, value):
    """One word of a closed list with all that the list says about it, for example its meaning."""
    return _lists()[name][value]
