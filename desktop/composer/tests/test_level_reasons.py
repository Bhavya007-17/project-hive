"""Every match has one level and a written reason for it (`composer.level`), on whole robots: the three of task s3 and the
four made-up ones, among them the PX4 drone. With draft bricks, which nobody approved, and without a model, so no L2."""

import shutil
import subprocess
from pathlib import Path

import pytest

from hive_composer import shapes
from hive_composer.describe import manifest
from hive_composer.library import load
from hive_composer.match import find
from hive_composer.read import pipeline

from .robots import made_up
from .test_same_twice import BETTERLEAKS, CLONES
from .test_same_twice import ROBOTS as MAIN

BODIES = {name: body for name, (clone, body) in MAIN.items() if clone} | {name: one["body"] for name, one in made_up.ROBOTS.items()}
PROOF = {"L4": ("exact", "uses the released package"), "L3": ("structure", "Type, role and context fit")}


def matches_of(name: str, folder: Path) -> dict:
    """The matches of a robot, read from its code."""
    (uploads := folder / "uploads").mkdir()
    if name in made_up.ROBOTS:
        message, fetch = made_up.message(name, uploads), made_up.fetcher
    else:
        clone = CLONES / MAIN[name][0]
        commit = subprocess.run(["git", "-C", str(clone), "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
        message = {"schema": "hive.intake/v1", "robot_id": "rover-01", "not_provided": ["deploy_config"], "by": "Tester",
                   "inputs": [{"kind": "code", "repo": "https://example.org/robot", "commit": commit, "path": "."}]}

        def fetch(repo, commit, target):
            shutil.copytree(clone, target, symlinks=True, ignore=shutil.ignore_patterns(".git"))

    facts = pipeline.read(message, folder / "work", Path(BETTERLEAKS), message["robot_id"], uploads, fetch).facts
    return find.match(facts, load(drafts=True), BODIES[name], message, "jazzy")


@pytest.mark.parametrize("name", BODIES)
def test_every_match_says_why_it_has_its_level(name, tmp_path):
    if not BETTERLEAKS or name in MAIN and not (CLONES / MAIN[name][0]).is_dir():
        pytest.skip("NOT RUN: it needs BETTERLEAKS and the clone of this robot")
    matches = matches_of(name, tmp_path)
    gaps = {one["id"]: one["text"] for one in manifest._not_bound(matches)}
    assert matches["matches"]
    for one in matches["matches"]:
        why, tried = one["why"], [attempt for attempt in one["tried"] if attempt["brick"] == one["brick"]]
        assert one["level"] in ("L4", "L3", "L1", "L0") and why.strip() and why.endswith("."), one
        if one["level"] in PROOF:  # the reason is that of the proof, and it names the place
            how, words = PROOF[one["level"]]
            assert words in why and why in [attempt["why"] for attempt in tried if attempt["how"] == how and attempt["fits"]], one
        else:  # the reason is what failed, and a person reads it in the gap
            assert why in [attempt["why"] for attempt in one["tried"] if not attempt["fits"]] or not one["tried"], one
            assert gaps[one["gap"]] == why
    assert all(one["why"].startswith(shapes.NO_BRICK) for one in matches["unmatched"])
