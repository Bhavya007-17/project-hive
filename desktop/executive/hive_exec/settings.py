"""Settings from the environment, and what the service refuses to start without."""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path

from hive_common import model_services, pages

from . import margins, rules
from .errors import NotStarted

# Credential name (as in LoadCredential= of the systemd unit) to its file name.

ROS_MODULES = ("rclpy.node", "hive_interfaces.msg", "hive_interfaces.srv", "rosbag2_interfaces.srv")


@dataclass(frozen=True)
class Settings:
    missions_dir: Path = Path("/var/hive/missions")  # HIVE_MISSIONS
    margins_file: Path = Path("/var/hive/margins.json")  # HIVE_MARGINS
    slots_file: Path = Path("/var/hive/model-slots.json")  # HIVE_SLOTS
    port: int = rules.PORT  # HIVE_EXEC_PORT
    hokieai_url: str = ""  # the file ~/.config/hive/hokieai.json
    credentials_dir: Path | None = None  # CREDENTIALS_DIRECTORY, set by systemd

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> "Settings":
        default = cls()
        try:
            port = int(env.get("HIVE_EXEC_PORT") or default.port)
        except ValueError as error:
            raise NotStarted(f"HIVE_EXEC_PORT must be a number, not {env['HIVE_EXEC_PORT']!r}.") from error
        if not 1 <= port <= 65535:
            raise NotStarted(f"HIVE_EXEC_PORT must be from 1 to 65535, not {port}.")
        credentials = env.get("CREDENTIALS_DIRECTORY")
        try:
            hokieai_url = model_services.hokieai_url(Path(env.get("HOME") or Path.home()))
        except ValueError as error:
            raise NotStarted(str(error)) from error
        return cls(
            missions_dir=Path(env.get("HIVE_MISSIONS") or default.missions_dir),
            margins_file=Path(env.get("HIVE_MARGINS") or default.margins_file),
            slots_file=Path(env.get("HIVE_SLOTS") or default.slots_file),
            port=port,
            hokieai_url=hokieai_url,
            credentials_dir=Path(credentials) if credentials else None,
        )

    def check(self) -> None:
        """Raises NotStarted with one sentence for the first thing that is missing."""
        if not (pages.FOLDER / "executive" / "lists.json").is_file():
            raise NotStarted(f"The contracts folder {pages.FOLDER} is missing; set HIVE_CONTRACTS to it.")
        margins.load(self.margins_file)
        if not self.missions_dir.is_dir() or not os.access(self.missions_dir, os.W_OK):
            raise NotStarted(f"The missions folder {self.missions_dir} does not exist or cannot be written.")
        for module in ROS_MODULES:
            try:
                import_module(module)  # finding it is not enough: rclpy also needs yaml and numpy in this environment
            except ImportError as error:
                library, why = module.partition(".")[0], str(error).partition("\n")[0]
                raise NotStarted(f"The ROS 2 library {library} cannot be loaded ({why}); start the service from the ROS 2 "
                                 "environment.") from error
