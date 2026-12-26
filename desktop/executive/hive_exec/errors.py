"""The exceptions of the Executive."""


class Refused(Exception):
    """The request cannot be done now. It becomes 409 with a hive.exec_refusal/v1."""

    def __init__(self, refusal: str, words: str, plan_version: int | None = None) -> None:
        super().__init__(words)
        self.refusal = refusal
        self.words = words
        self.plan_version = plan_version


class NotFound(Exception):
    """Becomes 404."""


class AgentUnreachable(Exception):
    """The agent did not answer."""


class AgentConflict(Exception):
    """An agent answered 409: the same attempt id came with another goal."""


class WorldDown(Exception):
    """Shared perception did not answer within rules.WORLD_TIMEOUT_S."""


class DiskRefused(Exception):
    """The mission log did not take a row, so what the row announces must not happen."""


class MapLost(Exception):
    """An answer came from another map session than the mission's."""


class NotStarted(Exception):
    """The service refuses to start. The text says why, in one sentence."""
