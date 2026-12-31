"""Request bodies and answers of the model services. Pure: no network, no clock, no key kept.

Two forms: the OpenAI chat service, streamed, for every job but one; and ARC's decision address for the veto, which
answers a yes-or-no question with a number (https://docs.arc.vt.edu/ai/011_llm_api_arc_vt_edu.html, read 2026-12-25).
"""

import json
import math
import re
from collections.abc import Iterable
from typing import Any

from .model_types import ModelAsk

ERROR_CHARS = 300  # hive.model_check/v1: `words` holds at most 300 characters
MAX_PICTURES = 8  # hive.model_call/v1 and ARC's decision address
NO_STATE = "The evidence is in the pictures."
FORM_WORDS = "Answer with one JSON object that fits this JSON schema, and nothing else:\n"

# Anything that looks like a key or an Authorization header, whoever it belongs to.
_KEY_LIKE = re.compile(r"(?i)\bbearer\s+[^\s\"',}]+|\bsk-[A-Za-z0-9_*.-]{4,}|\bAIza[A-Za-z0-9_-]{10,}")


def texts(messages: Iterable[dict]) -> list[str]:
    """The words of each message, without its pictures."""
    found = []
    for message in messages:
        content = message.get("content") or ""
        if not isinstance(content, str):
            content = "\n".join(part["text"] for part in content if part.get("type") == "text")
        found.append(content)
    return found


def pictures(messages: Iterable[dict]) -> list[str]:
    """The addresses of all pictures, normally data URLs, in the order in which they are sent."""
    return [part["image_url"]["url"] for message in messages if isinstance(message.get("content"), list)
            for part in message["content"] if part.get("type") == "image_url"]


def chat_body(model_id: str, ask: ModelAsk, thinking: str | None, cloud: bool = False) -> dict:
    """One streamed chat request. The form of a JSON answer stands in the prompt, and the caller checks the answer.

    The strict way, `response_format` with `json_schema`, is not used. With it DeepSeek-V4.1-Flash on the campus service
    cut quotes at a double quote and at times wrote empty lines up to the token limit (seen on December 30, 2026).

    `cloud`: GPT-6 Sol at HokieAI refuses `max_tokens` and every temperature but its own (HTTP 400, same day).
    """
    limits = {"max_completion_tokens": ask.max_output} if cloud else {"temperature": ask.temperature, "max_tokens": ask.max_output}
    body: dict[str, Any] = {
        "model": model_id, "messages": list(ask.messages), **limits, "stream": True, "stream_options": {"include_usage": True},
    }
    if thinking:
        body["reasoning_effort"] = thinking
    if ask.schema is not None:
        body["response_format"] = {"type": "json_object"}
        body["messages"] = _with_form(body["messages"], ask.schema)
    return body


def _with_form(messages: list[dict], schema: dict) -> list[dict]:
    """The schema as part of the first message, so that the part in front of the question stays the same each time."""
    form = FORM_WORDS + json.dumps(schema)
    first = messages[0] if messages else {}
    if first.get("role") == "system" and isinstance(first.get("content"), str):
        return [first | {"content": f"{first['content']}\n\n{form}"}, *messages[1:]]
    return [{"role": "system", "content": form}, *messages]


def decision_body(model_id: str, ask: ModelAsk) -> dict:
    """One yes-or-no question for the decision address. The question is the text of the last message."""
    *before, question = texts(ask.messages)
    body: dict[str, Any] = {"model": model_id, "state": "\n\n".join(t for t in before if t) or NO_STATE,
                            "questions": {"check": {"type": "noul", "instructions": question}}}
    if images := pictures(ask.messages):
        body["images"] = images
    return body


def read_decision(data: Any) -> float | None:
    """The model's number for yes, or None when the answer does not hold one between 0 and 1."""
    try:
        score = data["answers"]["check"]["noul"]
    except (KeyError, TypeError):
        return None
    good = isinstance(score, int | float) and not isinstance(score, bool) and 0 <= score <= 1
    return float(score) if good else None


class StreamReader:
    """Reads a streamed chat answer line by line."""

    def __init__(self) -> None:
        self._pieces: list[str] = []
        self.usage: dict = {}
        self.model_ran: str | None = None
        self.finish: str | None = None  # why the model stopped, in the service's word
        self.error: str = ""  # the service broke off inside the stream
        self.ended = False  # the service said that nothing more comes

    @property
    def text(self) -> str:
        return whole("".join(self._pieces))

    @property
    def cut(self) -> bool:
        """The answer stopped at the token limit."""
        return self.finish == "length"

    @property
    def stopped(self) -> bool:
        """The service ended the answer itself, for example its content filter."""
        return self.finish not in (None, "stop", "length")

    @property
    def done(self) -> bool:
        """The answer is complete. A stream that closes before this broke off."""
        return not self.error and (self.ended or self.finish is not None)

    def feed(self, line: str) -> None:
        if not line.startswith("data:"):
            return  # empty lines, comments that keep the connection open, event names
        data = line.removeprefix("data:").strip()
        if data == "[DONE]":
            self.ended = True
            return
        try:
            chunk = json.loads(data)
        except (ValueError, RecursionError):
            chunk = None
        if not isinstance(chunk, dict):
            self.error = "A piece of the answer was not JSON."
        elif chunk.get("error"):
            self.error = error_text(chunk) or "The service reported an error inside its answer."
        else:
            try:
                self._take(chunk)
            except (AttributeError, TypeError):  # choices that are no list of objects
                self.error = "A piece of the answer did not have the form of a chat answer."

    def _take(self, chunk: dict) -> None:
        if isinstance(chunk.get("model"), str) and chunk["model"]:
            self.model_ran = chunk["model"]
        if isinstance(chunk.get("usage"), dict):
            self.usage = chunk["usage"]
        for choice in chunk.get("choices") or []:
            piece = (choice.get("delta") or {}).get("content")
            if isinstance(piece, str):
                self._pieces.append(piece)
            self.finish = choice.get("finish_reason") or self.finish


def whole(text: str) -> str:
    """Joins the two halves of a character that a service sent in two pieces. One half alone cannot be stored: it becomes U+FFFD."""
    return text.encode("utf-16", "surrogatepass").decode("utf-16", "replace")


def read_json(text: str) -> dict | None:
    """The one JSON object in an answer: plain, in a code fence, or after the thinking of the model.

    None when a second one began or a key stands there twice: nobody can say which one the model meant.
    """
    if text.count("</think>") > 1:
        return None
    text = text.rpartition("</think>")[2]
    start = text.find("{")
    if start < 0 or "<think>" in text or text[:start].rstrip().endswith("["):
        return None
    try:
        data, end = json.JSONDecoder(parse_constant=_no_constant, object_pairs_hook=_no_key_twice).raw_decode(text, start)
        if "{" in text[end:] or "}" in text[end:]:
            return None
        json.dumps(data, ensure_ascii=False, allow_nan=False).encode()  # 1e999 and half a character cannot be stored or sent on
    except (ValueError, RecursionError):
        return None
    return data


def _no_key_twice(pairs: list[tuple[str, Any]]) -> dict:
    if len(dict(pairs)) < len(pairs):
        raise ValueError("A key stands there twice.")
    return dict(pairs)


def _no_constant(name: str) -> None:
    raise ValueError(f"{name} is not JSON")


def error_text(body: Any) -> str:
    """The service's own sentence in an error answer: error.message, a plain error, message or detail."""
    if not isinstance(body, dict):
        return ""
    error = body.get("error")
    found = [error.get("message") or error.get("reason")] if isinstance(error, dict) else [error]
    found += [body.get("message"), body.get("detail")]
    return next((text for text in found if isinstance(text, str) and text), "")


def key_refusal(endpoint: str, status: int, said: str) -> str:
    """What a 401 or 403 means, with the service's own words. Pass the result through `clean` before it is shown."""
    if status == 403 and "VT Campus VPN" in said:
        means = f"The VT Campus VPN is off: {endpoint} refused the call."
    elif status == 403 and "not allowed for this subscription" in said:  # HokieAI
        means = f"The key for {endpoint} may not use this model, or the model has another name there."
    else:
        means = f"The key for {endpoint} is wrong or switched off."
    return f"{means} HTTP {status}: {said}".removesuffix(": ")


def retry_after(header: str | None, body: Any) -> float | None:
    """How many seconds the service asks to wait: the header, else `error.retry_after_s` of ARC's own endpoints."""
    error = body.get("error") if isinstance(body, dict) else None
    for given in (header, error.get("retry_after_s") if isinstance(error, dict) else None):
        try:
            seconds = float(given)
        except (TypeError, ValueError, OverflowError):
            continue
        if math.isfinite(seconds) and seconds > 0:
            return seconds
    return None


def tokens(usage: dict) -> dict:
    """The token fields and the cost of hive.model_call/v1, as far as the service counts them."""
    details = usage.get("completion_tokens_details")
    found = {"tokens_in": usage.get("prompt_tokens"), "tokens_out": usage.get("completion_tokens"),
             "tokens_thinking": details.get("reasoning_tokens") if isinstance(details, dict) else None}
    kept: dict[str, Any] = {k: v for k, v in found.items() if type(v) is int and v >= 0}
    cost = usage.get("cost")
    if isinstance(cost, int | float) and not isinstance(cost, bool) and 0 <= cost < math.inf:
        kept["cost_usd"] = cost
    return kept


def clean(text: str, secrets: Iterable[str]) -> str:
    """An error text that may be shown: no key in it, one line, at most 300 characters."""
    text = whole(text)
    for secret in secrets:
        text = text.replace(secret, "[key]")
    text = " ".join(_KEY_LIKE.sub("[key]", text).split())
    return text if len(text) <= ERROR_CHARS else text[: ERROR_CHARS - 1] + "…"
