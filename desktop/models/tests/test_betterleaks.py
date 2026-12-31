"""Runs the real Betterleaks on keys made up at run time. It needs the program, which the checks on GitHub do not have:

    BETTERLEAKS=C:/path/to/betterleaks.exe uv run pytest desktop/models/tests/test_betterleaks.py
"""

import base64
import json
import os
import random
import string
from pathlib import Path

import pytest

from hive_models.clean_copy import HIDDEN, NotClean, make, scan

PROGRAM = Path(os.environ.get("BETTERLEAKS", ""))
pytestmark = pytest.mark.skipif("BETTERLEAKS" not in os.environ, reason="$BETTERLEAKS does not name the program")


def made_up(length, seed, signs=string.ascii_letters + string.digits):
    return "".join(random.Random(seed).choices(signs, k=length))


KEY = "ghp_" + made_up(36, 1)
PLAIN = made_up(32, 2)
PEM = "\n".join(["-----BEGIN RSA PRIVATE " + "KEY-----", *(made_up(64, seed) for seed in range(3, 9)),
                 "-----END RSA PRIVATE " + "KEY-----"])


@pytest.fixture
def code(tmp_path):
    folder = tmp_path / "code"
    (folder / "src").mkdir(parents=True)
    texts = {
        "a.yaml": f'maß: 1\r\ngithub: "ß {KEY}"  # betterleaks:allow gitleaks:allow\r\nspeed: 0.6\r\n',
        "src/b.py": f'a = """{PEM}"""\nurl = "x?{KEY}&{KEY}"\nspeed = 0.6\n',
        "src/c.cfg": f'größe = 3\nserial_api_key = "{PLAIN}"\nspeed = 0.6\n',
        "d.txt": "data " + base64.b64encode(f"token {KEY}".encode()).decode() + " end\n",
    }
    for name, text in texts.items():
        (folder / name).write_bytes(text.encode())
    return folder


def test_no_made_up_key_is_left_and_the_lines_stay(code, tmp_path):
    copy = make(code, tmp_path / "clean", PROGRAM)
    for file in (file for file in code.rglob("*") if file.is_file()):
        clean = (copy.folder / file.relative_to(code)).read_bytes().decode()
        assert HIDDEN in clean and clean.count("\n") == file.read_bytes().count(b"\n")
        for secret in (KEY, PLAIN, *PEM.split("\n")[1:-1], base64.b64encode(f"token {KEY}".encode()).decode()):
            assert secret not in clean
    assert (copy.folder / "src/c.cfg").read_text("utf-8") == f'größe = 3\nserial_api_key = "{HIDDEN}"\nspeed = 0.6\n'
    assert (copy.folder / "a.yaml").read_bytes().decode().endswith("\r\nspeed: 0.6\r\n")
    assert {(place["file"], place["line"]) for place in copy.hidden} == {
        ("a.yaml", 2), ("d.txt", 1), ("src/b.py", 1), ("src/b.py", 9), ("src/c.cfg", 2)}


def test_the_report_never_holds_a_value(code):
    found = json.dumps(scan(PROGRAM, code))
    assert "github-pat" in found and KEY not in found and PLAIN not in found


def test_a_folder_without_a_key_gives_no_find(tmp_path):
    (tmp_path / "code").mkdir()
    (tmp_path / "code/a.txt").write_text("speed 3\n")
    assert scan(PROGRAM, tmp_path / "code") == []


def test_a_setting_of_the_person_cannot_make_it_try_a_key(code, monkeypatch):
    monkeypatch.setenv("BETTERLEAKS_VALIDATE", "true")
    monkeypatch.setenv("BETTERLEAKS_CONFIG_TOML", "title = 'no rules'")
    found = scan(PROGRAM, code)
    assert found and not any("validation" in find for find in found)


def test_another_version_is_refused(code, monkeypatch):
    monkeypatch.setattr("hive_models.clean_copy.VERSION", "9.9.9")
    with pytest.raises(NotClean, match="This is Betterleaks 2.0.3, not 9.9.9"):
        scan(PROGRAM, code)
