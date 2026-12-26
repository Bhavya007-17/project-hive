"""The robots' agents over HTTP. The routes are the /v1/ entries of contracts/executive/routes.json."""

import asyncio
import logging
from functools import partial
from typing import Any
from urllib.parse import quote

import httpx

from hive_common import pages

from .. import events, rules
from ..errors import AgentConflict, AgentUnreachable
from ..ports import Put
from . import HttpPort, read_page

log = logging.getLogger(__name__)

EVENTS = {
    "hello": (events.AgentHello, "hive.hello/v1"),
    "status": (events.AgentStatus, "hive.status/v1"),
    "proof": (events.AgentProof, "hive.proof/v1"),
    "heartbeat": (events.AgentBeat, "hive.heartbeat/v1"),
    "bye": (events.AgentBye, "hive.bye/v1"),
}


class HttpAgents(HttpPort):
    """`urls` is robot_id -> address of its agent.

    An answer that is late, has another code than its route names, or does not fit its page counts as no answer:
    AgentUnreachable, with the reason in the text. Nothing is sent a second time here.
    """

    def __init__(self, urls: dict[str, str], http: httpx.AsyncClient | None = None) -> None:
        super().__init__(http)
        self._urls = urls

    async def start(self, robot_ids: list[str], put: Put) -> None:
        for robot_id in robot_ids:
            if robot_id in self._urls:
                self._follow(f"{self._urls[robot_id]}/v1/events", partial(self._take, put, robot_id),
                             partial(self._opened, put, robot_id))

    @staticmethod
    def _opened(put: Put, robot_id: str, is_open: bool) -> None:
        put(events.AgentStream(robot_id, is_open))

    @staticmethod
    def _take(put: Put, robot_id: str, name: str, _id: str, data: str) -> None:
        if name not in EVENTS:
            log.warning("Dropped an event %r from the agent of %s: there is no such event.", name, robot_id)
            return
        kind, page_name = EVENTS[name]
        if page := read_page(data, page_name, f"the agent of {robot_id}", robot_id):
            put(kind(robot_id, page))

    async def put_attempt(self, robot_id: str, goal: dict) -> dict:
        attempt_id = goal["attempt_id"]
        reply = await self._ask(robot_id, "PUT", f"/v1/attempts/{_part(attempt_id)}", (200, 201, 409), goal)
        if reply.status_code == 409:
            raise AgentConflict(f"The agent of {robot_id} already has another goal with the id {attempt_id}.")
        return self._page(robot_id, _json(robot_id, reply), "hive.status/v1", attempt_id)

    async def get_attempt(self, robot_id: str, attempt_id: str) -> tuple[dict | None, dict | None]:
        """The answer is a list with the newest status and, when there is one, the proof. Unknown attempt: two None."""
        reply = await self._ask(robot_id, "GET", f"/v1/attempts/{_part(attempt_id)}", (200, 404))
        if reply.status_code == 404:
            return None, None
        found: dict[str, dict] = {}
        for page in _list(robot_id, reply):
            name = page.get("schema") if isinstance(page, dict) else None
            if name not in ("hive.status/v1", "hive.proof/v1"):
                raise AgentUnreachable(f"The agent of {robot_id} answered with a page {name!r}.")
            found[name] = self._page(robot_id, page, name, attempt_id)
        return found.get("hive.status/v1"), found.get("hive.proof/v1")

    async def live_attempts(self, robot_id: str, mission_id: str) -> list[dict]:
        """One bad status fails the call: a live attempt that is left out would never be canceled."""
        reply = await self._ask(robot_id, "GET", "/v1/attempts", (200,), params={"mission": mission_id, "live": "true"})
        return [self._page(robot_id, page, "hive.status/v1") for page in _list(robot_id, reply)]

    async def cancel(self, robot_id: str, cancel: dict) -> dict:
        reply = await self._ask(robot_id, "POST", f"/v1/attempts/{_part(cancel['attempt_id'])}/cancel", (202,), cancel)
        return self._page(robot_id, _json(robot_id, reply), "hive.cancel_answer/v1", cancel["attempt_id"])

    async def answer(self, robot_id: str, answer: dict) -> None:
        await self._ask(robot_id, "POST", f"/v1/attempts/{_part(answer['attempt_id'])}/answer", (202,), answer)

    async def put_grant(self, robot_id: str, grant: dict) -> None:
        await self._ask(robot_id, "PUT", f"/v1/grants/{_part(grant['grant_id'])}", (201,), grant)

    async def revoke(self, robot_id: str, grant_id: str) -> None:
        await self._ask(robot_id, "POST", f"/v1/grants/{_part(grant_id)}/revoke", (202,))

    async def put_session(self, robot_id: str, session: dict) -> None:
        await self._ask(robot_id, "PUT", "/v1/session", (204,), session)

    async def _ask(self, robot_id: str, method: str, path: str, codes: tuple[int, ...], body: dict | None = None,
                   params: dict | None = None) -> httpx.Response:
        if robot_id not in self._urls:
            raise AgentUnreachable(f"There is no address for the agent of {robot_id}.")
        try:
            async with asyncio.timeout(rules.AGENT_TIMEOUT_S):  # the limits of httpx hold for each step, not for the whole
                reply = await self._http.request(method, self._urls[robot_id] + path, json=body, params=params)
        except (httpx.HTTPError, TimeoutError) as error:
            raise AgentUnreachable(f"The agent of {robot_id} did not answer {method} {path}: "
                                   f"{type(error).__name__}.") from error
        if reply.status_code not in codes:
            raise AgentUnreachable(f"The agent of {robot_id} answered {method} {path} with {reply.status_code}.")
        return reply

    @staticmethod
    def _page(robot_id: str, page: Any, name: str, attempt_id: str | None = None) -> dict:
        try:
            pages.check(page, name)
        except pages.BadMessage as error:
            log.warning("Dropped a bad %s from the agent of %s: %s", name, robot_id, error)
            raise AgentUnreachable(f"The agent of {robot_id} answered with a bad {name}: {error}") from error
        if page.get("robot_id", robot_id) != robot_id or attempt_id not in (None, page["attempt_id"]):
            raise AgentUnreachable(f"The agent of {robot_id} answered about something else: {page.get('robot_id', '')} {page['attempt_id']}.")
        return page


def _part(value: str) -> str:
    return quote(value, safe="")


def _json(robot_id: str, reply: httpx.Response) -> Any:
    try:
        return pages.read(reply.content)
    except ValueError as error:
        raise AgentUnreachable(f"The agent of {robot_id} answered without JSON.") from error


def _list(robot_id: str, reply: httpx.Response) -> list:
    found = _json(robot_id, reply)
    if not isinstance(found, list):
        raise AgentUnreachable(f"The agent of {robot_id} answered without a list.")
    return found
