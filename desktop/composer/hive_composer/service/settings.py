"""Settings of the Composer service, all from the environment."""

import os
import shutil
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from hive_common import pages

PORT = 8789


class NotStarted(Exception):
    """Something is missing that a person has to bring. The text says what."""


@dataclass(frozen=True)
class Settings:
    folder: Path = Path("/var/hive/composer")  # HIVE_COMPOSER
    port: int = PORT  # HIVE_COMPOSER_PORT
    betterleaks: str = ""  # BETTERLEAKS, the filter for passwords; the reading gets it from the environment as well

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> "Settings":
        port = env.get("HIVE_COMPOSER_PORT") or str(PORT)
        if not port.isdecimal() or not 1 <= int(port) <= 65535:
            raise NotStarted(f"HIVE_COMPOSER_PORT must be a number from 1 to 65535, not {port!r}.")
        return cls(Path(env.get("HIVE_COMPOSER") or cls.folder), int(port), env.get("BETTERLEAKS", ""))

    def check(self) -> None:
        """NotStarted with one sentence for the first thing that is missing."""
        if not (pages.FOLDER / "onboarding" / "lists.json").is_file():
            raise NotStarted(f"The contracts folder {pages.FOLDER} is missing; set HIVE_CONTRACTS to it.")
        if not shutil.which(self.betterleaks):
            raise NotStarted("BETTERLEAKS does not name the program that finds passwords. Without it nothing may be stored.")
        if not self.folder.is_dir() or not os.access(self.folder, os.W_OK):
            raise NotStarted(f"The folder {self.folder} does not exist or cannot be written; make it or set HIVE_COMPOSER.")
