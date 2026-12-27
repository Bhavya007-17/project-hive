"""What every live script needs: the key from the credentials folder, or the reason why the script does not run."""

import asyncio
import os
from pathlib import Path

import httpx
from hive_common import model_services
from hive_common.model_slots import Keys

from .slots import CAMPUS


def campus_keys(endpoint: str = CAMPUS) -> tuple[Keys | None, str]:
    """The keys for the campus service, or None and the reason. The key itself is never shown."""
    folder = os.environ.get("CREDENTIALS_DIRECTORY")
    if not folder:
        return None, "$CREDENTIALS_DIRECTORY is not set, so there is no key"
    keys = Keys.load(Path(folder), {"arc": endpoint})
    if not keys.has(endpoint):
        return None, "the credentials folder has no usable file named arc"
    return keys, ""


def campus_ready(endpoint: str = CAMPUS) -> tuple[Keys | None, str]:
    """Like campus_keys, and the service took the key in a free call. So a missing VPN is said before any work."""
    async def check(keys: Keys) -> str | None:
        async with httpx.AsyncClient(trust_env=False) as http:
            return await model_services.key_problem(http, keys, endpoint)

    keys, reason = campus_keys(endpoint)
    reason = reason or asyncio.run(check(keys)) or ""
    return (None if reason else keys), reason
