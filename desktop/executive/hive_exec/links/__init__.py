"""The real ports: agents, gateways, the Composer and shared perception. Their interfaces are in hive_exec/ports.py."""

import asyncio
import logging
from collections.abc import Callable, Iterable, Mapping

import httpx

from hive_common import pages

from .sse import follow

log = logging.getLogger(__name__)


def local_urls(robot_ids: Iterable[str], ports: Mapping[str, int]) -> dict[str, str]:
    """robot_id -> address on this desktop. `ports` is rules.AGENT_PORTS or rules.GATEWAY_PORTS.

    The first part of the robot id names the port. A robot of a kind without a port gets no address: its streams stay
    closed and a call to its agent raises AgentUnreachable.
    """
    urls = {}
    for robot_id in robot_ids:
        port = ports.get(robot_id.split("-")[0])
        if port is None:
            log.error("There is no port for the robot %s.", robot_id)
        else:
            urls[robot_id] = f"http://127.0.0.1:{port}"
    return urls


def read_page(text: str, name: str, sender: str, robot_id: str | None = None) -> dict | None:
    """The page in the data of an event, or None when it does not fit. A bad page is logged and dropped, never repaired.

    `robot_id`: whose stream it is. A page of another robot must not count for this one.
    """
    try:
        page = pages.check(pages.read(text), name)
    except ValueError as error:  # no JSON, or BadMessage
        log.warning("Dropped a bad %s from %s: %s", name, sender, error)
        return None
    if robot_id is not None and page["robot_id"] != robot_id:
        log.warning("Dropped a %s of %s from %s.", name, page["robot_id"], sender)
        return None
    return page


class HttpPort:
    """What the ports over HTTP share: one client, and one task for each stream they follow."""

    def __init__(self, http: httpx.AsyncClient | None = None) -> None:
        self._owns_http = http is None
        # Without the proxy settings of the environment: everything here is on 127.0.0.1.
        self._http = http or httpx.AsyncClient(trust_env=False)
        self._streams: dict[str, asyncio.Task] = {}

    def _follow(self, url: str, on_event: Callable[[str, str, str], None], on_open: Callable[[bool], None]) -> None:
        """Follows the stream in the background, once for each address."""
        if url not in self._streams:
            self._streams[url] = asyncio.create_task(follow(self._http, url, on_event, on_open))

    async def stop(self) -> None:
        streams = list(self._streams.values())
        self._streams.clear()
        for stream in streams:
            stream.cancel()
        await asyncio.gather(*streams, return_exceptions=True)
        if self._owns_http:
            await self._http.aclose()
