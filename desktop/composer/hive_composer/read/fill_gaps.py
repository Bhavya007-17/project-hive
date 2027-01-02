"""Two campus models read what the parsers could not settle, and only in public code.

The questions, the quote check and the comparison are the ones of hive_models.code_readers. The code is read twice;
only what both runs confirm becomes a fact. Code is public only when its repository is on the list of the settings.
"""

import asyncio
import json
import re
import tempfile
from collections.abc import Collection
from dataclasses import dataclass, field
from pathlib import Path

from hive_models.clean_copy import CleanCopy
from hive_models.code_readers import (CHECKER, CODE_CHARS, READER, Asker, compare, read_code, read_spots, same_value)

from .. import shapes
from . import check_quotes

RUNS = 2
AT_ONCE = 2  # calls running at the same time on each model, the Composer's share of the campus
SPOTS_PER_QUESTION = 10  # so that the answer fits into the 8,000 tokens of one call
CARRIED = ("message_type", "direction", "name", "node", "of", "joint_type", "parent", "child", "hangs_on")


@dataclass
class Filled:
    facts: dict
    disagreed: list = field(default_factory=list)  # for review: id, question, what each side said
    orders_in_the_code: list = field(default_factory=list)  # text in the code that reads like an order to an AI
    not_found: list = field(default_factory=list)  # ids that were asked and that the models did not settle
    to_choose: list = field(default_factory=list)  # reader and checker read two values: id, the two answers, the spot


class Limited:
    """A model client that keeps to the Composer's share of calls."""

    def __init__(self, client, models: dict[str, str]):
        self.client, self.models = client, models
        self.slots = {model: asyncio.Semaphore(AT_ONCE) for model in models.values()}

    async def ask(self, ask):
        async with self.slots[self.models[ask.job]]:
            return await self.client.ask(ask)


async def fill(facts: dict, folders: dict[str, Path], public: Collection[str], client, models: dict[str, str],
               place: Path, say=print, wait_s: float = 30.0) -> Filled:
    """`client` is a model client, `models` names the reader and the checker. Stopped when a model does not answer;
    start again with the same `place` and it goes on from the kept answers."""
    result = Filled(facts)
    repositories = {one["id"]: one.get("repository") for one in facts["inputs"]}
    limited = Limited(client, models)
    for input_id in sorted({one["source"]["input"] for one in facts["unclear"]}):
        if repositories.get(input_id) not in public:
            continue  # no model reads private code; its spots stay unclear
        wanted = shapes.spots(result.facts, input_id, list(public))
        if wanted is None:
            continue
        # What a parser could not even name (why `other`) has no one value that a quote could carry.
        unnamed = {one["id"] for one in result.facts["unclear"] if one["why"] == "other"}
        wanted = wanted | {"spots": [one for one in wanted["spots"] if one["id"] not in unnamed]}
        # A known value may be told only when every place it stands in is public, not just this one.
        private = {one["id"] for one in result.facts["facts"]
                   if any(repositories.get(source["input"]) not in public for source in one["sources"] if "input" in source)}
        wanted = wanted | {"known": [one for one in wanted["known"] if one["id"] not in private]}
        for number, batch in enumerate(_batches(wanted, folders[input_id], result), 1):
            runs, asked_spots = [], _spots(batch)
            for run in range(1, RUNS + 1):
                asker = Asker(limited, models, place / f"{input_id}-{number}-run{run}", wait_s, say)
                copy = CleanCopy(folders[input_id], [], [])
                runs.append(await read_code(asker, asked_spots, copy))
            _take(result, runs, input_id, {spot.id: spot for spot in asked_spots.spots})
            left = {one["id"] for one in result.facts["unclear"]} - {one["id"] for one in result.disagreed}
            result.not_found += [spot["id"] for spot in batch["spots"] if spot["id"] in left]
    result.facts = check_quotes.verify(result.facts, folders)
    return result


def _spots(wanted: dict):
    """Through read_spots, so that the same checks hold as for a list a person wrote."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "spots.json"
        path.write_text(json.dumps(wanted), "utf-8")
        return read_spots(path)


def _batches(wanted: dict, folder: Path, result: Filled):
    """Parts of the list that each fit into one question per package. A file too big on its own is a gap."""
    sizes = {name: (folder / name).stat().st_size for spot in wanted["spots"] for name in spot["files"]}
    batch: list = []
    for spot in wanted["spots"]:
        spot = spot | {"files": [name for name in spot["files"] if sizes[name] <= CODE_CHARS]}
        if not spot["files"]:
            result.facts["gaps"].append({"id": f"too_big{len(result.facts['gaps']) + 1}", "kind": "unreadable_source",
                                         "about": spot["id"], "text": f"The file of {spot['id']} is too big to ask about.",
                                         "blocks": "nothing", "closed_by": "person"})
            continue
        together = batch + [spot]
        same = [one for one in together if one["package"] == spot["package"]]
        chars = sum(sizes[name] for name in {name for one in same for name in one["files"]})
        if batch and (len(same) > SPOTS_PER_QUESTION or chars > CODE_CHARS):
            yield wanted | {"spots": batch}
            together = [spot]
        batch = together
    if batch:
        yield wanted | {"spots": batch}


def _take(result: Filled, runs: list[dict], input_id: str, asked_of: dict) -> None:
    first, second = runs
    both = compare(first, second)
    unclear = {one["id"]: one for one in result.facts["unclear"]}
    found = {fact["id"]: fact for fact in first["facts"] if fact["id"] in both["same_facts"]
             and not (unclear[fact["id"]]["why"] == "condition" and fact["value"] is False)
             # whether code under a condition runs is no word that stands there; hive_models judges its quote
             and (unclear[fact["id"]]["why"] == "condition" or _written(fact)) and _fits(fact, unclear[fact["id"]])}
    facts = list(result.facts["facts"])
    for ident, answer in found.items():
        asked = unclear[ident]
        sources = [source | {"input": input_id} for source in answer["sources"]]
        fact = {"id": ident, "kind": answer["kind"], "value": answer["value"], "status": "confirmed",
                "sources": sources, "package": asked["package"]}
        fact |= {"unit": answer["unit"]} if "unit" in answer else {}
        facts.append(fact | {key: asked[key] for key in CARRIED if key in asked})
    result.facts = result.facts | {
        "facts": [_free(one, found) for one in facts],
        "launch_nodes": [_free(one, found) for one in result.facts["launch_nodes"]],
        "unclear": [_free(one, found) for one in result.facts["unclear"] if one["id"] not in found]}
    result.disagreed += [one for one in first["for_a_person"]] + both["different"]
    unsure = {one["id"] for one in both["different"]}  # the two runs do not even agree on what differs
    for one in first["for_a_person"]:
        if one["id"] not in unsure and (gap := _two_values(one, unclear[one["id"]])):
            result.facts["gaps"].append(gap | {"id": f"{input_id}.two_values{len(result.facts['gaps']) + 1}"})
            if choice := _choice(one, unclear[one["id"]], asked_of[one["id"]], input_id):
                result.to_choose.append(choice)
    result.orders_in_the_code += [order for run in runs for order in run["orders_in_the_code"]
                                  if order not in result.orders_in_the_code]


def _short(path: str) -> str:
    """The end of a long path: the sentence of a gap holds 300 characters."""
    return path if len(path) <= 40 else f"...{path[-37:]}"


def _two_values(said: dict, asked: dict) -> dict | None:
    """The gap that shows a person both readings, or None: both models read a value, the two differ, and the reader's
    stands written in its quote. The checker gives no line."""
    reader, checker = said["reader"], said["checker"]
    if not checker.get("found") or same_value(reader["value"], checker["value"]) or not _written(reader):
        return None
    where, quoted = asked["source"], reader["sources"][0]
    one, other = (str(value)[:40].replace("\n", " ") for value in (reader["value"], checker["value"]))
    asked_in = _short(where["file"])
    read_in = "the same file" if quoted["file"] == where["file"] else _short(quoted["file"])
    text = (f"Two models differ on {said['id'][:50]}, asked at line {where['lines'][0]} of {asked_in}: {one} (line "
            f"{quoted['lines'][0]} of {read_in}) or {other} (no line). It stays open until a person or a source settles it.")
    return {"kind": "unreadable_source", "about": said["id"], "text": text[:300], "blocks": "nothing",
            "closed_by": "person", "source": where}


def _choice(said: dict, asked: dict, spot, input_id: str) -> dict | None:
    """What a person can choose between, or None when one of the two values would not pass as a fact."""
    reader, checker, unit = said["reader"], said["checker"], spot.unit or ""
    quoted = [source | {"input": input_id} for source in reader["sources"]]
    answers = [{"id": said["id"], "kind": spot.kind, "value": value, "sources": quoted} | ({"unit": unit} if unit else {})
               for value in (reader["value"], checker["value"])]
    if not all(_fits(one, asked) for one in answers):
        return None
    where, values = asked["source"], [one["value"] for one in answers]
    asks = (f"The two models read different values for {said['id'][:80]}, {_short(where['file'])} line {where['lines'][0]}. "
            f"Which is right: {_says(values[0], unit)} or {_says(values[1], unit)}?")
    return {"id": said["id"], "spot": asked, "kind": spot.kind, "unit": unit, "values": values, "quoted": quoted, "asks": asks}


def _says(value, unit: str) -> str:
    words = value if isinstance(value, str) else json.dumps(value)
    return f"{words[:150]} {unit}".strip() or '""'


def questions(to_choose: list, answers: tuple) -> list[dict]:
    """The choices that nobody has answered, as items of the review bundle without their numbers."""
    said = _said(answers)
    return [{"kind": "models_disagree", "about": one["id"], "skills": [], "asks": one["asks"], "choices": [
        {"choice": "reader", "says": _says(one["values"][0], one["unit"]), "source": one["quoted"][0]},
        # the second model gives no line, so its choice shows the place that was asked about
        {"choice": "checker", "says": f"{_says(one['values'][1], one['unit'])} (the second model names no line)",
         "source": one["spot"]["source"]}]}
        for one in to_choose if one["asks"] not in said]


def decided(facts: dict, to_choose: list, answers: tuple) -> dict:
    """The facts with what a person chose. The choice is a source of its own, beside the place in the code."""
    said, chosen = _said(answers), {}
    for one in to_choose:
        given = said.get(one["asks"])
        if not given or given["answer"] != "choose":
            continue
        spot, side = one["spot"], ("reader", "checker").index(given["choice"])
        person = {"kind": "person_choice", "stated_by": given["by"], "stated_at": given["at"]}
        fact = {"id": one["id"], "kind": one["kind"], "value": one["values"][side], "status": "confirmed",
                "sources": [spot["source"], *(one["quoted"] if side == 0 else []), person], "package": spot["package"]}
        fact |= {"unit": one["unit"]} if one["unit"] else {}
        chosen[one["id"]] = fact | {key: spot[key] for key in CARRIED if key in spot}
    if not chosen:
        return facts
    return shapes.check("facts", facts | {
        "facts": [_free(one, chosen) for one in [*facts["facts"], *chosen.values()]],
        "launch_nodes": [_free(one, chosen) for one in facts["launch_nodes"]],
        "gaps": [one for one in facts["gaps"] if not (".two_values" in one["id"] and one["about"] in chosen)],
        "unclear": [_free(one, chosen) for one in facts["unclear"] if one["id"] not in chosen]})


def _said(answers: tuple) -> dict:
    """What a person said last about each choice. The question names both values, so an answer holds only as long as the
    models still read these two."""
    return {one["question"]["asks"]: one for one in answers if one["question"]["kind"] == "models_disagree"}


def _written(answer: dict) -> bool:
    """A text counts only when a quote writes it whole: as a string, as an element, or as the value in a parameter file.
    A part of a longer word, such as `odom` in `odom_topic_`, names nothing. A yes or no has to be written as such."""
    value = answer["value"]
    if isinstance(value, bool):
        word = "true" if value else "false"
        return any(re.search(rf"(?i)(?<![A-Za-z0-9_]){word}(?![A-Za-z0-9_])", source["quote"]) for source in answer["sources"])
    if not isinstance(value, str):
        return True  # a number; hive_models looks for it
    word = re.escape(value)
    for source in answer["sources"]:
        whole = [rf"""(["'])({word})\1""", rf">\s*{word}\s*<"]
        if source["file"].endswith((".yaml", ".yml", ".params")):
            whole.append(rf"(?m)(^|[:\[,-])\s*{word}\s*(#.*|[,\]].*)?$")
        if any(re.search(one, source["quote"]) for one in whole):
            return True
    return False


def _fits(answer: dict, asked: dict) -> bool:
    """One odd answer of a model leaves its spot open and ends nothing."""
    fact = {key: asked[key] for key in CARRIED if key in asked} | {
        key: answer[key] for key in ("id", "kind", "value", "unit") if key in answer}
    return next(shapes._entry_rules("facts", fact | {"status": "confirmed", "sources": answer["sources"]}, answer["kind"], None), None) is None


def _free(entry: dict, settled: dict) -> dict:
    """`hangs_on` names unclear entries only."""
    if "hangs_on" not in entry:
        return entry
    left = [one for one in entry["hangs_on"] if one not in settled]
    rest = {key: value for key, value in entry.items() if key != "hangs_on"}
    return rest | ({"hangs_on": left} if left else {})


def models_for(reader: str, checker: str) -> dict[str, str]:
    return {READER: reader, CHECKER: checker}
