"""Settings of the Composer service, all from the environment."""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from importlib.util import find_spec
from pathlib import Path

from hive_common import pages

PORT = 8789


class NotStarted(Exception):
    """Something is missing that a person has to bring. The text says what."""


@dataclass(frozen=True)
class Settings:
    folder: Path = Path("/var/hive/composer")  # HIVE_COMPOSER
    port: int = PORT  # HIVE_COMPOSER_PORT

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> "Settings":
        port = env.get("HIVE_COMPOSER_PORT") or str(PORT)
        if not port.isdecimal() or not 1 <= int(port) <= 65535:
            raise NotStarted(f"HIVE_COMPOSER_PORT must be a number from 1 to 65535, not {port!r}.")
        return cls(Path(env.get("HIVE_COMPOSER") or cls.folder), int(port))

    def check(self) -> None:
        """NotStarted with one sentence for the first thing that is missing."""
        if not (pages.FOLDER / "onboarding" / "lists.json").is_file():
            raise NotStarted(f"The contracts folder {pages.FOLDER} is missing; set HIVE_CONTRACTS to it.")
        if not self.folder.is_dir() or not os.access(self.folder, os.W_OK):
            raise NotStarted(f"The folder {self.folder} does not exist or cannot be written; make it or set HIVE_COMPOSER.")
        if find_spec("sentence_transformers") is None:
            raise NotStarted("The search by meaning is not installed. Run: uv sync --all-packages --extra meaning")
