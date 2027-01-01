"""A password planted in the code shows up in no output and no stored file."""

import os
from pathlib import Path

import pytest

import hive_models.clean_copy
from hive_composer.read import intake, parse, redact

PROGRAM = Path(os.environ.get("BETTERLEAKS", ""))
SECRET = "hunter2-Zq8rT4mW"
CODE = {"src/wifi.yaml": f"ssid: lab\npassword: {SECRET}\n".encode(), "src/a.cpp": b"int a;\n"}


@pytest.fixture
def no_scanner(monkeypatch):
    """The scan is replaced, so only the field filter works. test_the_real_program runs both."""
    monkeypatch.setattr(hive_models.clean_copy, "scan", lambda program, folder: [])


def taken(tmp_path, files=CODE):
    def fetch(repo, commit, folder):
        for name, content in files.items():
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_bytes(content)

    message = {"schema": "hive.intake/v1", "robot_id": "rover-01", "not_provided": [], "by": "Tester", "inputs": [
        {"kind": "code", "repo": "https://git.example/r", "commit": "a" * 40, "path": "src"}]}
    return intake.take(message, tmp_path, fetcher=fetch)


def nowhere(tmp_path, what):
    return not any(what.encode() in path.read_bytes() for path in tmp_path.rglob("*") if path.is_file())


def test_the_secret_is_nowhere_on_the_disk_and_the_lines_stay(tmp_path, no_scanner):
    found = redact.clean(taken(tmp_path), tmp_path, PROGRAM)
    text = (found.folders["code1"] / "src/wifi.yaml").read_text()
    assert text == "ssid: lab\npassword: <hidden>\n"
    assert nowhere(tmp_path, SECRET)
    assert {"input": "code1", "file": "src/wifi.yaml", "line": 2} == {k: found.hidden[0][k] for k in ("input", "file", "line")}
    assert SECRET not in repr(found)


def test_a_shape_is_not_searched_for_secrets_and_is_counted(tmp_path, monkeypatch):
    """The arms of one maker hold 700 MB of shapes as text. The search took nine minutes, and nothing reads a shape."""
    shapes = {"src/arm/meshes/link_1.dae": b"<COLLADA/>\n", "src/arm/meshes/link_2.STL": b"solid link\n", "src/arm/a.obj/b.yaml": b"c: 1\n"}
    seen = []
    monkeypatch.setattr(hive_models.clean_copy, "scan", lambda program, folder: seen.extend(
        path.relative_to(folder).as_posix().partition("/")[2] for path in folder.rglob("*") if path.is_file()) or [])
    handed = taken(tmp_path, CODE | shapes)
    found = redact.clean(handed, tmp_path, PROGRAM)
    assert set(seen) == {*CODE, "src/arm/a.obj/b.yaml"}
    said = [gap["text"] for gap in parse.read(handed, found).gaps if gap["id"] == "code1.not_read_mesh"]
    assert said == ["Files not read, 3-D shapes of parts, which decide nothing here: 2."]


def test_the_original_goes_away_also_when_the_scan_fails(tmp_path, monkeypatch):
    def broken(program, folder):
        raise redact.NotClean("Betterleaks gave no report.")

    monkeypatch.setattr(hive_models.clean_copy, "scan", broken)
    with pytest.raises(redact.NotClean):
        redact.clean(taken(tmp_path), tmp_path, PROGRAM)
    assert nowhere(tmp_path, SECRET)


def test_only_a_folder_that_intake_made_is_deleted(tmp_path):
    (tmp_path / "keep").mkdir()
    redact.remove_original(tmp_path / "keep", tmp_path / "place")
    assert (tmp_path / "keep").is_dir()


def pdf(text: str) -> bytes:
    """A made-up one-page PDF with this text."""
    stream = f"BT /F1 12 Tf 50 700 Td ({text}) Tj ET".encode()
    parts = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
             b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
             b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
             b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, places = b"%PDF-1.4\n", []
    for number, part in enumerate(parts, 1):
        places.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, part)
    table = b"".join(b"%010d 00000 n \n" % place for place in places)
    return out + b"xref\n0 %d\n0000000000 65535 f \n%strailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(parts) + 1, table, len(parts) + 1, len(out))


def test_a_clean_pdf_gives_its_pages_and_one_with_a_password_is_not_read(tmp_path, no_scanner):
    files = CODE | {"src/good.pdf": pdf("The payload is 2 kg"), "src/bad.pdf": pdf(f"password: {SECRET}")}
    found = redact.clean(taken(tmp_path, files), tmp_path, PROGRAM)
    assert found.documents["code1"] == {"src/good.pdf": ["The payload is 2 kg"]}
    assert any(e["file"] == "src/bad.pdf" and "page 1" in e["why"] for e in found.left_out)
    assert not list(found.folders["code1"].rglob("*.pdf"))
    assert nowhere(tmp_path, SECRET) and SECRET not in repr(found)


@pytest.mark.skipif("BETTERLEAKS" not in os.environ, reason="$BETTERLEAKS does not name the program")
def test_the_real_program(tmp_path):
    token = "ghp_" + "Ab3dE6gH9jK2mN5pQ8sT1vW4yZ7cF0xR2uL5"
    files = {"src/b.py": f'URL = "x"\nSETTING = "{token}"\n'.encode()}
    found = redact.clean(taken(tmp_path, files), tmp_path, PROGRAM)
    assert nowhere(tmp_path, token)
    assert (found.folders["code1"] / "src/b.py").read_text().splitlines()[0] == 'URL = "x"'


def test_a_pdf_with_a_page_that_the_filter_cannot_read_is_left_out_whole(tmp_path, no_scanner, monkeypatch):
    """A page with a zero byte is no text, so nobody has looked for a secret on it."""
    class Page:
        def __init__(self, text):
            self.extract_text = lambda: text

    class Pdf:
        pages = [Page("The payload is 2 kg"), Page(f"\0 password: {SECRET}")]

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

    monkeypatch.setattr(redact.pdfplumber, "open", lambda path: Pdf())
    found = redact.clean(taken(tmp_path, CODE | {"src/manual.pdf": pdf("x")}), tmp_path, PROGRAM)
    assert found.documents.get("code1", {}) == {}
    assert any(e["file"] == "src/manual.pdf" and e["input"] == "code1" for e in found.left_out)
    assert nowhere(tmp_path, SECRET) and SECRET not in repr(found)
