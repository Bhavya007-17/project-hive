"""Runs the Composer's own reader over every mined clone and keeps one facts file for each, outside our repository.

The bricks are mined from these files, and `hive_composer.library.check` runs the recognizers over them.

    uv run python -m hive_composer.library.survey
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from hive_composer import shapes
from hive_composer.library import clones
from hive_composer.read import facts, parse
from hive_composer.read.intake import Intake, Taken

FACTS = clones.WORK.parent / "facts"
AT_ONCE = 4


def survey(source: dict, work: Path, out: Path) -> str:
    name = clones.folder_name(source["repo"])
    folder, started = work / name, time.monotonic()
    try:
        found = parse.read_folder(folder)
        code = Taken(
            "code1",
            "code",
            ".",
            "sha256:" + hashlib.sha256(source["commit"].encode()).hexdigest(),
            commit=source["commit"],
            repository=source["repo"],
            folder=folder,
        )
        built = facts.build(found, Intake("rover-01", (code,), (), (), ()), "rover-01")
        (out / f"{name}.json").write_text(shapes.write(built), encoding="utf-8")
    except Exception as error:  # one unreadable repository must not hide the others; it is reported and counted
        return f"FAILED {name}: {type(error).__name__}: {str(error)[:200]}"
    counts = f"{len(built['facts'])} facts, {len(built['launch_nodes'])} nodes, {len(built['unclear'])} unclear"
    return f"{name}: {counts}, {time.monotonic() - started:.0f} s"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--work", type=Path, default=clones.WORK)
    parser.add_argument("--out", type=Path, default=FACTS)
    parser.add_argument("only", nargs="*", help="folder names; all when left out")
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    listed = clones.sources() + clones.sources(part="released")
    wanted = [s for s in listed if not args.only or clones.folder_name(s["repo"]) in args.only]
    with ProcessPoolExecutor(max_workers=AT_ONCE) as pool:
        lines = list(pool.map(survey, wanted, [args.work] * len(wanted), [args.out] * len(wanted)))
    for line in lines:
        print(line)
    failed = sum(line.startswith("FAILED") for line in lines)
    print(f"{len(lines) - failed} of {len(lines)} repositories read into {args.out}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
