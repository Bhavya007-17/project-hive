"""Two of the nine calls again, this time through Pydantic AI, to see whether the library changes the result."""

import asyncio
import base64
import json
import os

import httpx2
from openai import AsyncOpenAI
from pydantic import BaseModel, Field, create_model
from pydantic_ai import Agent, BinaryContent
from pydantic_ai.direct import model_request_stream
from pydantic_ai.exceptions import AgentRunError, UserError
from pydantic_ai.messages import ModelRequest, SystemPromptPart, TextPart, ThinkingPart, ToolCallPart, UserPromptPart
from pydantic_ai.models import ModelRequestParameters
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.models.system_one import SystemOneModel
from pydantic_ai.profiles.openai import OpenAIModelProfile
from pydantic_ai.providers.openai_compatible import OpenAICompatibleProvider
from pydantic_ai.providers.system_one import SystemOneProvider
from pydantic_ai.settings import ModelSettings
from pydantic_ai.tools import ToolDefinition

from .raw_client import WAIT_S, Call

# Without these the library asks its maker's server for updates once a day. Nothing but the model calls leaves the laptop.
os.environ["PYDANTIC_AI_NO_VERSION_CHECK"] = "1"
os.environ["PYDANTIC_AI_NO_BANNER"] = "1"


def _http() -> httpx2.AsyncClient:
    """The key goes only to its own address: no proxy or .netrc of the environment, and no redirect. The libraries' own
    clients allow both."""
    return httpx2.AsyncClient(timeout=WAIT_S, trust_env=False, follow_redirects=False)


def with_tools(endpoint: str, key: str, model: str, system: str, text: str, pictures: list[str],
               tools: dict[str, tuple[str, dict]], thinking_field: str, max_output: int) -> Call:
    """One streamed call with pictures and tools. No times: the raw calls measure them."""
    profile = OpenAIModelProfile(
        openai_chat_thinking_field=thinking_field, openai_chat_send_back_thinking_parts="field",
        openai_chat_thinking_requires_field_on_tool_calls=True, openai_chat_supports_multiple_system_messages=False,
        openai_chat_supports_max_completion_tokens=False)
    asked = [ModelRequest(parts=[SystemPromptPart(system), UserPromptPart([text, *map(_picture, pictures)])])]
    form = ModelRequestParameters(function_tools=[
        ToolDefinition(name=name, description=words, parameters_json_schema=schema) for name, (words, schema) in tools.items()])

    async def ask() -> Call:
        async with _http() as http, AsyncOpenAI(base_url=endpoint, api_key=key, max_retries=0, timeout=WAIT_S,
                                                http_client=http) as client:
            chat = OpenAIChatModel(model, provider=OpenAICompatibleProvider("campus", openai_client=client), profile=profile)
            settings = ModelSettings(max_tokens=max_output, temperature=0.0)
            async with model_request_stream(chat, asked, model_settings=settings, model_request_parameters=form) as stream:
                async for _ in stream:
                    pass
                return _as_call(stream.get())

    try:
        return asyncio.run(ask())
    except (AgentRunError, UserError) as wrong:
        return Call(error=f"{type(wrong).__name__}: {wrong}")


def _as_call(answer) -> Call:
    call = Call(status=200, usage={"prompt_tokens": answer.usage.input_tokens})
    for part in answer.parts:
        if isinstance(part, ToolCallPart):
            given = part.args if isinstance(part.args, str) else json.dumps(part.args or {})
            call.tools.append({"id": part.tool_call_id, "name": part.tool_name, "arguments": given})
        elif isinstance(part, ThinkingPart):
            call.thinking += part.content
        elif isinstance(part, TextPart):
            call.text += part.content
    return call


def yes_no(endpoint: str, key: str, model: str, question: str, picture: str) -> dict:
    """The decision address with a picture and with text only. An error text, or None when it worked."""
    form: type[BaseModel] = create_model("Check", check=(bool, Field(description=question)))

    async def ask(prompt: str | list) -> tuple[str | None, dict]:
        try:
            async with _http() as http:
                provider = SystemOneProvider(base_url=endpoint, api_key=key, http_client=http)
                async with Agent(SystemOneModel(model, provider=provider), output_type=form, retries=0) as agent:
                    answer = await agent.run(prompt)
        except (AgentRunError, UserError) as wrong:
            return f"{type(wrong).__name__}: {wrong}", {}
        return None, answer.response.provider_details or {}

    with_picture, _ = asyncio.run(ask(["The evidence is in the picture.", _picture(picture)]))
    text_only, details = asyncio.run(ask("The box stands on the floor beside the vehicle."))
    return {"with_picture": with_picture, "text_only": text_only, "text_only_details": details}


def _picture(url: str) -> BinaryContent:
    kind, _, data = url.removeprefix("data:").partition(";base64,")
    return BinaryContent(base64.b64decode(data), media_type=kind)
