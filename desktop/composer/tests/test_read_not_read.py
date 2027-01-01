"""No file of a package is passed over without a word: a parser takes it, or a sentence counts it and says why."""

import os
import re
import shutil
from pathlib import Path

import pytest

from hive_composer.read import parse, pipeline

CLONE = Path.home() / "composer-work/repos/agilexrobotics__bunker_ros2"

FILES = {
    "own/package.xml": "<package><name>own</name><version>1.0.0</version></package>",
    "own/src/own.cpp": "int main() {}\n",
    "own/config/own.yaml": "own:\n  ros__parameters:\n    speed: 0.3\n",
    "own/msg/Order.msg": "string word\n",
    "own/meshes/own.dae": "<COLLADA/>\n",
    "own/README.md": "Own.\n",
    "own/test/test_own.py": "def test_own(): pass\n",
    "own/examples/try.py": "print()\n",
    "off/COLCON_IGNORE": "",
    "off/package.xml": "<package><name>off</name></package>",
    "off/src/off.cpp": "int main() {}\n",
}
TAKEN = {"own/package.xml", "own/src/own.cpp", "own/config/own.yaml"}


def test_every_file_is_read_or_counted_with_its_reason(tmp_path):
    for name, content in FILES.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(content, encoding="utf-8")
    found = parse.read_folder(tmp_path)
    said = [one for one in found.gaps if ".not_read_" in one["id"]]
    assert all(one["blocks"] == "nothing" for one in said)
    counted = {one["id"].rpartition("_read_")[2]: int(re.search(r": (\d+)", one["text"])[1]) for one in said}
    assert counted == {"not_built": 3, "interface": 1, "skipped": 1, "example": 1, "mesh": 1, "other": 1}
    assert sum(counted.values()) + len(TAKEN) == len(FILES)
    assert any("own/msg/Order.msg" in one["text"] for one in said)


@pytest.mark.skipif(not os.environ.get("BETTERLEAKS") or not CLONE.is_dir(),
                    reason="NOT RUN: BETTERLEAKS or the clone of the Bunker is missing")
def test_no_file_of_a_real_robot_is_passed_over(tmp_path, monkeypatch):
    taken, one_file = set(), parse._one

    def noted(file, *rest):
        if read := one_file(file, *rest):
            taken.add(file.name)
        return read

    def fetch(repo, commit, folder):
        shutil.copytree(CLONE, folder, ignore=shutil.ignore_patterns(".git"), symlinks=True)

    monkeypatch.setattr(parse, "_one", noted)
    message = {"schema": "hive.intake/v1", "robot_id": "rover-01", "not_provided": [], "by": "Tester", "inputs": [
        {"kind": "code", "repo": "https://example.org/made-up/r", "commit": "1" * 40, "path": "."}]}
    done = pipeline.read(message, tmp_path, Path(os.environ["BETTERLEAKS"]), "rover-01", fetcher=fetch)
    files = done.intake.taken[0].files
    taken |= {name for name in files if name.rpartition("/")[2] == "package.xml"}
    counted = sum(int(re.search(r": (\d+)", one["text"])[1]) for one in done.facts["gaps"] if ".not_read_" in one["id"])
    binary = [name for name, about in files.items() if about["kind"] == "binary" and name not in taken]
    assert counted and len(taken) + counted + len(binary) == len(files)
