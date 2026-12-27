"""Reads a robot's code twice with the two campus models, compares the runs and drafts the text about its body.

    uv run python -m hive_models.read_robot --betterleaks C:/path/betterleaks.exe --place C:/a/folder/outside

It fetches the code at the one commit that the list of spots names, hides passwords and keys, and asks the models only
about the spots. Nothing from the code is run. The folder keeps the code, every answer and the reports. When a model
does not answer, start the same command again: it goes on from the kept answers.
"""

import argparse
import asyncio
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from hive_common.model_slots import Keys
from hive_common.models import ModelClient

from .body_prompt import WRITER, draft
from .clean_copy import NotClean, make
from .code_readers import CHECKER, READER, Asker, BadSpots, Spots, Stopped, compare, read_code, read_spots
from .live import ready
from .pretend_campus import DEEPSEEK, GLM
from .slots import CALLER, CAMPUS, FixedSlots, slot

MODELS = {READER: DEEPSEEK, CHECKER: GLM, WRITER: DEEPSEEK}
BUNKER = Path(__file__).parent / "spots/bunker.json"
RUNS = 2


class NoCode(RuntimeError):
    """The code at the asked commit is not there. The text says why."""


def fetch(repository: str, commit: str, folder: Path) -> None:
    """The files of one commit, with their line ends as they are. A folder from an earlier start has to be untouched."""
    if not folder.exists():
        folder.mkdir(parents=True)
        _git(folder, "init", "--quiet")
        _git(folder, "config", "core.autocrlf", "false")
        _git(folder, "fetch", "--quiet", "--depth", "1", repository, commit)
        _git(folder, "checkout", "--quiet", "FETCH_HEAD")
    if _git(folder, "rev-parse", "HEAD") != commit or _git(folder, "status", "--porcelain", "--ignored"):
        raise NoCode(f"{folder} does not hold exactly the commit {commit}. Name another folder.")


def _git(folder: Path, *words: str) -> str:
    env = os.environ | {"GIT_TERMINAL_PROMPT": "0", "GIT_LFS_SKIP_SMUDGE": "1"}
    done = subprocess.run(["git", "-C", str(folder), *words], env=env, capture_output=True, text=True, check=False)
    if done.returncode:
        raise NoCode(f"git {words[0]}: {done.stderr.strip()}")
    return done.stdout.strip()


async def run(spots: Spots, place: Path, program: Path, keys: Keys, endpoint: str = CAMPUS, wait_s: float = 30.0,
              say=print) -> dict:
    fetch(spots.repository, spots.commit, place / "code")
    client = ModelClient(CALLER, FixedSlots(*(slot(job, model, endpoint) for job, model in MODELS.items())), keys)
    try:
        with tempfile.TemporaryDirectory(dir=place) as folder:
            copy = make(place / "code", Path(folder) / "clean", program)
            say(f"{len(copy.hidden)} places are hidden, {len(copy.left_out)} files are left out.")
            reports = []
            for number in range(1, RUNS + 1):
                asker = Asker(client, MODELS, place / f"run-{number}", wait_s, say)
                reports.append(await read_code(asker, spots, copy))
                _write(place / f"run-{number}/report.json", reports[-1])
                say(f"Run {number}: " + ", ".join(f"{len(reports[-1][part])} {name}" for part, name in (
                    ("facts", "facts"), ("for_a_person", "for a person"), ("not_settled", "not settled"))))
        both = compare(*reports)
        facts = [fact for fact in reports[0]["facts"] if fact["id"] in both["same_facts"]]
        both["body_prompt"] = await draft(asker, facts)
    finally:
        await client.aclose()
    _write(place / "result.json", both)
    say(f"Same facts in both runs: {len(facts)}. Open in both: {len(both['open_in_both'])}. "
        f"Different: {len(both['different'])}.")
    for fact in facts:
        say(f"  {fact['id']} = {fact['value']} {fact.get('unit', '')}".rstrip())
    say(f"Text about the body: {both['body_prompt']['text'] or 'none'} ({both['body_prompt']['why']})")
    return both


def _write(file: Path, content: dict) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(content, ensure_ascii=False, indent=1) + "\n", "utf-8")


def main(endpoint: str = CAMPUS) -> int:
    asked = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    asked.add_argument("--betterleaks", type=Path, required=True, help="the program Betterleaks 2.0.3")
    asked.add_argument("--place", type=Path, required=True, help="a folder outside every repository")
    asked.add_argument("--spots", type=Path, default=BUNKER, help="the list of spots; without it the AgileX Bunker")
    asked = asked.parse_args()
    keys, reason = ready(endpoint)
    if keys is None:
        print(f"not run: {reason}")
        return 1
    try:
        both = asyncio.run(run(read_spots(asked.spots), asked.place, asked.betterleaks, keys, endpoint))
    except (BadSpots, NoCode, NotClean, Stopped) as wrong:
        print(f"stopped: {wrong}")
        return 1
    if not both["same_facts"]:
        print("failed: No fact came out the same in both runs. The reasons are in the report.json of each run.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
