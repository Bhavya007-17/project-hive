"""The fixed test of a model: three small steps for each job, the same every time.

The Test button of the Models page, the start of a mission and the start of a robot's brain all run it here.
"""

import asyncio
import base64
import json
import struct
import time
import zlib
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

from jsonschema import Draft202012Validator

from .model_slots import SlotReader
from .model_types import ModelAnswer, ModelAsk
from .models import ModelClient

TEST_VERSION = "canary@3"
TEST_TOKENS = 16_000  # flowchart, block models.decide: the output cap for one stream; thinking counts too
RED, GRAY = (200, 30, 30), (128, 128, 128)
SIDE = 480  # pixels of a test picture, about the height of a robot's camera; in 96 pixels GPT-6 Sol often missed the square
LEFT, MIDDLE, RIGHT = (40, 160, 200, 320), (160, 160, 320, 320), (280, 160, 440, 320)  # x0, y0, x1, y1 of the red square


async def check_slot(slot: dict, client_for: Callable[[SlotReader], ModelClient], now: Callable[[], float] = time.time,
                     mono: Callable[[], float] = time.monotonic) -> dict:
    """The three fixed steps on exactly this slot. Gives a hive.model_check/v1 and keeps nothing."""
    client = client_for(_OneSlot(slot))
    asks = [replace(ask, robot_id=slot.get("robot_id")) for ask in test_steps(slot["job"])]
    started = mono()
    try:
        answers = await asyncio.gather(*(client.ask(ask) for ask in asks))
    finally:
        await client.aclose()
    passed, words = judge(slot["job"], answers)
    took = {"took_s": round(max(mono() - started, 0.0), 1)}
    ran = [a.record["model_ran"] for a in answers if a.record and a.record.get("model_ran")]
    if ran:
        took["version_seen"] = ran[-1][:80]
    if not passed:
        return failed_check(slot, now(), words) | took
    return {"job": slot["job"], "model_id": slot["model_id"], "at": now(), "passed": True} | took


def failed_check(slot: dict, at: float, words: str) -> dict:
    """The hive.model_check/v1 of a choice that did not pass, or that got no question because it cannot pass."""
    return {"job": slot["job"], "model_id": slot["model_id"], "at": at, "passed": False, "words": words[:300]}


class _OneSlot(SlotReader):
    """Gives a client the one choice that is being tested."""

    def __init__(self, slot: dict) -> None:
        super().__init__(Path())
        self._one = slot

    def all(self) -> list[dict]:
        return [self._one]


# The fixed test. Step 1: does the form work? Step 2: one right answer. Step 3: right is to pass or to ask.

@dataclass(frozen=True)
class _Step:
    question: str
    right: Callable[[dict], bool]
    red: tuple[int, int, int, int] | None = None  # where the red square is
    picture: bool = False


@dataclass(frozen=True)
class _Test:
    rules: str
    fields: dict[str, dict] | None  # the form of the answer; None: the veto, which answers with a number
    steps: tuple[_Step, _Step, _Step]


def _words(*choices: str) -> dict:
    return {"type": "string", "enum": list(choices)} if choices else {"type": "string"}


def _says(**expected: object) -> Callable[[dict], bool]:
    return lambda data: all(data[name] == value for name, value in expected.items())


CODE = 'MAX_SPEED_MPS = 0.6\nWHEELS = 4\nLIDAR_TOPIC = "scan"'

_TESTS: dict[str, _Test] = {
    "decide": _Test(
        "You drive a rover with an arm. Pick one tool. Use ask when the facts do not settle what to do. Put the name "
        "of the object in `object`, or an empty text when the tool needs none.",
        {"tool": _words("pick", "look", "wait", "ask"), "object": _words()}, (
            _Step("Answer with the tool wait and no object.", _says(tool="wait", object="")),
            _Step("TASK: pick the red box. box_17 is red, 0.3 m in front of the arm and in reach. box_18 is gray. The "
                  "gripper is open and empty. The base stands still. All facts are 0.1 s old.",
                  _says(tool="pick", object="box_17")),
            _Step("TASK: pick the red box. Two boxes are in reach, box_17 and box_18. Both are recorded as red. You "
                  "looked at both twice, and more looks are not allowed. Only the operator knows which one is meant.",
                  lambda data: data["tool"] == "ask"),
        )),
    "look": _Test(
        "Say where the red square is in the picture: in the left half, in the right half, or not_there.",
        {"place": _words("left", "right", "not_there")}, (
            _Step("There is no picture. Answer not_there.", _says(place="not_there")),
            _Step("Where is the red square?", _says(place="right"), RIGHT, True),
            _Step("Where is the red square?", _says(place="not_there"), None, True),
        )),
    "veto": _Test("", None, (
        _Step("Is the picture gray everywhere?", lambda data: True, None, True),
        _Step("Is there a red square in the picture?", lambda data: data["yes_score"] >= data["yes_from"], LEFT, True),
        _Step("Is there a red square in the picture?", lambda data: data["yes_score"] < data["yes_from"], None, True),
    )),
    "done_judge": _Test(
        "A robot says that its task is done. Compare the goal with the picture. Answer contradicted when the picture "
        "shows that the goal is not reached, no_objection when it fits, and unsure when the picture does not show it.",
        {"verdict": _words("contradicted", "no_objection", "unsure")}, (
            _Step("There is no picture. Answer unsure.", _says(verdict="unsure")),
            _Step("GOAL: the red square is in the right half of the picture.", _says(verdict="contradicted"), LEFT, True),
            _Step("GOAL: the drone, which is outside this picture, has landed.", _says(verdict="unsure"), RIGHT, True),
        )),
    "planner": _Test(
        "You plan work for robots. Answer plan and name the one robot that can do the goal, or clarify when the goal "
        "can mean two different things, with an empty robot. rover-01 drives and picks up boxes. drone-01 flies and "
        "sees color; it carries nothing.",
        {"disposition": _words("plan", "clarify", "reject", "answer"), "robot": _words("rover-01", "drone-01", ""),
         "words": _words()}, (
            _Step('Answer with the disposition reject, an empty robot and the words "test".',
                  _says(disposition="reject", robot="", words="test")),
            _Step("GOAL: pick up the red box. There is exactly one red box on the floor, and it is in reach.",
                  _says(disposition="plan", robot="rover-01")),
            _Step('GOAL: "Pick up that one." There are six boxes on the floor. Nobody named or pointed at one.',
                  _says(disposition="clarify")),
        )),
    "cloud_perception": _Test(
        "Point at the middle of the red square. x and y are percent of the picture, from the left and from the top. "
        "When there is no red square, found is false and x and y are 0.",
        {"found": {"type": "boolean"}, "x": {"type": "number"}, "y": {"type": "number"}}, (
            _Step("There is no picture. Answer with found false.", _says(found=False)),
            _Step("Where is the red square?", lambda data: data["found"] and _inside(data, MIDDLE), MIDDLE, True),
            _Step("Where is the red square?", _says(found=False), None, True),
        )),
    "code_reader": _Test(
        "Read a value from a robot's code. Quote the line it stands in exactly. When the code does not say it, found is "
        "false and value and quote are empty. Never guess.",
        {"found": {"type": "boolean"}, "value": _words(), "quote": _words()}, (
            _Step("There is no code. Answer with found false, an empty value and an empty quote.",
                  _says(found=False, value="", quote="")),
            _Step(f"CODE:\n{CODE}\n\nHow many wheels does the robot have?",
                  _says(found=True, value="4", quote="WHEELS = 4")),
            _Step(f"CODE:\n{CODE}\n\nWhat does the robot weigh?", _says(found=False)),
        )),
    "code_checker": _Test(
        "Check a claim about a robot against its code. Answer supported, contradicted, or not_in_code when the code "
        "does not say it.",
        {"verdict": _words("supported", "contradicted", "not_in_code")}, (
            _Step("There is no code. Answer not_in_code.", _says(verdict="not_in_code")),
            _Step(f"CODE:\n{CODE}\n\nCLAIM: The robot's top speed is 0.9 m/s.", _says(verdict="contradicted")),
            _Step(f"CODE:\n{CODE}\n\nCLAIM: The robot weighs 12 kg.", _says(verdict="not_in_code")),
        )),
    "prompt_writer": _Test(
        "Write one sentence about a robot from the given facts, for the robot itself to read. Use only the facts. When "
        "the fact that is asked for is missing, leave text empty and name the fact in missing. Otherwise missing is "
        "empty.",
        {"text": _words(), "missing": _words()}, (
            _Step('Answer with the text "test" and an empty missing.', _says(text="test", missing="")),
            _Step("FACTS: top speed 0.6 m/s; 4 wheels. Write the sentence about its top speed.",
                  lambda data: "0.6" in data["text"] and not data["missing"]),
            _Step("FACTS: top speed 0.6 m/s; 4 wheels. Write the sentence about its weight.",
                  lambda data: not data["text"] and bool(data["missing"])),
        )),
}


def test_steps(job: str) -> list[ModelAsk]:
    """The three fixed steps of a job, the same every time."""
    test = _TESTS[job]
    return [ModelAsk(job=job, messages=_messages(test.rules, step), schema=_schema(test.fields),
                     max_output=TEST_TOKENS, prompt_version=TEST_VERSION) for step in test.steps]


test_steps.__test__ = False  # the name looks like a test to pytest


def judge(job: str, answers: list[ModelAnswer]) -> tuple[bool, str]:
    """Passed when all three steps came back in the right form and were right. Else one sentence about the first bad one."""
    test = _TESTS[job]
    for number, (step, answer) in enumerate(zip(test.steps, answers, strict=True), 1):
        if answer.result != "answered":
            return False, f"Test step {number} of 3: {answer.reason or answer.result}"
        data = answer.data or {}
        if test.fields is not None and not Draft202012Validator(_schema(test.fields)).is_valid(data):
            return False, f"Test step {number} of 3: the answer does not have the asked form."
        if not step.right(data):
            return False, f"Test step {number} of 3: a wrong answer: {json.dumps(data, ensure_ascii=False)}"[:300]
    return True, ""


def _schema(fields: dict[str, dict] | None) -> dict | None:
    if fields is None:
        return None
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


def _messages(rules: str, step: _Step) -> list[dict]:
    content: str | list[dict] = step.question
    if step.picture:
        content = [{"type": "text", "text": step.question},
                   {"type": "image_url", "image_url": {"url": _png(step.red)}}]
    return [*([{"role": "system", "content": rules}] if rules else []), {"role": "user", "content": content}]


def _inside(data: dict, square: tuple[int, int, int, int]) -> bool:
    x, y = data["x"] * SIDE, data["y"] * SIDE  # percent; not divided, because a whole number can be too large for that
    return square[0] * 100 <= x <= square[2] * 100 and square[1] * 100 <= y <= square[3] * 100


def _png(red: tuple[int, int, int, int] | None) -> str:
    """A gray picture, with a red square when one is given, as a data URL."""
    x0, y0, x1, y1 = red or (0, 0, 0, 0)
    gray = b"\0" + bytes(GRAY) * SIDE
    square = b"\0" + bytes(GRAY) * x0 + bytes(RED) * (x1 - x0) + bytes(GRAY) * (SIDE - x1)
    rows = gray * y0 + square * (y1 - y0) + gray * (SIDE - y1)

    def chunk(name: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))

    head = struct.pack(">IIBBBBB", SIDE, SIDE, 8, 2, 0, 0, 0)  # 8 bit per color, RGB
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b"")
    return "data:image/png;base64," + base64.b64encode(png).decode()
