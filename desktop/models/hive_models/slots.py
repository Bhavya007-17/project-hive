"""Slots that are given by a program instead of a file, for a test or a script. The robots' own file is never touched."""

from pathlib import Path

from hive_common import pages
from hive_common.model_slots import SlotReader

CAMPUS = "https://llm-api.arc.vt.edu/api/v1"
CALLER = "executive"  # hive.model_call/v1 has no name for a script on the desktop


class FixedSlots(SlotReader):
    def __init__(self, *slots: dict) -> None:
        super().__init__(Path())
        self._fixed = [pages.check(slot, "hive.model_slot/v1") for slot in slots]

    def all(self) -> list[dict]:
        return [dict(slot) for slot in self._fixed]


def slot(job: str, model: str, endpoint: str = CAMPUS, runs_on: str = "campus", **more: object) -> dict:
    return {"schema": "hive.model_slot/v1", "job": job, "endpoint": endpoint, "model_id": model, "runs_on": runs_on,
            "chosen_by": "a test, not a person"} | more
