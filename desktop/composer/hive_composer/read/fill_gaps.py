"""Two campus models read what the parsers could not settle, and only in public code.

The questions, the quote check and the comparison are the ones of hive_models.code_readers. The code is read twice;
only what both runs confirm becomes a fact. Code is public only when its repository is on the list of the settings.
"""

import asyncio
import json
import re
import tempfile
from collections.abc import Callable, Collection
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from hive_models.clean_copy import CleanCopy
from hive_models.code_readers import (CHECKER, CODE_CHARS, READER, Asker, compare, read_code, read_spots, same_value,
                                      value_stands)

from .. import shapes
from ..describe import startup
from . import check_quotes, feeds
from .facts import FILE_CHARS
from .included import Included
from .parse import CPP_ENDS

RUNS = 2
AT_ONCE = 2  # calls running at the same time on each model, the Composer's share of the campus
SPOTS_PER_QUESTION = 10  # so that the answer fits into the 8,000 tokens of one call
TEXT = r'R"\w*\((?:.|\n)*?\)\w*"|"""(?:.|\n)*?"""|' + r"'''(?:.|\n)*?'''|" + r'"(?:\\.|[^"\\\n])*"|' + r"'(?:\\.|[^'\\\n])*'"
BARE = r"(?:[Tt]rue|[Ff]alse|[-+]?(?:(?:0|[1-9]\d*)(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?[fFlLuU]*)"  # 010 is 8 in C++, so no zero in front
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
        # And no program of Hive reads battery data.
        unnamed = {one["id"] for one in result.facts["unclear"] if one["why"] == "other"
                   or shapes.about_battery(one)}
        wanted = wanted | {"spots": [one for one in wanted["spots"] if one["id"] not in unnamed]}
        # A known value may be told only when every place it stands in is public, not just this one.
        private = {one["id"] for one in result.facts["facts"]
                   if any(repositories.get(source["input"]) not in public for source in one["sources"] if "input" in source)}
        wanted = wanted | {"known": [one for one in wanted["known"] if one["id"] not in private]}
        included = Included(folders[input_id])
        for number, batch in enumerate(_batches(wanted, folders[input_id], result, included), 1):
            runs, asked_spots = [], _spots(batch)
            for run in range(1, RUNS + 1):
                asker = Asker(limited, models, place / f"{input_id}-{number}-run{run}", wait_s, say)
                copy = CleanCopy(folders[input_id], [], [])
                runs.append(await read_code(asker, asked_spots, copy))
            _take(result, runs, input_id, {spot.id: spot for spot in asked_spots.spots}, folders[input_id], included)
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


def _batches(wanted: dict, folder: Path, result: Filled, included: Included):
    """Parts of the list that each fit into one question per package. A file too big on its own is a gap. What belongs to
    the file of the question comes along while it fits: a header gives the variables of a class their first values."""
    size = lru_cache(None)(lambda name: _size(folder / name))
    batch: list = []
    for spot in wanted["spots"]:
        code, *others = spot["files"]
        files = [code] if size(code) <= CODE_CHARS else []
        for name in dict.fromkeys([*included.of(code), *others]) if files else ():
            if size(name) + sum(map(size, files)) <= FILE_CHARS:
                files.append(name)
        spot = spot | {"files": files}
        if not spot["files"]:
            result.facts["gaps"].append({"id": f"too_big{len(result.facts['gaps']) + 1}", "kind": "unreadable_source",
                                         "about": spot["id"], "text": f"The file of {spot['id']} is too big to ask about.",
                                         "blocks": "nothing", "closed_by": "person"})
            continue
        together = batch + [spot]
        same = [one for one in together if one["package"] == spot["package"]]
        chars = sum(map(size, {name for one in same for name in one["files"]}))
        if batch and (len(same) > SPOTS_PER_QUESTION or chars > CODE_CHARS):
            yield wanted | {"spots": batch}
            together = [spot]
        batch = together
    if batch:
        yield wanted | {"spots": batch}


def _size(path: Path) -> int:
    """No question needs more characters for this file: each line gets a number in front."""
    data = path.read_bytes()
    return len(data) + 7 * len(data.splitlines()) + len(str(path))


def _take(result: Filled, runs: list[dict], input_id: str, asked_of: dict, folder: Path, included: Included) -> None:
    first, second = runs
    both = compare(first, second)
    unclear = {one["id"]: one for one in result.facts["unclear"]}
    settings = {ident for ident, one in unclear.items() if one["why"] == "no_value"}
    first = first | {"facts": [_typed(one, unclear[one["id"]], folder) if one["id"] in settings else one for one in first["facts"]], "for_a_person": [
        one | {"reader": _typed(one["reader"], unclear[one["id"]], folder, to_choose=True),
               "checker": _typed(one["checker"], unclear[one["id"]], folder, asked_of[one["id"]].files, to_choose=True)}
        if one["id"] in settings else one for one in first["for_a_person"]]}
    found = {fact["id"]: fact for fact in first["facts"] if fact["id"] in both["same_facts"]
             and not (unclear[fact["id"]]["why"] == "condition" and fact["value"] is False)
             # whether code under a condition runs is no word that stands there; hive_models judges its quote
             and (unclear[fact["id"]]["why"] == "condition" or _written(fact)) and _fits(fact, unclear[fact["id"]])}
    pieces, doubted = lru_cache(None)(lambda name: feeds.pieces(folder / name)), {}
    for ident, answer in [*found.items(), *((one["id"], one["reader"]) for one in first["for_a_person"])]:
        if not answer.get("sources"):
            continue
        asked, shown = unclear[ident], asked_of[ident].files
        behind = _behind(asked, answer, shown, pieces)
        if setting := _changed(result.facts, asked, answer, behind):
            doubted[ident] = answer["value"], (f"It may hang on the setting {setting[:50]}, which a launch file or a parameter "
                                               "file may change")
        elif file := _not_shown(included.of(asked["source"]["file"]), shown, behind, pieces):
            doubted[ident] = answer["value"], f"{_short(file)} may give another value and did not fit into the question"
    found = {ident: answer for ident, answer in found.items() if ident not in doubted}
    for ident, (value, why) in doubted.items():
        result.facts["gaps"].append({
            "id": f"{input_id}.set_elsewhere{len(result.facts['gaps']) + 1}", "kind": "unreadable_source", "about": ident,
            "text": f"For {ident[:50]} the models read this: {str(value)[:40]}. {why}, so their answer does not count.",
            "blocks": "nothing", "closed_by": "person", "source": unclear[ident]["source"]})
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
            choice = _choice(one, unclear[one["id"]], asked_of[one["id"]], input_id)
            if choice and one["id"] not in doubted and _stands(one["checker"]["value"], asked_of[one["id"]].files, folder):
                result.to_choose.append(choice)
    result.orders_in_the_code += [order for run in runs for order in run["orders_in_the_code"]
                                  if order not in result.orders_in_the_code]


def _code(path: Path, without_texts: bool = False) -> str:
    """The file without its comments, and without its texts when they are in the way. Each sign keeps its place."""
    notes = r"//[^\n]*|/\*.*?(?:\*/|\Z)" if path.suffix in CPP_ENDS else r"#[^\n]*"
    return re.sub(rf"(?s)({TEXT})|{notes}", lambda one: one[1] if one[1] and not without_texts else re.sub(r"[^\n]", " ", one[0]),
                  path.read_text("utf-8", "replace") if path.is_file() else "")


def _behind(asked: dict, answer: dict, shown: Collection[str], pieces: Callable[[str], list[feeds.Piece]]) -> set[str]:
    """The names of all that may reach an answer in the files that the models saw."""
    places = [piece for one in answer["sources"] for piece in pieces(one["file"])
              if piece.lines[0] <= one["lines"][-1] and one["lines"][0] <= piece.lines[-1]]
    expression = re.search(r"(?s)`(.*)`", asked.get("question", ""))
    said = " ".join([expression[1] if expression else asked["source"]["quote"], *(one["quote"] for one in answer["sources"])])
    files = sorted({asked["source"]["file"], *(one["file"] for one in answer["sources"]), *shown})
    return feeds.settings_behind([piece for name in files for piece in pieces(name)], places, said)


def _not_shown(files: list[str], shown: Collection[str], behind: set[str], pieces: Callable[[str], list[feeds.Piece]]) -> str | None:
    """A file that did not fit into the question and that may give a value to a variable behind the answer."""
    return next((name for name in files if name not in shown
                 and any(not behind.isdisjoint(feeds.plain({*piece.sets, *piece.reads, piece.returns} - {""})) for piece in pieces(name))), None)


def _changed(facts: dict, asked: dict, answer: dict, behind: set[str]) -> str | None:
    """The setting behind an answer that gets another value when the robot starts, or one that nobody can read. The models
    were asked what the code says when nobody changes a setting, so then their answer is not what the robot runs with."""
    nodes = [node for node in startup.started(facts) if node.get("package") == asked["package"]]
    settings = [one for one in facts["facts"] if one["kind"] == "parameter" and feeds.counts(one["name"], behind)
                and (one.get("package") == asked["package"] or any(startup.set_for(facts, one, node) for node in nodes))]
    at_start = [(one["name"], one.get("value")) for node in nodes for one in node["settings"] if one.get("name") and feeds.counts(one["name"], behind)]
    for name in sorted({one["name"] for one in settings} | {name for name, _ in at_start}):
        entries = [one for one in settings if one["name"] == name]
        own = [one for one in entries if one["sources"][0]["kind"] == "code_line"] or [
            {"id": asked["id"], "name": name, "value": answer["value"], "package": asked["package"], "sources": [asked["source"]]}]
        written = [one for one in entries if one["sources"][0]["kind"] != "code_line"]
        runs_with = startup.values_of(facts, [*own, *written])
        if runs_with is None:  # the facts do not tell which one counts
            others = [one["value"] for one in [*own, *written]] + [value for given, value in at_start if given == name]
        else:
            others = [one.value for one in runs_with]
        if any(not same_value(own[0]["value"], other) for other in others) or startup.left_open(facts, [*own, *written]):
            return name
    if any("name" not in one and not startup._is_known(facts, one) for node in nodes for one in node["settings"]):
        # a parameter file that nobody can read may also set what has no plain default in the code
        return next((one["name"] for one in facts["unclear"] if one["why"] == "no_value" and one["package"] == asked["package"]
                     and one["id"] != asked["id"] and feeds.counts(one["name"], behind)), None)
    return None


def _texts(files: tuple[str, ...], folder: Path) -> list[dict]:
    return [{"file": name, "quote": (folder / name).read_text("utf-8", "replace")} for name in files if (folder / name).is_file()]


def _typed(answer: dict, asked: dict, folder: Path, files: tuple[str, ...] = (), to_choose: bool = False) -> dict:
    """The default of a setting as the code writes it: a bare `6` is a number, a bare `true` a yes, and `"6"` a text. The parser
    did not know which, so the question asked for a text. The value counts when it is all that the code gives to the variable
    that the setting takes as it is, and when nothing else sets that variable. A person who has `to_choose` sees both values,
    so there it may be set twice. An answer without lines may stand anywhere in `files`."""
    value, sources = answer.get("value"), answer.get("sources") or _texts(files, folder)
    if not isinstance(value, str) or not re.fullmatch(BARE, value) or _written({"value": value, "sources": sources}):
        return answer
    declaring, (first, last) = folder / asked["source"]["file"], asked["source"]["lines"]
    declared = "\n".join(_code(declaring, without_texts=True).split("\n")[first - 1:last]).replace("this->", "")
    setting = re.search(TEXT, "\n".join(_code(declaring).split("\n")[first - 1:last]))
    for source in sources:
        path = folder / source["file"]
        code, ends = _code(path, without_texts=True), r"\s*;" if path.suffix in CPP_ENDS else r"[ \t]*$"
        for one in re.finditer(rf"(?m)(?P<yes>\bbool\s+)?(?<![\w.>])(?P<name>(?:[A-Za-z_]\w*(?:\.|->))*[A-Za-z_]\w*)[ \t]*"
                               rf"(?:(?::[ \t]*\w+[ \t]*)?=\s*(?P<a>{BARE}){ends}|(?:=\s*)?\{{\s*(?P<b>{BARE})\s*\}}\s*[;,{{]|"
                               rf"\(\s*(?P<c>{BARE})\s*\)\s*[;,{{])", code):
            written, name = _bare(one["a"] or one["b"] or one["c"]), one["name"].removeprefix("this->")
            line = code.count("\n", 0, one.start("name")) + 1
            if (source.get("lines", [line])[0] <= line <= source.get("lines", [line])[-1]
                    and re.search(rf"[({{]\s*,\s*{re.escape(name)}\s*[,)}}]", declared)  # the name of the setting is a text, so it is blank
                    and same_value(written, _bare(value)) and not (one["yes"] and not isinstance(written, bool))
                    and (to_choose or setting and sum(_set(name, file, setting[0]) for file in {path, declaring}) == 1)):
                return answer | {"value": written}
    return answer


def _set(name: str, path: Path, setting: str) -> int:
    """In how many lines the code gives the variable a value, without those that read the setting itself."""
    code, lines = _code(path, without_texts=True), _code(path).split("\n")
    gives = rf"(?<![\w.>])(?:this->)?{re.escape(name)}\s*(?:(?::\s*\w+\s*)?(?:[-+*/%|&^]{{0,2}}|<<|>>)=(?!=)|\+\+|--|[{{(])"
    return sum(setting not in lines[code.count("\n", 0, one.start())]
               for one in re.finditer(rf"{gives}|(?:\+\+|--)\s*(?:this->)?{re.escape(name)}\b", code))


def _bare(written: str) -> bool | int | float:
    if written.lower() in ("true", "false"):
        return written.lower() == "true"
    number = written.rstrip("fFlLuU")
    return int(number) if re.fullmatch(r"[-+]?\d+", number) else float(number)


def _stands(value, files: tuple[str, ...], folder: Path) -> bool:
    """Whether a value that came without a line is written in one of the files that were asked about."""
    texts = _texts(files, folder)
    return value_stands(value, [one["quote"] for one in texts]) and _written({"value": value, "sources": texts})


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
