"""Uploaded files. Each stands under the hash of its bytes, so the same file is there once and its name cannot lie."""

import asyncio
import hashlib
import os
import re
import time
import uuid
from collections.abc import AsyncIterator
from pathlib import Path

from .refused import Refused

MAX_MB = 64  # chosen, a guess: no file of a robot was larger so far
UNUSED_S = 86400  # chosen: a person who hands in files finishes the form within a day
HASH = re.compile(r"sha256:([0-9a-f]{64})")


class Files:
    """The folder `uploads`. What stands in it was not filtered for secrets yet, so nothing but the reading opens it."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        folder.mkdir(mode=0o700, exist_ok=True)
        for half in folder.glob("*.part"):  # the service ended while it came in
            half.unlink()

    def has(self, content_hash: str) -> bool:
        found = HASH.fullmatch(content_hash)
        return bool(found) and (self.folder / found[1]).is_file()

    def old(self) -> set[str]:
        """Everything that came in longer ago than UNUSED_S."""
        before = time.time() - UNUSED_S
        return {f"sha256:{file.name}" for file in self.folder.iterdir() if file.stat().st_mtime < before}

    def forget(self, content_hash: str) -> None:
        (self.folder / HASH.fullmatch(content_hash)[1]).unlink(missing_ok=True)

    async def take(self, content_hash: str, chunks: AsyncIterator[bytes]) -> None:
        """Returns when the file is on the disk. Refused when it is too large or is not the file that the hash names."""
        wanted = HASH.fullmatch(content_hash)
        if not wanted:
            raise Refused("bad_file", "The address of a file is sha256: and 64 signs from 0 to 9 and a to f.")
        half, size, hashed = self.folder / f"{uuid.uuid4().hex}.part", 0, hashlib.sha256()
        try:
            with half.open("xb") as file:
                async for chunk in chunks:
                    size += len(chunk)
                    if size > MAX_MB * 2**20:
                        raise Refused("bad_file", f"The file is larger than {MAX_MB} MB.")
                    hashed.update(chunk)
                    file.write(chunk)
                if hashed.hexdigest() != wanted[1]:
                    raise Refused("bad_file", "The file does not have the hash in the address. Send it again.")
                file.flush()
                await asyncio.to_thread(os.fsync, file.fileno())
            half.replace(self.folder / wanted[1])
        finally:
            half.unlink(missing_ok=True)
