"""The two addresses, the free key check and what a refused key means."""

import json

import httpx
import pytest

from hive_common import model_services, model_wire
from hive_common.model_slots import Keys

ARC, SECRET = model_services.CAMPUS_URL, "test-key-91ab"
VPN_WORDS = "API access is restricted to the VT Campus VPN. Please connect to the VPN and retry."


@pytest.mark.parametrize("status, text, sentence", [
    (403, VPN_WORDS, "The VT Campus VPN is off"),
    (401, "Your session has expired", "is wrong or switched off"),
    (403, "Use of API keys is not enabled for this account.", "is wrong or switched off"),
    (401, VPN_WORDS, "is wrong or switched off"),  # only a 403 means the VPN
    (403, "The specified model is not allowed for this subscription.", "may not use this model"),  # HokieAI
])
def test_what_a_refused_key_means(status, text, sentence):
    said = model_wire.key_refusal(ARC, status, text)
    assert sentence in said and text in said


def check(handler, keys=None):
    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return model_services.key_problem(http, keys or Keys({ARC: SECRET}), ARC)


async def test_the_check_asks_the_model_list_with_the_key():
    asked = []

    def handler(request):
        asked.append((request.method, str(request.url), request.headers["authorization"]))
        return httpx.Response(200, json={"data": []})

    assert await check(handler) is None
    assert asked == [("GET", f"{ARC}/models", f"Bearer {SECRET}")]


async def test_a_refused_key_is_said_without_the_key():
    said = await check(lambda request: httpx.Response(403, json={"detail": f"{VPN_WORDS} {SECRET}"}))
    assert said.startswith("The VT Campus VPN is off") and SECRET not in said and len(said) <= 300


@pytest.mark.parametrize("answer", [
    httpx.Response(503, text="closed"), httpx.Response(404), httpx.ConnectError("no route"),
    httpx.Response(403),  # HokieAI's answer to a good key: it does not give out its model list
])
async def test_an_answer_that_says_nothing_about_the_key_is_only_logged(answer, caplog):
    def handler(request):
        if isinstance(answer, Exception):
            raise answer
        return answer

    assert await check(handler) is None
    assert "was not checked" in caplog.text


async def test_no_key_no_call():
    def handler(request):
        raise AssertionError("nothing is sent without a key")

    assert await check(handler, Keys()) is None


def test_the_hokieai_address_comes_from_the_settings_file(tmp_path):
    assert model_services.hokieai_url(tmp_path) == ""
    file = tmp_path / ".config" / "hive" / "hokieai.json"
    file.parent.mkdir(parents=True)
    for shown in ("https://h.example", "https://h.example/"):
        file.write_text(json.dumps({"endpoint": shown}), "utf-8")
        assert model_services.hokieai_url(tmp_path) == "https://h.example/openai/v1"


@pytest.mark.parametrize("content", [
    "not json", "[]", '{"endpoint": 5}', '{"endpoint": "ftp://h"}', '{"endpoint": "http://h.example"}',
    '{"endpoint": "https://a b"}', "{}", '{"endpoint": "https://h.example/openai/v1"}', '{"endpoint": "https://h.example?a=b"}',
    '{"endpoint": "https://h.example/#a"}',
])
def test_a_settings_file_that_cannot_be_used_is_refused(tmp_path, content):
    file = tmp_path / ".config" / "hive" / "hokieai.json"
    file.parent.mkdir(parents=True)
    file.write_text(content, "utf-8")
    with pytest.raises(ValueError, match="hokieai.json"):
        model_services.hokieai_url(tmp_path)


def test_a_service_on_this_computer_may_be_plain_http(tmp_path):
    file = tmp_path / ".config" / "hive" / "hokieai.json"
    file.parent.mkdir(parents=True)
    file.write_text('{"endpoint": "http://127.0.0.1:8791"}', "utf-8")
    assert model_services.hokieai_url(tmp_path) == "http://127.0.0.1:8791/openai/v1"


@pytest.mark.parametrize("address", [
    "https://h.example:port", "https://h.example:99999", "http://localhost:x@evil.example",
    "http://localhost:1@evil.example", "https://me@h.example", "https://:secret@h.example", "https://",
    model_services.CAMPUS_URL, model_services.CAMPUS_URL + "/", "https://LLM-API.arc.vt.edu./",
])
def test_an_address_that_must_not_get_the_hokieai_key_is_refused(tmp_path, address):
    file = tmp_path / ".config" / "hive" / "hokieai.json"
    file.parent.mkdir(parents=True)
    file.write_text(json.dumps({"endpoint": address}), "utf-8")
    with pytest.raises(ValueError, match="hokieai.json"):
        model_services.hokieai_url(tmp_path)


def test_an_address_that_cannot_be_read_is_not_repeated(tmp_path):
    """A key pasted behind the colon would else stand in the error."""
    path = tmp_path / model_services.HOKIEAI_FILE
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"endpoint": "https://h.example:Zq8vK3nT5wLx2RbY9cHd"}), "utf-8")
    with pytest.raises(ValueError, match="cannot be read") as wrong:
        model_services.hokieai_url(tmp_path)
    assert "Zq8vK3nT5wLx2RbY9cHd" not in str(wrong.value)


async def model_list(answer):
    http = httpx.AsyncClient(transport=httpx.MockTransport(lambda request: answer))
    return await model_services.model_list(http, Keys({ARC: SECRET}), ARC)


async def test_the_names_of_the_list_are_read():
    listed = await model_list(httpx.Response(200, json={"data": [{"id": "GLM-5.3"}, {"id": "DeepSeek-V4.1-Flash"}]}))
    assert listed == model_services.ModelList(names=frozenset({"GLM-5.3", "DeepSeek-V4.1-Flash"}))


@pytest.mark.parametrize("answer", [
    httpx.Response(200, text="<html>Sign in</html>"), httpx.Response(200, json={"data": [{"name": "GLM-5.3"}]}),
    httpx.Response(200, json=["GLM-5.3"]), httpx.Response(403), httpx.Response(503, text="closed"),
])
async def test_an_answer_that_is_no_list_says_nothing_about_a_name(answer, caplog):
    assert await model_list(answer) == model_services.ModelList()
    assert "model list" in caplog.text
