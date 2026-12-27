"""What every live script needs: the key from the credentials folder, or the reason why the script does not run."""

import os
from pathlib import Path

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
