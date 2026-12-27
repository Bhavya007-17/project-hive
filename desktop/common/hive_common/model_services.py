"""Where the model services answer, the one place for both addresses, and the free check of a key."""

import json
import logging
from pathlib import Path

import httpx

from . import model_wire
from .model_slots import Keys

log = logging.getLogger(__name__)

CAMPUS_URL = "https://llm-api.arc.vt.edu/api/v1"  # desktop/executive/TASK.md, "Campus address"
HOKIEAI_FILE = Path(".config/hive/hokieai.json")  # in the home folder: {"endpoint": "https://..."}
CHECK_S = 15.0  # chosen; the model list is a short answer
_THIS_COMPUTER = ("127.0.0.1", "localhost")


def hokieai_url(home: Path) -> str:
    """The HokieAI address from the settings file, empty without the file. ValueError when the file cannot be used."""
    path = home / HOKIEAI_FILE
    if not path.is_file():
        return ""
    try:
        address = json.loads(path.read_text("utf-8"))["endpoint"]
        _check_hokieai_address(address)
    except (OSError, ValueError, KeyError, TypeError, httpx.InvalidURL) as wrong:
        raise ValueError(f'{path.name} must hold {{"endpoint": "https://..."}}: {wrong}') from wrong
    return address


def _check_hokieai_address(address: str) -> None:
    """The HokieAI key goes to this address, so it is read the way the client that sends it reads it."""
    url = httpx.URL(address)
    host = url.host.rstrip(".")
    if " " in address or not host or not (url.scheme == "https" or (url.scheme == "http" and host in _THIS_COMPUTER)):
        raise ValueError("the address does not start with https://")
    if url.userinfo:
        raise ValueError("the address must not hold a user name or password")
    if url.port is not None and not 0 < url.port < 65536:
        raise ValueError("the address has no usable port")
    if host == httpx.URL(CAMPUS_URL).host:
        raise ValueError("this is the campus address, which must not get the HokieAI key")


async def key_problem(http: httpx.AsyncClient, keys: Keys, endpoint: str) -> str | None:
    """Asks for the model list, which costs nothing. A sentence only when the service refuses the key (401, 403).

    Every other answer says nothing about the key, so it goes to the log. The form of HokieAI's model list is not
    checked: only the status counts.
    """
    if not keys.has(endpoint):
        return None
    try:
        answer = await http.get(f"{endpoint.removesuffix('/')}/models", headers=keys.header(endpoint),
                                timeout=CHECK_S, follow_redirects=False)
    except httpx.HTTPError as wrong:
        log.error("The key for %s was not checked: %s", endpoint, keys.clean(f"{type(wrong).__name__}: {wrong}"))
        return None
    if answer.status_code in (401, 403):
        try:
            said = model_wire.error_text(answer.json())
        except ValueError:
            said = ""
        return keys.clean(model_wire.key_refusal(endpoint, answer.status_code, said or answer.text))
    if answer.status_code != 200:
        log.error("The key for %s was not checked: the model list answered HTTP %s.", endpoint, answer.status_code)
    return None
