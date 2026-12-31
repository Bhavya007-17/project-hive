"""A thin client that shows what a model service really sends, with times. Hive itself talks through ModelClient.

It never tries a call again and hides nothing: a refusal comes back as a `Call` with its status and words.
"""

import json
import time
from collections.abc import Iterator
from dataclasses import dataclass, field

import httpx
from hive_common.model_slots import Keys

WAIT_S = 1800  # the campus page tells clients to wait up to 30 minutes
CONNECT_S = 10  # guess


@dataclass
class Call:
    """One call. The seconds count from the moment it was sent; None means that it never came."""

    status: int | None = None
    error: str = ""
    first_s: float | None = None  # first token of any kind
    first_answer_s: float | None = None  # first token that is not thinking
    total_s: float = 0.0
    text: str = ""
    thinking: str = ""
    thinking_field: str | None = None  # the name under which the service sends the thinking
    tools: list[dict] = field(default_factory=list)  # id, name and arguments (text, as it came)
    finish: str | None = None
    usage: dict = field(default_factory=dict)
    data: dict = field(default_factory=dict)  # the whole answer when it was not streamed

    @property
    def good(self) -> bool:
        return self.status == 200 and not self.error


class RawClient:
    def __init__(self, endpoint: str, keys: Keys) -> None:
        self.endpoint, self._keys = endpoint.removesuffix("/"), keys
        # The key goes only to its own address: no proxy or .netrc of the environment, and no redirect.
        self._http = httpx.Client(timeout=httpx.Timeout(WAIT_S, connect=CONNECT_S), trust_env=False, follow_redirects=False)

    def close(self) -> None:
        self._http.close()

    def models(self) -> Call:
        return self._call("GET", "/models", None, _whole)

    def chat(self, body: dict) -> Call:
        if body.get("stream"):
            return self._call("POST", "/chat/completions", body, _chat_stream)
        return self._call("POST", "/chat/completions", body, _chat_whole)

    def messages(self, body: dict) -> Call:
        """The Anthropic form, streamed. The campus page shows it with the key in `x-api-key`."""
        key = self._keys.header(self.endpoint)["Authorization"].removeprefix("Bearer ")
        return self._call("POST", "/messages", body | {"stream": True}, _message_stream, {"x-api-key": key})

    def decide(self, body: dict) -> Call:
        return self._call("POST", "/systemone", body, _whole)

    def _call(self, method: str, path: str, body: dict | None, read, headers: dict | None = None) -> Call:
        call, start = Call(), time.perf_counter()
        headers = headers or self._keys.header(self.endpoint)
        try:
            with self._http.stream(method, self.endpoint + path, json=body, headers=headers) as response:
                call.status = response.status_code
                if response.status_code != 200:
                    words = response.read().decode("utf-8", "replace")
                    call.error = self._keys.clean(words or f"HTTP {response.status_code} {response.reason_phrase}")
                else:
                    read(call, response, lambda: time.perf_counter() - start)
        except httpx.HTTPError as wrong:
            call.error = self._keys.clean(f"{type(wrong).__name__}: {wrong}")
        except (ValueError, KeyError, TypeError, AttributeError, IndexError) as wrong:
            call.error = self._keys.clean(f"The answer does not have the expected form: {type(wrong).__name__}: {wrong}")
        call.total_s = time.perf_counter() - start
        return call


def _whole(call: Call, response: httpx.Response, clock) -> None:
    call.data = json.loads(response.read())
    call.usage = call.data.get("usage") or {}


def _chat_whole(call: Call, response: httpx.Response, clock) -> None:
    _whole(call, response, clock)
    choice = call.data["choices"][0]
    message, call.finish = choice["message"], choice.get("finish_reason")
    call.text = message.get("content") or ""
    _thinking(call, message)
    call.tools = [{"id": t["id"], **{k: t["function"][k] for k in ("name", "arguments")}}
                  for t in message.get("tool_calls") or []]


def _chat_stream(call: Call, response: httpx.Response, clock) -> None:
    ended = False
    for event in _events(response):
        if event == "[DONE]":
            ended = True
            break
        if event.get("error"):
            raise ValueError(f"error in the stream: {event['error']}")
        call.usage = event.get("usage") or call.usage
        for choice in event.get("choices") or []:  # the first event can be a list of sources without choices
            delta = choice.get("delta") or {}
            call.finish = choice.get("finish_reason") or call.finish
            if _thinking(call, delta):
                call.first_s = call.first_s or clock()
            if delta.get("content") or delta.get("tool_calls"):
                call.first_s = call.first_s or clock()
                call.first_answer_s = call.first_answer_s or clock()
            call.text += delta.get("content") or ""
            for piece in delta.get("tool_calls") or []:
                _add_tool(call.tools, piece)
    if not ended and call.finish is None:
        raise ValueError("the stream stopped before its end")


def _thinking(call: Call, part: dict) -> bool:
    for name in ("reasoning_content", "reasoning"):
        if isinstance(part.get(name), str) and part[name]:
            call.thinking, call.thinking_field = call.thinking + part[name], name
            return True
    return False


def _add_tool(tools: list[dict], piece: dict) -> None:
    at = piece.get("index", 0)
    while len(tools) <= at:
        tools.append({"id": "", "name": "", "arguments": ""})
    function = piece.get("function") or {}
    tools[at]["id"] = piece.get("id") or tools[at]["id"]
    tools[at]["name"] = function.get("name") or tools[at]["name"]
    tools[at]["arguments"] += function.get("arguments") or ""


def _message_stream(call: Call, response: httpx.Response, clock) -> None:
    for event in _events(response):
        kind = event.get("type")
        if kind == "error":
            raise ValueError(f"error in the stream: {event.get('error')}")
        if kind == "message_start":
            call.usage = event["message"].get("usage") or {}
        elif kind == "content_block_start" and event["content_block"]["type"] == "tool_use":
            call.tools.append({"id": event["content_block"]["id"], "name": event["content_block"]["name"], "arguments": ""})
            call.first_s = call.first_s or clock()
            call.first_answer_s = call.first_answer_s or clock()
        elif kind == "content_block_delta":
            delta = event["delta"]
            call.first_s = call.first_s or clock()
            if delta["type"] == "thinking_delta":
                call.thinking += delta["thinking"]
            elif delta["type"] == "text_delta":
                call.text += delta["text"]
                call.first_answer_s = call.first_answer_s or clock()
            elif delta["type"] == "input_json_delta":
                call.tools[-1]["arguments"] += delta["partial_json"]
        elif kind == "message_delta":
            call.finish = event["delta"].get("stop_reason")
            call.usage = call.usage | (event.get("usage") or {})
        elif kind == "message_stop":
            return
    raise ValueError("the stream stopped before its end")


def _events(response: httpx.Response) -> Iterator[dict | str]:
    for line in response.iter_lines():
        if line.startswith("data:"):
            data = line.removeprefix("data:").strip()
            yield data if data == "[DONE]" else json.loads(data)
