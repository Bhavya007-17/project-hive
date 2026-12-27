"""What every live script needs: the key from the credentials folder, or the reason why the script does not run."""

import asyncio
import os
from pathlib import Path

import httpx
from hive_common import model_services
from hive_common.model_slots import Keys

from .slots import CAMPUS


def keys_for(endpoint: str = CAMPUS, file: str = "arc") -> tuple[Keys | None, str]:
    """The key for one service, or None and the reason. The key itself is never shown."""
    folder = os.environ.get("CREDENTIALS_DIRECTORY")
    if not folder:
        return None, "$CREDENTIALS_DIRECTORY is not set, so there is no key"
    keys = Keys.load(Path(folder), {file: endpoint})
    if not keys.has(endpoint):
        return None, f"the credentials folder has no usable file named {file}"
    return keys, ""


def ready(endpoint: str = CAMPUS, file: str = "arc") -> tuple[Keys | None, str]:
    """Like keys_for, and the service answers and took the key, both in free calls. So a missing VPN is said at once."""
    async def check(keys: Keys) -> str | None:
        async with httpx.AsyncClient(trust_env=False) as http:
            try:
                await http.head(endpoint, timeout=model_services.CHECK_S)  # any answer will do, and no key is sent
            except httpx.HTTPError as wrong:
                return f"{endpoint} cannot be reached ({type(wrong).__name__}). Is the VPN on?"
            return await model_services.key_problem(http, keys, endpoint)

    keys, reason = keys_for(endpoint, file)
    reason = reason or asyncio.run(check(keys)) or ""
    return (None if reason else keys), reason
