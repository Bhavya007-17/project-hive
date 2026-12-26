"""The Composer service: robot records and packages. The routes are in contracts/onboarding/routes.json."""

import asyncio
import logging
from functools import partial
from typing import Any
from urllib.parse import quote

import httpx

from hive_common import pages

from .. import events, rules
from ..ports import Put
from . import HttpPort, read_page

log = logging.getLogger(__name__)


class HttpComposer(HttpPort):
    def __init__(self, url: str, http: httpx.AsyncClient | None = None) -> None:
        super().__init__(http)
        self._url = url

    async def start(self, put: Put) -> None:
        self._follow(f"{self._url}/api/composer/events", partial(self._take, put), partial(self._opened, put))

    @staticmethod
    def _opened(put: Put, is_open: bool) -> None:
        put(events.ComposerStream(is_open))

    @staticmethod
    def _take(put: Put, name: str, _id: str, data: str) -> None:
        """The stream also carries runs and test results, for the app."""
        if name == "robot" and (page := read_page(data, "hive.robot_record/v1", "the Composer")):
            put(events.RobotRecord(page))

    async def robots(self) -> list[dict]:
        """A record that does not fit its page is logged and left out: that robot then gets no work."""
        found = await self._get("/api/composer/robots")
        if not isinstance(found, list):
            raise ConnectionError("The Composer answered without a list of robots.")
        good = []
        for record in found:
            if wrong := pages.errors(record, "hive.robot_record/v1"):
                log.warning("Dropped a bad hive.robot_record/v1 from the Composer: %s", wrong[0])
            else:
                good.append(record)
        return good

    async def package(self, robot_id: str, version: int) -> dict:
        found = await self._get(f"/api/composer/robots/{quote(robot_id, safe='')}/versions/{version}/package.json")
        try:
            pages.check(found, "hive.package/v1")
        except pages.BadMessage as error:
            raise ConnectionError(f"The Composer sent a bad package of {robot_id}, version {version}: {error}") from error
        if (found["robot_id"], found["version"]) != (robot_id, version):
            raise ConnectionError(f"The Composer sent another package for {robot_id}, version {version}: "
                                  f"{found['robot_id']}, version {found['version']}.")
        return found

    async def _get(self, path: str) -> Any:
        """The JSON of the answer. ConnectionError is an OSError, as the port asks."""
        try:
            async with asyncio.timeout(rules.AGENT_TIMEOUT_S):
                reply = await self._http.get(self._url + path)
        except (httpx.HTTPError, TimeoutError) as error:
            raise ConnectionError(f"The Composer did not answer GET {path}: {type(error).__name__}.") from error
        if reply.status_code != 200:
            raise ConnectionError(f"The Composer answered GET {path} with {reply.status_code}.")
        try:
            return pages.read(reply.content)
        except ValueError as error:
            raise ConnectionError(f"The Composer answered GET {path} without JSON.") from error
