"""Scores d3-mini on a folder of photos that a person labeled. One question per photo, one after the other.

The folder holds the photos (PNG or JPEG) and labels.csv with these columns:

    file,check,worked,goal,thing,place
    grip-01.jpg,grasp,yes,,a box,
    deck-03.jpg,placing,no,,a box,the robot's flat deck
    end-02.jpg,done,yes,The red box lies on the mule's deck.,,

check is grasp, release, placing or done. worked is yes or no: what really happened, as the person saw it. The goal is
needed for done only, the thing for grasp and placing, the place for placing only. Run it with: python -m hive_models.score_photos FOLDER --out scores.json
"""

import argparse
import asyncio
import csv
import json
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from hive_common.models import ModelClient

from .judges import CHECKS, NO, NO_OBJECTION, UNSURE, band, question_of, veto_question
from .live import ready
from .pictures import Picture, file_url
from .pretend_campus import VETO_MODEL
from .slots import CALLER, CAMPUS, FixedSlots, slot

COLUMNS = ["file", "check", "worked", "goal", "thing", "place"]
ENOUGH = 50  # labeled photos per check before the cutoffs mean something, site/notes/software/models.md
PHOTO_WORDS = "a photo of the robot after the step."


class BadLabels(ValueError):
    """labels.csv or a photo cannot be used. The text names the line."""


@dataclass(frozen=True)
class Photo:
    file: str
    check: str
    worked: bool
    goal: str
    thing: str
    place: str
    url: str


def read_folder(folder: Path) -> list[Photo]:
    """All photos of the folder. BadLabels with the first thing that is wrong, before anything is sent."""
    try:
        with (folder / "labels.csv").open(encoding="utf-8-sig", newline="") as file:
            rows = csv.DictReader(file)
            if rows.fieldnames != COLUMNS:
                raise BadLabels(f"labels.csv, line 1: the columns have to be {','.join(COLUMNS)}")
            photos = [_photo(folder, row, rows.line_num) for row in rows]
    except (OSError, UnicodeDecodeError, csv.Error) as wrong:
        raise BadLabels(f"labels.csv cannot be read: {wrong}") from wrong
    if not photos:
        raise BadLabels("labels.csv names no photo.")
    pairs = [(photo.file, photo.check) for photo in photos]
    if twice := next((pair for pair in pairs if pairs.count(pair) > 1), None):
        raise BadLabels(f"labels.csv names {twice[0]} twice for the check {twice[1]}.")
    return photos


def _photo(folder: Path, row: dict, line: int) -> Photo:
    where = f"labels.csv, line {line}"
    if None in row or None in row.values():
        raise BadLabels(f"{where}: {len(COLUMNS)} values are needed. Put a goal with a comma in quotes.")
    row = {name: value.strip() for name, value in row.items()}
    if row["check"] not in CHECKS:
        raise BadLabels(f"{where}: check is {row['check']!r}, it has to be one of {', '.join(CHECKS)}")
    if row["worked"] not in ("yes", "no"):
        raise BadLabels(f"{where}: worked is {row['worked']!r}, it has to be yes or no")
    if (row["check"] == "done") != bool(row["goal"]):
        raise BadLabels(f"{where}: the check done needs a goal, and the others take none")
    try:
        question_of(row["check"], row["thing"], row["place"])
    except ValueError as wrong:
        raise BadLabels(f"{where}: {wrong}") from wrong
    if not row["file"] or Path(row["file"]).name != row["file"]:
        raise BadLabels(f"{where}: {row['file']!r} is not the name of a file in this folder")
    try:
        url = file_url(folder / row["file"])
    except (OSError, ValueError) as wrong:
        raise BadLabels(f"{where}: {wrong}") from wrong
    return Photo(row["file"], row["check"], row["worked"] == "yes", row["goal"], row["thing"], row["place"], url)


async def score(client: ModelClient, photos: list[Photo], say=lambda row: None) -> list[dict]:
    rows = []
    for photo in photos:
        answer = await client.ask(veto_question(photo.check, (Picture(photo.url, PHOTO_WORDS),), photo.goal,
                                                thing=photo.thing, place=photo.place))
        row = {"file": photo.file, "check": photo.check, "worked": photo.worked, "result": answer.result}
        if answer.result == "answered":
            row |= {"yes_score": answer.data["yes_score"], "band": band(answer.data)}
        else:
            row["reason"] = answer.reason
        rows.append(row)
        say(row)
    return rows


def summary(rows: list[dict]) -> list[dict]:
    """One line per check. Photos without an answer are counted and never guessed."""
    lines = []
    for check in CHECKS:
        asked = [row for row in rows if row["check"] == check]
        if not asked:
            continue
        good = [row for row in asked if "band" in row and row["worked"]]
        bad = [row for row in asked if "band" in row and not row["worked"]]
        line = {
            "check": check, "question": CHECKS[check].question, "photos": len(asked),
            "without_answer": len(asked) - len(good) - len(bad), "worked": len(good), "did_not_work": len(bad),
            "wrong_no": sum(row["band"] == NO for row in good),
            "missed": sum(row["band"] == NO_OBJECTION for row in bad),
            "unsure": sum(row["band"] == UNSURE for row in good + bad),
            "enough_photos": len(good) + len(bad) >= ENOUGH,
        }
        if good and bad:
            lowest, highest = min(row["yes_score"] for row in good), max(row["yes_score"] for row in bad)
            line |= {"lowest_when_worked": lowest, "highest_when_not": highest, "separate": lowest > highest}
        lines.append(line)
    return lines


def words(line: dict) -> str:
    text = (f"{line['check']}: {line['photos']} photos, {line['without_answer']} without an answer. "
            f"Wrong no: {line['wrong_no']} of {line['worked']}. Missed: {line['missed']} of {line['did_not_work']}. "
            f"Unsure: {line['unsure']}.")
    if "separate" in line:
        text += (f" Lowest number when it worked {line['lowest_when_worked']:.2f}, highest when not "
                 f"{line['highest_when_not']:.2f}: {'apart' if line['separate'] else 'they overlap'}.")
    return text + ("" if line["enough_photos"] else f" Too few photos to set cutoffs; about {ENOUGH} are needed.")


async def run(photos: list[Photo], keys, endpoint: str = CAMPUS, say=print) -> dict:
    client = ModelClient(CALLER, FixedSlots(slot("veto", VETO_MODEL, endpoint)), keys)
    try:
        rows = await score(client, photos, lambda row: say(
            f"{row['file']} ({row['check']}, {'worked' if row['worked'] else 'did not work'}): "
            + (f"{row['yes_score']:.2f} {row['band']}" if "band" in row else f"no answer, {row['reason']}")))
    finally:
        await client.aclose()
    lines = summary(rows)
    for line in lines:
        say(words(line))
    return {"at": round(time.time()), "model": VETO_MODEL, "photos": rows, "checks": lines}


def main(endpoint: str = CAMPUS) -> int:
    asked = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    asked.add_argument("folder", type=Path)
    asked.add_argument("--out", type=Path, help="write the numbers of every photo into this file")
    asked = asked.parse_args()
    try:
        photos = read_folder(asked.folder)
    except BadLabels as wrong:
        print(f"not run: {wrong}")
        return 1
    keys, reason = ready(endpoint)
    if keys is None:
        print(f"not run: {reason}")
        return 1
    if asked.out:
        asked.out.parent.mkdir(parents=True, exist_ok=True)  # now, because afterwards the calls would be lost
    result = asyncio.run(run(photos, keys, endpoint))
    if asked.out:
        asked.out.write_text(json.dumps(result, indent=1) + "\n", "utf-8")
    return 0 if all("band" in row for row in result["photos"]) else 1


if __name__ == "__main__":
    sys.exit(main())
