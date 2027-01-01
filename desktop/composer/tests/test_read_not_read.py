"""No file of a package is passed over without a word: a parser takes it, or a sentence counts it and says why."""

import re

from hive_composer.read import parse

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
    assert counted == {"not_built": 3, "interface": 1, "skipped": 1, "example": 1, "other": 2}
    assert sum(counted.values()) + len(TAKEN) == len(FILES)
    assert any("own/msg/Order.msg" in one["text"] for one in said)
