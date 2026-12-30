"""What a program hands to the model client and gets back. Shared by the Executive and the agents."""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ModelAsk:
    job: str  # list executive:model_job
    messages: list[dict]  # chat messages; pictures as data URLs in image_url parts
    schema: dict | None = None  # JSON schema of the answer
    temperature: float = 0.0
    max_output: int = 2000
    prompt_version: str = "prompt@1"
    robot_id: str | None = None  # which slot, when one robot has its own
    attempt_id: str | None = None
    step: int | None = None
    vote: int | None = None
    pictures: tuple[str, ...] = ()  # ids, for the record
    calls_file: Path | None = None  # calls/<caller>.jsonl of the mission; None: not kept


@dataclass(frozen=True)
class ModelAnswer:
    result: str  # answered | unreadable | quiet | refused | dropped
    text: str = ""
    data: dict | None = None  # the JSON read from the text, when a schema was given
    reason: str = ""
    record: dict | None = None  # hive.model_call/v1
