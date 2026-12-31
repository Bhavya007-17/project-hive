"""Drafts the text that tells a robot's agent about its body. It is only a draft until a person approves it.

The model gets the checked facts and nothing else. A program then looks at every number in the text: one that stands in
no fact, or with another unit there, sends the draft back.
"""

import math
import re
from functools import lru_cache

from hive_common import pages
from hive_common.model_types import ModelAsk

from .code_readers import Asker
from .decide import form_error
from .decide import MAX_OUTPUT

WRITER = "prompt_writer"
VERSION = "body prompt@1"
PROMPT_CHARS = 3000  # hive.package/v1, body_prompt
DRAFTS = 3  # guess
FORM = {"type": "object", "additionalProperties": False, "required": ["text"], "properties": {
    "text": {"type": "string", "minLength": 1, "maxLength": PROMPT_CHARS}}}
RULES = f"""\
You write the text that tells the AI on board of a robot what body it has. You get a list of checked facts.

1. Use only these facts. Leave out what they do not say, also when it seems clear. Never add a number, a part, a \
skill or advice.
2. Write every name and every number exactly as the fact has it, with its unit. Do not convert, round or count.
3. Write in plain English to the robot itself ("You ..."), in short sentences, at most {PROMPT_CHARS} characters."""
NUMBER_WORDS = {word: number for number, word in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve".split())}
OTHER_NUMBER_WORDS = set(  # they never stand in a fact, so a text with one of them is refused
    "thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety "
    "hundred hundreds thousand thousands million dozen half quarter twice double triple".split())
OTHER_UNITS = set(  # not in any fact, so a number with one of them is no fact
    "mm cm km ft inch inches g lb lbs ms min h V A W Nm rpm deg mph % ° meter meters metre metres centimeters kilometers "
    "feet second seconds minutes hours hertz kilogram kilograms kilos grams pounds newtons radians degrees volts amps "
    "watts percent pixels".split())
WORD = re.compile(r"-?[\w./:]*\w[\w./:^*·%°]*")
UNIT = re.compile(r"[ \t\u00a0]*-?([^\s,;()!?\d][^\s,;()!?]*)")  # what follows a number


def writer_question(facts: list[dict], number: int = 1, wrong: str = "") -> ModelAsk:
    """The number of the draft stands in the question, so that a kept answer is never taken for a new draft."""
    rows = "\n".join(f"{fact['id']} = {fact['value']} {fact.get('unit', '')}".rstrip() for fact in facts)
    text = f"FACTS:\n{rows}" + (
        f"\n\nYour last draft was refused: {wrong} Write draft {number} of {DRAFTS}." if wrong else "")
    return ModelAsk(job=WRITER, schema=FORM, max_output=MAX_OUTPUT, prompt_version=VERSION,
                    messages=[{"role": "system", "content": RULES}, {"role": "user", "content": text}])


def without_a_fact(text: str, facts: list[dict]) -> list[str]:
    """The numbers in a text that stand in no fact with this unit. A name with a digit, such as can0, has to stand there
    as a whole. Two facts with the same unit can still be mixed up: a person reads the text before it is used."""
    known_names = {name for fact in facts for name in (*_names(fact["id"]), *_names(str(fact["value"])))} | _units()
    known = [pair for fact in facts for pair in _pairs(fact)]
    wrong = []
    for word, number, unit in _mentions(text):
        if number is None:
            if word not in known_names:
                wrong.append(word)
        elif not any(_is(pair, number, unit) for pair in known):
            alone = not unit and any(math.isclose(number, other, rel_tol=1e-9) for other, _ in known)
            wrong.append(f"{word} without its unit" if alone else word)
    return wrong


def names(text: str, fact: dict) -> bool:
    """Whether a text has the value of a fact, a number with its unit."""
    if isinstance(fact["value"], str):
        return re.search(rf"(?<![\w/]){re.escape(fact['value'])}(?!\w)", text) is not None
    return any(number is not None and _is(pair, number, unit) for pair in _pairs(fact) for _, number, unit in _mentions(text))


@lru_cache
def _units() -> frozenset[str]:
    """The units of all facts, from the shared list."""
    kinds = (pages.entry("package:fact_kind", kind).get("unit", "") for kind in pages.values("package:fact_kind"))
    return frozenset(_same_form(unit) for units in kinds for unit in units.split(", ") if unit)


def _same_form(unit: str) -> str:
    return unit.rstrip(".:*`\"'_").replace("²", "^2").replace("³", "^3").replace("·", "*")


def _names(text: str) -> list[str]:
    return [word for word, number, _ in _mentions(text) if number is None]


def _pairs(fact: dict) -> list[tuple[float, tuple[str, ...]]]:
    """The numbers of a fact, each with the units that may stand after it."""
    if isinstance(fact["value"], str):
        return [(number, (unit,)) for _, number, unit in _mentions(fact["value"]) if number is not None]
    if isinstance(fact["value"], bool):
        return []
    return [(fact["value"], tuple(fact.get("unit", "").split(", ")))]


def _is(pair: tuple[float, tuple[str, ...]], number: float, unit: str) -> bool:
    return math.isclose(pair[0], number, rel_tol=1e-9) and unit in pair[1]


def _mentions(text: str) -> list[tuple[str, float | None, str]]:
    """Every number of a text with its unit, and every name that has a digit in it (its number is None)."""
    found, at = [], 0
    while word := WORD.search(text, at):
        at = word.end()
        told = word[0].rstrip(".,:;*")
        digits = re.match(r"-?(?:\d+(?:\.\d+)?|\.\d+)", told)
        spelled = told.lower().lstrip("-")
        if digits:
            number, glued = float(digits[0]), _same_form(told[digits.end():])
            after = None if glued else UNIT.match(text, word.start() + len(told))
            unit = glued or (_same_form(after[1]) if after else "")
            if not glued and unit not in _units() | OTHER_UNITS and "/" not in unit:
                unit = ""  # an ordinary word
            found.append((told if glued or not unit else f"{told} {unit}", number, unit))
        elif spelled in NUMBER_WORDS:
            after = UNIT.match(text, word.start() + len(told))
            unit = _same_form(after[1]) if after else ""
            unit = unit if unit in _units() | OTHER_UNITS else ""
            if unit or spelled != "one":  # "one" alone is mostly no number
                found.append((f"{told} {unit}".strip(), float(NUMBER_WORDS[spelled]), unit))
        elif spelled in OTHER_NUMBER_WORDS or re.search(r"\d", told):
            found.append((told, None, ""))
    return found


async def draft(asker: Asker, facts: list[dict]) -> dict:
    """A draft in which every number is a fact, or the reason why there is none."""
    if not facts:
        return {"text": None, "why": "There is no checked fact to write about."}
    wrong = ""
    for number in range(1, DRAFTS + 1):
        answer = await asker.ask(writer_question(facts, number, wrong))
        if problem := answer.reason or form_error(answer, FORM):
            wrong = problem
        elif numbers := without_a_fact(answer.data["text"], facts):
            wrong = f"No fact has {', '.join(numbers)}."
        else:
            return {"text": answer.data["text"], "why": "It waits for the approval of a person."}
    return {"text": None, "why": f"{DRAFTS} drafts were refused. The last one: {wrong}"}
