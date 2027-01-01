"""Fetch each mined repository at its pinned commit and print commit and license.

The clones are data. Nothing in them is built, imported or run.

    uv run python -m hive_composer.library.clones
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

SOURCES = Path(__file__).with_name("sources.yaml")
WORK = Path.home() / "composer-work" / "repos"
PARTS = ("sources", "raw", "released")
AT_ONCE = 4
FETCH_TIMEOUT_S = 600


class FetchError(Exception):
    pass


def sources(path: Path = SOURCES, part: str = "sources") -> list[dict]:
    """`sources` are the mined robot repositories, `raw` the interface definitions, `released` the drivers."""
    return yaml.safe_load(path.read_text(encoding="utf-8")).get(part, [])


def folder_name(repo: str) -> str:
    owner, name = repo.rstrip("/").removesuffix(".git").split("/")[-2:]
    return f"{owner}__{name}"


def git(folder: Path, *args: str) -> str:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_LFS_SKIP_SMUDGE": "1"}
    command = ["git", "-c", "core.autocrlf=false", "-C", str(folder), *args]
    done = subprocess.run(command, capture_output=True, text=True, env=env, timeout=FETCH_TIMEOUT_S)
    if done.returncode:
        raise FetchError(f"git {args[0]}: {done.stderr.strip()[-300:]}")
    return done.stdout.strip()


def fetch(source: dict, work: Path) -> Path:
    """Return the folder that holds exactly the pinned commit, or raise FetchError."""
    folder = work / folder_name(source["repo"])
    folder.mkdir(parents=True, exist_ok=True)
    if not (folder / ".git").is_dir():
        git(folder, "init", "--quiet")
        git(folder, "config", "core.autocrlf", "false")
        git(folder, "remote", "add", "origin", source["repo"])
    commit = source["commit"]
    if not has_commit(folder, commit):
        git(folder, "fetch", "--quiet", "--depth", "1", "origin", commit)
    git(folder, "checkout", "--quiet", "--force", "--detach", commit)
    head = git(folder, "rev-parse", "HEAD")
    if head != commit:
        raise FetchError(f"HEAD is {head}, wanted {commit}")
    return folder


def has_commit(folder: Path, commit: str) -> bool:
    try:
        git(folder, "cat-file", "-e", f"{commit}^{{commit}}")
    except FetchError:
        return False
    return True


LICENSE_WORDS = (
    ("LGPL", "GNU LESSER GENERAL PUBLIC LICENSE"),
    ("GPL", "GNU GENERAL PUBLIC LICENSE"),
    ("Apache-2.0", "Apache License"),
    ("MIT", "Permission is hereby granted, free of charge"),
    ("BSD", "Redistribution and use in source and binary forms"),
)


def license_files(folder: Path) -> list[str]:
    """License files at the top of the clone, each with what its text looks like."""
    found = []
    for path in sorted(folder.iterdir()):
        if not path.name.upper().startswith(("LICENSE", "LICENCE", "COPYING")):
            continue
        if path.is_symlink() or not path.is_file():
            continue
        text = " ".join(path.read_text(encoding="utf-8", errors="replace").split())
        names = [name for name, words in LICENSE_WORDS if words in text]
        found.append(f"{path.name}={'+'.join(names) or 'unrecognized'}")
    return found


def report_line(source: dict, work: Path) -> tuple[bool, str]:
    try:
        folder = fetch(source, work)
    except (FetchError, subprocess.TimeoutExpired) as error:
        return False, f"FAILED {source['repo']} {source['commit']}: {error}"
    files = ", ".join(license_files(folder)) or "no license file at the top"
    return True, f"{source['commit']} {folder.name} | listed: {source['license']} | {files}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--into", type=Path, default=WORK)
    parser.add_argument("--sources", type=Path, default=SOURCES)
    args = parser.parse_args(argv)
    args.into.mkdir(parents=True, exist_ok=True)
    listed = [source for part in PARTS for source in sources(args.sources, part)]
    with ThreadPoolExecutor(max_workers=AT_ONCE) as pool:
        results = list(pool.map(lambda source: report_line(source, args.into), listed))
    for _, line in results:
        print(line)
    failed = sum(not ok for ok, _ in results)
    print(f"{len(results) - failed} of {len(results)} repositories at their pinned commit in {args.into}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
