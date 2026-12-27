"""The first test: asks every candidate of the table the same questions and writes its score into the table.

    uv run python -m hive_models.score_models --out FOLDER [--job decide] [--table desktop/models/candidates.json]

Without --job it asks all candidates on the free campus service. The done judge draws on the HokieAI allowance, so it
only runs when it is named: --job done_judge. A score is the share of right answers, from 0 to 1. When a call got no
answer at all there is no score, because then nobody measured it. Nothing is ever marked as picked; a person does that.
"""

import argparse
import asyncio
import json
import sys
import tempfile
import time
from dataclasses import replace
from datetime import date
from pathlib import Path

from hive_common.model_services import CAMPUS_URL, hokieai_url
from hive_common.models import ModelClient

from .first_questions import DRAWN, JOBS, VERSION, Question, questions
from .live import ready
from .slots import CALLER, FixedSlots, slot

TABLE = Path(__file__).parents[1] / "candidates.json"
PAID = "done_judge"


async def measure(client: ModelClient, asked: list[Question], calls_file: Path) -> dict:
    """One candidate: every question once. `score` is None when a call got no answer."""
    async def one(question: Question) -> dict:
        answer = await client.ask(replace(question.ask, calls_file=calls_file))
        row = {"question": question.name, "result": answer.result, "points": question.points}
        if answer.record:
            row["seconds"] = round(answer.record["ended_at"] - answer.record["sent_at"], 1)
        if answer.result == "answered":
            wrong = question.wrong(answer)
        else:
            wrong = [answer.reason] * question.points
        return row | {"right": question.points - len(wrong), "wrong": wrong, "answer": answer.data or answer.text}

    rows = await asyncio.gather(*(one(question) for question in asked))
    without = sum(row["result"] not in ("answered", "unreadable") for row in rows)
    right, points = sum(row["right"] for row in rows), sum(row["points"] for row in rows)
    return {"right": right, "points": points, "without_answer": without, "score": None if without else round(right / points, 3),
            "questions": rows}


def words(result: dict) -> list[str]:
    head = f"{result['job']}, {result['model']}: "
    if result["score"] is None:
        head += f"no score, {result['without_answer']} of {len(result['questions'])} calls got no answer"
    else:
        head += f"{result['score']:.2f} ({result['right']} of {result['points']} right, {result['test']})"
    return [head] + [f"  {row['question']}: {row.get('seconds', 0):.1f} s, {'; '.join(row['wrong']) or 'right'}"
                     for row in result["questions"]]


def fill(table: Path, results: list[dict], day: str) -> None:
    """Writes the measured scores. A row without a new score stays as it is, and `picked` is never touched."""
    rows = json.loads(table.read_text("utf-8"))
    for result in results:
        for row in rows:
            if (row["job"], row["model"]) == (result["job"], result["model"]) and result["score"] is not None:
                row |= {"score": result["score"], "date": day, "test": result["test"]}
    lines = ",\n".join(f"  {json.dumps(row, ensure_ascii=False)}" for row in rows)
    table.write_text(f"[\n{lines}\n]\n", "utf-8", newline="\n")


async def run(candidates: list[dict], keys, folder: Path, say=print) -> list[dict]:
    """The candidates one after the other. Each needs its `address`."""
    client, results = ModelClient(CALLER, FixedSlots(), keys), []
    try:
        with tempfile.TemporaryDirectory() as code:
            for row in candidates:
                job, model, address = row["job"], row["model"], row["address"]
                asked = questions(job, Path(code))
                chosen = FixedSlots(slot(job, model, address, "cloud" if job == PAID else "campus"))
                about = f"{VERSION}, made-up {'drawings' if job in DRAWN else 'questions'}"
                results.append({"job": job, "model": model, "test": about} | await measure(
                    client.with_slots(chosen), asked, folder / "calls" / f"{CALLER}.jsonl"))
                say("\n".join(words(results[-1])))
                (folder / "scores.json").write_text(json.dumps(
                    {"at": round(time.time()), "results": results}, ensure_ascii=False, indent=1) + "\n", "utf-8")
    finally:
        await client.aclose()
    return results


def main(campus: str = CAMPUS_URL, hokieai: str | None = None) -> int:
    asked = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    asked.add_argument("--out", type=Path, required=True, help="a folder for the answers and the records")
    asked.add_argument("--job", choices=JOBS, help="only this job")
    asked.add_argument("--table", type=Path, default=TABLE, help="the table that gets the scores")
    asked = asked.parse_args()
    paid = asked.job == PAID
    try:
        address = (hokieai_url(Path.home()) if hokieai is None else hokieai) if paid else campus
    except ValueError as wrong:
        address, reason = "", str(wrong)
    else:
        reason = "" if address else "the address of HokieAI is not set in ~/.config/hive/hokieai.json"
    keys = None
    if address:
        keys, reason = ready(address, "hokieai" if paid else "arc")
    if keys is None:
        print(f"not run: {reason}")
        return 1
    rows = [row | {"address": address} for row in json.loads(asked.table.read_text("utf-8"))
            if row["job"] in JOBS and (row["job"] == asked.job if asked.job else row["job"] != PAID)]
    asked.out.mkdir(parents=True, exist_ok=True)
    results = asyncio.run(run(rows, keys, asked.out))
    fill(asked.table, results, date.today().isoformat())
    if not asked.job:
        print(f"Not asked: {PAID} (costs allowance, name it with --job) and planner (desktop/evals/planner tests it).")
    return 1 if any(result["score"] is None for result in results) else 0


if __name__ == "__main__":
    sys.exit(main())
