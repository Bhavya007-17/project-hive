import json

import pytest

from hive_common import model_wire as wire
from hive_common.model_types import ModelAsk

PICTURE = "data:image/jpeg;base64,AAAA"
FORM = {"type": "object", "properties": {"tool": {"type": "string"}}}
MESSAGES = [
    {"role": "system", "content": "RULES"},
    {"role": "user", "content": [{"type": "text", "text": "Is it held?"},
                                 {"type": "image_url", "image_url": {"url": PICTURE}}]},
]


def chunk(text=None, finish=None, **over):
    return "data: " + json.dumps({"choices": [{"delta": {"content": text}, "finish_reason": finish}]} | over)


def read(*lines):
    reader = wire.StreamReader()
    for line in lines:
        reader.feed(line)
    return reader


def test_chat_body_asks_for_a_stream_and_the_form():
    ask = ModelAsk("planner", MESSAGES, FORM, temperature=0.2, max_output=16000)
    body = wire.chat_body("example-model", ask, None, json_schema=True)
    assert body["model"] == "example-model" and body["stream"] is True
    assert body["temperature"] == 0.2 and body["max_tokens"] == 16000
    assert body["response_format"]["json_schema"]["schema"] == FORM
    assert body["messages"] == MESSAGES
    assert "reasoning_effort" not in body
    assert wire.chat_body("m", ask, "high", json_schema=True)["reasoning_effort"] == "high"


def test_without_json_schema_the_form_stands_in_the_prompt():
    ask = ModelAsk("planner", MESSAGES, FORM)
    body = wire.chat_body("m", ask, None, json_schema=False)
    assert body["response_format"] == {"type": "json_object"}
    assert body["messages"][0]["content"].startswith("RULES")
    assert json.dumps(FORM) in body["messages"][0]["content"]
    assert body["messages"][1] == MESSAGES[1]
    assert MESSAGES[0]["content"] == "RULES"  # the question of the caller is untouched
    alone = wire.chat_body("m", ModelAsk("planner", MESSAGES[1:], FORM), None, json_schema=False)
    assert [m["role"] for m in alone["messages"]] == ["system", "user"]


def test_free_text_asks_for_no_form():
    assert "response_format" not in wire.chat_body("m", ModelAsk("look", MESSAGES), None, json_schema=True)


def test_decision_body_has_the_question_and_the_pictures():
    body = wire.decision_body("d3-mini", ModelAsk("veto", MESSAGES))
    assert body == {"model": "d3-mini", "state": "RULES", "images": [PICTURE],
                    "questions": {"check": {"type": "noul", "instructions": "Is it held?"}}}
    assert wire.decision_body("d3-mini", ModelAsk("veto", MESSAGES[1:]))["state"] == wire.NO_STATE


@pytest.mark.parametrize("score, read_as", [(0.94, 0.94), (0, 0.0), (1, 1.0), (1.2, None), (-0.1, None), (True, None),
                                            ("0.9", None), (float("nan"), None), (None, None)])
def test_read_decision(score, read_as):
    assert wire.read_decision({"answers": {"check": {"type": "noul", "noul": score}}}) == read_as


@pytest.mark.parametrize("data", [None, [], {}, {"answers": None}, {"answers": {"check": 3}}])
def test_a_decision_without_a_number(data):
    assert wire.read_decision(data) is None


def test_stream_in_pieces():
    reader = read(": ping", "", chunk('{"tool"', model="m-1214"), "event: x", chunk(': "pick"}'), chunk(None, "stop"),
                  'data:{"choices": [], "usage": {"prompt_tokens": 7}}')
    assert reader.text == '{"tool": "pick"}'
    assert reader.model_ran == "m-1214" and reader.usage == {"prompt_tokens": 7}
    assert reader.done and not reader.cut and not reader.ended
    reader.feed("data: [DONE]")
    assert reader.ended


def test_a_cut_stream_and_a_broken_one():
    assert read(chunk("half", "length")).cut
    assert not read(chunk("half")).done
    broken = read(chunk("half"), 'data: {"error": {"message": "model crashed"}}', "data: [DONE]")
    assert not broken.done and broken.error == "model crashed"
    assert not read(chunk("half"), "data: {not json", "data: [DONE]").done


@pytest.mark.parametrize("data", ['{"choices": [null]}', '{"choices": 5}', '{"choices": ["x"]}', '{"choices": {"a": 1}}',
                                  '{"choices": [{"delta": "x"}]}', '{"choices": [{"delta": [1]}]}'])
def test_a_piece_in_another_form_breaks_the_stream(data):
    broken = read(chunk("half"), "data: " + data, "data: [DONE]")
    assert "form" in broken.error and not broken.done


@pytest.mark.parametrize("text, data", [
    ('{"a": 1}', {"a": 1}),
    ('Here it is:\n```json\n{"a": {"b": 2}}\n```\nDone.', {"a": {"b": 2}}),
    ('<think>maybe {"a": 0}</think>\n{"a": 1}', {"a": 1}),
    ("no json", None), ('{"a": ', None), ('[{"a": 1}]', None), ('{"a": NaN}', None), ("", None),
    ('{"a": 1e999}', None), ('{"a": "\\ud83d"}', None), ('{"a": ' * 100_000, None),
])
def test_read_json(text, data):
    assert wire.read_json(text) == data


@pytest.mark.parametrize("body, words", [
    ({"error": {"message": "gone"}}, "gone"), ({"error": {"reason": "user_concurrent"}}, "user_concurrent"),
    ({"error": "plain"}, "plain"), ({"message": "m"}, "m"), ({"detail": "d"}, "d"), ({"detail": [1]}, ""), ([], ""),
])
def test_error_text(body, words):
    assert wire.error_text(body) == words


@pytest.mark.parametrize("header, body, seconds", [
    ("3", None, 3.0), (None, {"error": {"retry_after_s": 12}}, 12.0), ("Wed, 21 Oct 2026 07:28:00 GMT", {}, None),
    ("0", None, None), ("nan", None, None), ("inf", None, None), (None, {"error": "x"}, None),
    (None, {"error": {"retry_after_s": 10**400}}, None),
])
def test_retry_after(header, body, seconds):
    assert wire.retry_after(header, body) == seconds


def test_tokens_keeps_only_what_the_service_counted():
    usage = {"prompt_tokens": 10, "completion_tokens": 5, "completion_tokens_details": {"reasoning_tokens": 3}, "cost": 0.01}
    assert wire.tokens(usage) == {"tokens_in": 10, "tokens_out": 5, "tokens_thinking": 3, "cost_usd": 0.01}
    assert wire.tokens({"prompt_tokens": None, "completion_tokens": -1, "completion_tokens_details": None}) == {}
    assert wire.tokens({"cost": float("inf")}) == wire.tokens({"cost": float("nan")}) == {}


def test_clean_takes_out_keys_and_cuts():
    text = wire.clean("Key hokie-secret-1 is bad.\nAuthorization: Bearer abc.def and sk-live12345", ["hokie-secret-1"])
    assert text == "Key [key] is bad. Authorization: [key] and [key]"
    assert len(wire.clean("x" * 1000, [])) == wire.ERROR_CHARS
