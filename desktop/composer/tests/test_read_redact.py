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


POINTS = b"0.125 -1.5e-05 3\n" * 20_000
SHAPES = {
    "a.dae": b"<float_array>%s</float_array>\n<!-- %s -->\n<p>%s</p>\n",
    "a.OBJ": b"o arm\n" + b"v 0.1 -0.2 3e-05\nvn 0 0 1\nf 1/2/3 4//5 6\n" * 9000 + b"# %.0s%s%.0s\n" + b"vt 0.1 0.2\n" * 9000,
    "a.step": b"#1=CARTESIAN_POINT('',(1.,-2.E-05,3.));\r\n#2 = EDGE_CURVE ( 'NONE', #7, #8, #9, .T. ) ;\r\n" * 9000
              + b"#3=PRODUCT(%.0s'%s'%.0s,#4);\r\n" + b"#5=DIRECTION('Ctrl Pts',(0.,0.,1.));\n" * 9000,
    "a.stl": b"solid arm %.0s%s%.0s\n" + b"facet normal 0 0 1\nouter loop\nvertex 1 2 3\nendloop\nendfacet\n" * 9000,
}


@pytest.mark.parametrize("name", SHAPES)
def test_a_secret_in_a_shape_is_hidden_in_every_other_file(tmp_path, monkeypatch, name):
    """The arms of one maker hold 700 MB of shapes as text, and the search took nine minutes. So it gets them without their
    numbers. Nothing reads a shape, so none is in the clean copy."""
    shape = SHAPES[name] % (POINTS, b"api_key='%s'" % SECRET.encode(), POINTS)
    seen = []
    monkeypatch.setattr(hive_models.clean_copy, "scan", lambda program, folder: seen.extend(
        path.read_bytes() for path in folder.rglob(name)) or [])
    handed = taken(tmp_path, {f"src/meshes/{name}": shape, "src/meshes/b.stl": b"\0\1", "src/a.yaml": f"note: {SECRET}\n".encode(),
                              "src/arm/a.obj/b.yaml": b"c: 1\n"})
    found = redact.clean(handed, tmp_path, PROGRAM)
    assert nowhere(tmp_path, SECRET)
    assert sorted(path.name for path in found.folders["code1"].rglob("*") if path.is_file()) == ["a.yaml", "b.yaml"]
    assert SECRET.encode() in seen[0] and len(seen[0].replace(b"\n", b"")) < 1500
    line = shape[:shape.index(SECRET.encode())].count(b"\n") + 1
    assert [(one["file"], one["line"]) for one in found.hidden] == [("src/a.yaml", 1), (f"src/meshes/{name}", line)]
    assert not found.left_out
    said = [gap["text"] for gap in parse.read(handed, found).gaps if gap["id"] == "code1.not_read_mesh"]
    assert said == ["Files not read, 3-D shapes of parts, which decide nothing here: 1."]


@pytest.mark.parametrize("around", [b"%s", b"1 %s 2", b"1\n%s\n2", b"token: %s\n", b"v 1 2\npassword:\n  %s\n"])
@pytest.mark.parametrize("value", [b"HUNTER2ZQ8RT4MW", b"12e45e99-7+3a", b"LINE-PLANE-77f2", b"v1.vertex.99x"])
def test_only_numbers_and_the_words_of_a_shape_are_kept_from_the_search(around, value):
    text = POINTS + around % value + POINTS
    assert value in redact.without_numbers(text)
    assert redact.without_numbers(text).count(b"\n") == text.count(b"\n")


def test_a_number_behind_the_name_of_its_field_is_searched():
    text = POINTS + b"password: 1234567890 1 2 3\n" + POINTS
    assert b"password: 1234567890 1 2 3\n" in redact.without_numbers(text)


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


@pytest.mark.parametrize("behind", [b"", b"\0"])
def test_a_pdf_with_the_ending_of_a_shape_is_searched_as_a_pdf(tmp_path, no_scanner, behind):
    files = {"src/arm.stl": pdf(f"password: {SECRET}") + behind, "src/a.yaml": f"note: {SECRET}\n".encode()}
    redact.clean(taken(tmp_path, files), tmp_path, PROGRAM)
    assert nowhere(tmp_path, SECRET)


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
