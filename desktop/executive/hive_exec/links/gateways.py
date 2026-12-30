"""The robots' gateways over HTTP. The routes are in contracts/gateway/routes.json."""

import asyncio
import logging
from functools import partial

import httpx

from .. import events, rules
from ..ports import Put
from . import HttpPort, read_page

log = logging.getLogger(__name__)

STOP_CAUSES = ("app_gone", "drone_down")  # the other causes belong to the app; contracts/gateway/routes.json


class HttpGateways(HttpPort):
    """`urls` is robot_id -> address of its gateway."""

    def __init__(self, urls: dict[str, str], http: httpx.AsyncClient | None = None) -> None:
        super().__init__(http)
        self._urls = urls

    async def start(self, robot_ids: list[str], put: Put) -> None:
        for robot_id in robot_ids:
            if robot_id in self._urls:
                self._follow(f"{self._urls[robot_id]}/v1/feed", partial(self._take, put, robot_id),
                             partial(self._opened, put, robot_id))

    @staticmethod
    def _opened(put: Put, robot_id: str, is_open: bool) -> None:
        put(events.GatewayStream(robot_id, is_open))

    @staticmethod
    def _take(put: Put, robot_id: str, name: str, _id: str, data: str) -> None:
        if name != "state":
            log.warning("Dropped an event %r from the gateway of %s: there is no such event.", name, robot_id)
        elif page := read_page(data, "hive.gateway_state/v1", f"the gateway of {robot_id}", robot_id):
            put(events.GatewayState(robot_id, page))

    async def stop_robot(self, robot_id: str, request: dict) -> None:
        """Asks for a stop. When the request does not arrive, that is logged as an error and nothing is raised, so that
        the caller goes on with the other robots. Only the latch in the feed says that the robot was stopped."""
        cause = request.get("cause")
        if cause not in STOP_CAUSES:  # left out would mean stop_all
            raise ValueError(f"The Executive stops a robot only for {' or '.join(STOP_CAUSES)}, not for {cause!r}.")
        if robot_id not in self._urls:
            log.error("The stop of %s (%s) was not sent: there is no address for its gateway.", robot_id, cause)
            return
        try:
            async with asyncio.timeout(rules.AGENT_TIMEOUT_S):
                reply = await self._http.post(f"{self._urls[robot_id]}/api/gw/{robot_id}/stop", json=request)
        except (httpx.HTTPError, TimeoutError) as error:
            log.error("The gateway of %s did not answer the stop (%s): %s.", robot_id, cause, type(error).__name__)
            return
        if reply.status_code != 202:
            log.error("The gateway of %s answered the stop (%s) with %s.", robot_id, cause, reply.status_code)
