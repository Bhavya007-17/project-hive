"""Two readings of the same code give the same facts, matches and description, byte for byte.

Each reading is its own process with its own folder and its own order of sets (PYTHONHASHSEED). It needs Betterleaks
and, for the three robots of task s3, their clones. Up to the description; the package and its hash come with configure.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

CLONES = Path.home() / "composer-work/repos"
BETTERLEAKS = os.environ.get("BETTERLEAKS", "")
ROBOTS = {"bunker": ("agilexrobotics__bunker_ros2", "wheeled_base"),
          "jpl_rover": ("nasa-jpl__osr-rover-code", "wheeled_base"),
          "so101": ("ros-physical-ai__ros2_so_arm", "fixed_arm"),
          "px4_drone": (None, "multirotor")}  # the made-up drone with the made-up parameter file


def reading(name: str, folder: Path) -> str:
    """One reading of one robot, as one text."""
    from hive_composer import shapes
    from hive_composer.describe import manifest
    from hive_composer.library import load
    from hive_composer.match import find
    from hive_composer.read import pipeline
    from robots import made_up

    clone, body = ROBOTS[name]
    uploads = folder / "uploads"
    uploads.mkdir(parents=True)
    if clone is None:
        message, fetch = made_up.message("gray_camera_drone", uploads), made_up.fetcher
    else:
        commit = subprocess.run(["git", "-C", str(CLONES / clone), "rev-parse", "HEAD"], check=True,
                                capture_output=True, text=True).stdout.strip()
        message = {"schema": "hive.intake/v1", "robot_id": "rover-01", "not_provided": ["deploy_config"], "by": "Tester",
                   "inputs": [{"kind": "code", "repo": "https://example.org/made-up/" + clone, "commit": commit,
                               "path": "."}]}

        def fetch(repo, commit, target):
            shutil.copytree(CLONES / clone, target, symlinks=True, ignore=shutil.ignore_patterns(".git"))

    read = pipeline.read(message, folder / "work", Path(BETTERLEAKS), message["robot_id"], uploads, fetch)
    library = load(drafts=True)
    matches = find.match(read.facts, library, body, message, "jazzy")
    description = manifest.describe(read.facts, matches, library, message["robot_id"], body)
    return "\n".join(shapes.write(read.facts) if at == 0 else repr_json(one)
                     for at, one in enumerate((read.facts, matches, description))) + \
        "\n" + " ".join(shapes.content_hash(one) for one in (read.facts, matches, description))


def repr_json(message: dict) -> str:
    import json

    return json.dumps(message, ensure_ascii=False, indent=1)


@pytest.mark.parametrize("name", ROBOTS)
def test_two_readings_are_the_same(name, tmp_path):
    clone = ROBOTS[name][0]
    if not BETTERLEAKS or clone and not (CLONES / clone).is_dir():
        pytest.skip("NOT RUN: it needs BETTERLEAKS and the clone of this robot")
    texts = []
    for seed in ("1", "2"):
        folder, out = tmp_path / f"run{seed}", tmp_path / f"out{seed}.txt"
        subprocess.run([sys.executable, __file__, name, str(folder), str(out)], check=True,
                       env=os.environ | {"PYTHONHASHSEED": seed})
        texts.append(out.read_text("utf-8"))
        assert str(tmp_path) not in texts[-1], "the folder of the run is in the output"
    assert texts[0] == texts[1]


if __name__ == "__main__":
    Path(sys.argv[3]).write_text(reading(sys.argv[1], Path(sys.argv[2])), encoding="utf-8")
