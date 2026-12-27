"""Drafts the text that tells a robot's agent about its body. It is only a draft until a person approves it.

The model gets the checked facts and nothing else. A program then looks at every number in the text: one that stands in
no fact sends the draft back.
"""

import math
import re

from hive_common.model_types import ModelAsk

from .code_readers import Asker, first_error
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
    "two three four five six seven eight nine ten eleven twelve".split(), 2)}  # "one" is mostly no number


def writer_question(facts: list[dict], wrong: str = "") -> ModelAsk:
    rows = "\n".join(f"{fact['id']} = {fact['value']} {fact.get('unit', '')}".rstrip() for fact in facts)
    text = f"FACTS:\n{rows}" + (f"\n\nYour last draft was refused: {wrong} Write it again." if wrong else "")
    return ModelAsk(job=WRITER, schema=FORM, max_output=MAX_OUTPUT, prompt_version=VERSION,
                    messages=[{"role": "system", "content": RULES}, {"role": "user", "content": text}])


def without_a_fact(text: str, facts: list[dict]) -> list[str]:
    """The numbers in a text that stand in no fact. A name with a digit, such as can0, has to stand there as a whole."""
    known = {word for fact in facts for word in _words(f"{fact['id']} {fact['value']} {fact.get('unit', '')}")}
    numbers = [number for word in known if (number := _number(word)) is not None]
    wrong = []
    for word in _words(text):
        number = _number(word)
        if number is None:
            fits = word in known or not re.search(r"\d", word)
        else:
            fits = any(math.isclose(number, other, rel_tol=1e-9) for other in numbers)
        if not fits:
            wrong.append(word)
    return wrong


def names(text: str, fact: dict) -> bool:
    """Whether a text has the value of a fact."""
    if isinstance(fact["value"], str):
        return fact["value"] in text
    return any(math.isclose(fact["value"], number, rel_tol=1e-9) for word in _words(text)
               if (number := _number(word)) is not None)


def _words(text: str) -> list[str]:
    return [word.rstrip(".,:;") for word in re.findall(r"-?[\w./:]*\w[\w./:^]*", text)]


def _number(word: str) -> float | None:
    if re.fullmatch(r"-?(\d+\.?\d*|\.\d+)", word):
        return float(word)
    return NUMBER_WORDS.get(word.lower())


async def draft(asker: Asker, facts: list[dict]) -> dict:
    """A draft in which every number is a fact, or the reason why there is none."""
    if not facts:
        return {"text": None, "why": "There is no checked fact to write about."}
    wrong = ""
    for _ in range(DRAFTS):
        answer = await asker.ask(writer_question(facts, wrong))
        if answer.data is None or first_error(answer.data, FORM):
            wrong = answer.reason or first_error(answer.data, FORM)
        elif numbers := without_a_fact(answer.data["text"], facts):
            wrong = f"No fact has {', '.join(numbers)}."
        else:
            return {"text": answer.data["text"], "why": "It waits for the approval of a person."}
    return {"text": None, "why": f"{DRAFTS} drafts were refused. The last one: {wrong}"}
