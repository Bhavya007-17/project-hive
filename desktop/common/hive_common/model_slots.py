"""Which model does which job, and the keys of the model services.

The slots are in one file, a list of hive.model_slot/v1. Only the Executive writes it; every program reads it.
The keys come from systemd as private files (LoadCredential) and never leave `Keys`, except in the one header.
"""

import logging
import re
from pathlib import Path

import httpx

from . import model_wire, pages

log = logging.getLogger(__name__)
_LINE = re.compile(r"(?:export\s+)?[A-Za-z_][A-Za-z0-9_]*=(.*)")
OWN_HEADERS = {"hokieai": "api-key"}  # key file: its header, where a service refuses `Authorization`


GOOGLE_LOCK = "Google's address is allowed only for cloud perception, which needs somebody's consent."


def google_refusal(slot: dict) -> str | None:
    """GOOGLE_LOCK when this slot would send lab pictures to Google without the consent of cloud perception.

    The form asks for consent only for that job (contracts/executive/model_slot.schema.json), so the program closes
    every other one. The host is read the way the client that sends reads it.
    """
    if slot["job"] == "cloud_perception":
        return None
    try:
        host = httpx.URL(slot["endpoint"]).host.rstrip(".")
    except httpx.InvalidURL:
        return None  # nothing can be sent to an address that the client cannot read
    return GOOGLE_LOCK if host == "googleapis.com" or host.endswith(".googleapis.com") else None


def _address(endpoint: str) -> str:
    return endpoint.removesuffix("/")


def _read_key(path: Path) -> str:
    """The key in a file that holds `NAME=value` or the bare key. Empty when there is none."""
    line = next((line.strip() for line in path.read_text("utf-8").splitlines() if line.strip()), "")
    if named := _LINE.fullmatch(line):
        line = named[1].strip().strip("'\"")
    if not line.isascii() or not line.isprintable() or " " in line:
        raise ValueError(f"The key file {path.name} does not hold exactly one key.")
    return line


class Keys:
    """Address to key. A key is given out only for the exact address it was loaded for."""

    def __init__(self, keys: dict[str, str] | None = None, own_headers: dict[str, str] | None = None) -> None:
        """`own_headers`: address to the header that carries its key, for a service that does not take `Authorization`."""
        self.__keys = {_address(endpoint): key for endpoint, key in (keys or {}).items() if endpoint and key}
        self._own_headers = {_address(endpoint): name for endpoint, name in (own_headers or {}).items()}

    @classmethod
    def load(cls, credentials_dir: Path | None, addresses: dict[str, str]) -> "Keys":
        """`addresses`: name of the file in `credentials_dir` to the address of the service. A missing file is no key."""
        found, own_headers = {}, {}
        for name, endpoint in addresses.items():
            if credentials_dir is None or not (credentials_dir / name).is_file():
                continue
            if endpoint:
                found[endpoint] = _read_key(credentials_dir / name)
                if name in OWN_HEADERS:
                    own_headers[endpoint] = OWN_HEADERS[name]
            else:
                log.error("The key file %s is not used: its service has no address. The HokieAI address stands in "
                          "~/.config/hive/hokieai.json.", name)
        return cls(found, own_headers)

    def addresses(self) -> list[str]:
        """Every address that has a key, without a slash at its end."""
        return list(self.__keys)

    def has(self, endpoint: str) -> bool:
        return _address(endpoint) in self.__keys

    def header(self, endpoint: str) -> dict[str, str]:
        """The header with the key for this address. KeyError when it has no key of its own."""
        if not self.has(endpoint):
            raise KeyError(f"There is no key for {endpoint} on this computer.")
        key, own_header = self.__keys[_address(endpoint)], self._own_headers.get(_address(endpoint))
        return {own_header: key} if own_header else {"Authorization": f"Bearer {key}"}

    def clean(self, text: str) -> str:
        """An error text without any key, short enough to show."""
        return model_wire.clean(text, self.__keys.values())

    def shown_in(self, text: str) -> bool:
        return any(key in text for key in self.__keys.values())

    def __repr__(self) -> str:
        return f"Keys({', '.join(self.__keys)})"

    def __reduce__(self) -> str:
        raise TypeError("Keys are never copied to a file or to another program.")


class SlotReader:
    """Reads the slots file again whenever it changed, so a new choice counts without a restart."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.problem: str | None = None  # one sentence when the file is there but cannot be used
        self._seen: tuple[int, ...] | None = None
        self._slots: list[dict] = []

    def slot(self, job: str, robot_id: str | None = None) -> dict | None:
        """The robot's own slot for this job, else the common one."""
        slots = {s.get("robot_id"): s for s in self.all() if s["job"] == job}
        return slots.get(robot_id) or slots.get(None)

    def all(self) -> list[dict]:
        self._refresh()
        return [dict(slot) for slot in self._slots]

    def _refresh(self) -> None:
        try:
            stat = self.path.stat()
        except OSError:
            self._seen, self._slots, self.problem = None, [], None
            return
        seen = (stat.st_mtime_ns, stat.st_size, stat.st_ino)
        if seen == self._seen:
            return
        try:
            self._slots = _checked(pages.read(self.path.read_text("utf-8")))
            self._seen, self.problem = seen, None
        except (OSError, ValueError) as wrong:
            self._seen = None if isinstance(wrong, OSError) else seen  # an unreadable file is tried again
            # A broken file means that no job has a model. The Executive then starts no mission and says why.
            self._slots, self.problem = [], f"The slots file {self.path.name} cannot be used: {model_wire.clean(str(wrong), ())}"[:300]
            log.error(self.problem)


def _checked(slots: object) -> list[dict]:
    if not isinstance(slots, list):
        raise ValueError("it is not a list")
    if why := next(filter(None, (pages.broken_rule(slot, "hive.model_slot/v1") for slot in slots)), ""):
        raise ValueError(why)
    owners = [(slot["job"], slot.get("robot_id")) for slot in slots]
    if why := next(filter(None, map(google_refusal, slots)), None):
        raise ValueError(why)
    if len(set(owners)) < len(owners):
        raise ValueError("one job has two slots")
    return slots
