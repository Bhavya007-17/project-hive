"""A request that the service does not carry out."""


class Refused(Exception):
    """Becomes hive.composer_refusal/v1. `code` is from the list onboarding:refusal, `says` is one sentence for the person."""

    def __init__(self, code: str, says: str) -> None:
        super().__init__(says)
        self.code, self.says = code, says


class BadMessage(Exception):
    """The message does not fit its page or breaks a rule that the page cannot say. No error repeats a value of it."""

    def __init__(self, errors: list[str]) -> None:
        super().__init__("; ".join(errors))
        self.errors = errors
