"""Where the model services answer, the one place for both addresses, and the free check of a key and of a name."""

import json
import logging
from dataclasses import dataclass
from pathlib import Path

import httpx

from . import model_wire
from .model_slots import Keys

log = logging.getLogger(__name__)

CAMPUS_URL = "https://llm-api.arc.vt.edu/api/v1"  # the same address as in contracts/executive/examples/model_call--rover-picks.json
HOKIEAI_FILE = Path(".config/hive/hokieai.json")  # in the home folder: {"endpoint": "https://..."}
HOKIEAI_PATH = "/openai/v1"  # tried on December 30, 2026: /models and /v1/models do not exist there
CHECK_S = 15.0  # chosen; the model list is a short answer
_THIS_COMPUTER = ("127.0.0.1", "localhost")


def hokieai_url(home: Path) -> str:
    """Where HokieAI takes calls, empty without the settings file. ValueError when the file cannot be used.

    The file holds the Endpoint URL as HokieAI shows it, without a path.
    """
    path = home / HOKIEAI_FILE
    if not path.is_file():
        return ""
    try:
        address = json.loads(path.read_text("utf-8"))["endpoint"]
        _check_hokieai_address(address)
    except (OSError, ValueError, KeyError, TypeError) as wrong:
        raise ValueError(f'{path.name} must hold {{"endpoint": "https://..."}}: {wrong}') from wrong
    return address.removesuffix("/") + HOKIEAI_PATH


def _check_hokieai_address(address: str) -> None:
    """The HokieAI key goes to this address, so it is read the way the client that sends it reads it."""
    try:
        url = httpx.URL(address)
    except httpx.InvalidURL:  # its text repeats a part of the address, and a person can have pasted the key there
        raise ValueError("the address cannot be read") from None
    host = url.host.rstrip(".")
    if " " in address or not host or not (url.scheme == "https" or (url.scheme == "http" and host in _THIS_COMPUTER)):
        raise ValueError("the address does not start with https://")
    if url.userinfo:
        raise ValueError("the address must not hold a user name or password")
    if url.port is not None and not 0 < url.port < 65536:
        raise ValueError("the address has no usable port")
    if host == httpx.URL(CAMPUS_URL).host:
        raise ValueError("this is the campus address, which must not get the HokieAI key")
    if url.raw_path != b"/" or "?" in address or "#" in address:
        raise ValueError(f"the address must end after the name of the computer, Hive adds {HOKIEAI_PATH} itself")


@dataclass(frozen=True)
class ModelList:
    """What a service said to the free question for its model list."""

    key_problem: str | None = None  # a sentence only when the service refuses the key (401, 403)
    names: frozenset[str] | None = None  # None: it gave no list, which says nothing about any model


async def key_problem(http: httpx.AsyncClient, keys: Keys, endpoint: str) -> str | None:
    """The free check of a key. A sentence only when the service refuses it."""
    return (await model_list(http, keys, endpoint)).key_problem


async def model_list(http: httpx.AsyncClient, keys: Keys, endpoint: str) -> ModelList:
    """Asks for the model list, which costs nothing.

    An answer that says nothing about the key goes to the log. So does a 403 without a word: HokieAI answers so to a
    good key, because it does not give out its model list.
    """
    if not keys.has(endpoint):
        return ModelList()
    try:
        answer = await http.get(f"{endpoint.removesuffix('/')}/models", headers=keys.header(endpoint),
                                timeout=CHECK_S, follow_redirects=False)
    except httpx.HTTPError as wrong:
        log.error("The key for %s was not checked: %s", endpoint, keys.clean(f"{type(wrong).__name__}: {wrong}"))
        return ModelList()
    if answer.status_code == 401 or (answer.status_code == 403 and answer.text.strip()):
        try:
            said = model_wire.error_text(answer.json())
        except ValueError:
            said = ""
        return ModelList(keys.clean(model_wire.key_refusal(endpoint, answer.status_code, said or answer.text)))
    if answer.status_code != 200:
        log.error("The key for %s was not checked: the model list answered HTTP %s.", endpoint, answer.status_code)
        return ModelList()
    try:
        return ModelList(names=frozenset(row["id"] for row in answer.json()["data"]))
    except (ValueError, KeyError, TypeError):
        log.error("The model list of %s has a form that Hive does not know, so no name was looked up in it.", endpoint)
        return ModelList()
