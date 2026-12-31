"""Ways past the secret filter that somebody else than the writer of redact.py thought of. Every password is made up."""

import hashlib
import os
from pathlib import Path

import pytest

from hive_composer.read import intake, redact

PASSWORD = "Gr8Mule-Kx27vQ"
PROGRAM = os.environ.get("BETTERLEAKS")
pytestmark = pytest.mark.skipif(not PROGRAM, reason="BETTERLEAKS does not name the program: the secret filter was NOT tested")


def pdf(text, extra=b""):
    """A small PDF with one line of text on its one page."""
    stream = b"BT /F1 12 Tf 20 100 Td (" + text.encode() + b") Tj ET"
    objects = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
               b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 600 200]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
               b"<</Length %d>>\nstream\n" % len(stream) + stream + b"\nendstream",
               b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    out, places = b"%PDF-1.4\n", []
    for number, one in enumerate(objects, 1):
        places.append(len(out))
        out += b"%d 0 obj\n" % number + one + b"\nendobj\n"
    table = len(out)
    out += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % place for place in places)
    return out + b"trailer<</Size 6/Root 1 0 R" + extra + b">>\nstartxref\n%d\n%%%%EOF\n" % table


def run(tmp_path, *files):
    """Hands every file in as an upload of its own and cleans them all."""
    inputs = []
    for kind, path, content in files:
        name = hashlib.sha256(content).hexdigest()
        (tmp_path / name).write_bytes(content)
        inputs.append({"kind": kind, "path": path, "content_hash": "sha256:" + name})
    message = {"schema": "hive.intake/v1", "robot_id": "rover-01", "inputs": inputs, "not_provided": [], "by": "Tester"}
    place = tmp_path / "place"
    taken = intake.take(message, place, uploads=tmp_path)
    return taken, redact.clean(taken, place, Path(PROGRAM)), place


def everything(cleaned, place):
    kept = b"\n".join(path.read_bytes() for path in place.rglob("*") if path.is_file())
    return kept.decode("latin-1") + repr(cleaned)


def test_the_test_itself_sees_a_password_that_stays(tmp_path):
    _, cleaned, place = run(tmp_path, ("param_file", "a.yaml", f"color: {PASSWORD}\n".encode()))
    assert PASSWORD in everything(cleaned, place)


def test_the_made_up_pdf_can_be_read(tmp_path):
    _, cleaned, _ = run(tmp_path, ("user_doc", "manual.pdf", pdf("The arm holds 0.5 kg")))
    assert cleaned.documents == {"user_doc1": {"manual.pdf": ["The arm holds 0.5 kg"]}}


def test_a_password_of_one_input_is_hidden_in_the_others(tmp_path):
    _, cleaned, place = run(tmp_path, ("deploy_config", "robot.env", f"ROBOT_PASSWORD={PASSWORD}\n".encode()),
                            ("param_file", "a.yaml", f"note: {PASSWORD}\n".encode()))
    assert PASSWORD not in everything(cleaned, place)


def test_a_password_of_the_code_is_hidden_in_a_manual(tmp_path):
    _, cleaned, place = run(tmp_path, ("deploy_config", "robot.env", f"ROBOT_PASSWORD={PASSWORD}\n".encode()),
                            ("user_doc", "manual.pdf", pdf(f"The color is {PASSWORD} today")))
    assert PASSWORD not in everything(cleaned, place)


def test_a_pdf_with_another_ending_is_not_taken_for_text(tmp_path):
    # No filter can look into the streams of a PDF.
    content = pdf("a manual")
    _, cleaned, place = run(tmp_path, ("user_doc", "manual.bak", content))
    assert b"%PDF-" not in b"".join(path.read_bytes() for path in place.rglob("*") if path.is_file())


@pytest.mark.parametrize("content", [
    b"%PDF-1.4\n", b"no pdf at all\n", b"", pdf("x")[:200], pdf("x").replace(b"/Kids[3 0 R]", b"/Kids[2 0 R]"),
    pdf("x").replace(b"/Count 1", b"/Count (a)"), pdf("x").replace(b"[0 0 600 200]", b"[0 0 (a) 200]"),
    pdf("x").replace(b"/Contents 4 0 R", b"/Contents 9 0 R"), pdf("x").replace(b"/Pages 2 0 R", b"/Pages 1 0 R"),
    pdf("x", b"/Encrypt<</Filter/Standard/V 1/R 2/O(a)/U(b)/P -1>>/ID[(a)(b)]"),
    pdf("x", b"/Encrypt<</Filter/None>>/ID[(a)(b)]"), pdf("x").replace(b"/Length", b"/Filter/FlateDecode/Length")])
def test_a_broken_pdf_never_ends_the_run_without_a_word(tmp_path, content):
    _, cleaned, place = run(tmp_path, ("user_doc", "manual.pdf", content), ("param_file", "a.yaml", b"a: 1\n"))
    read = cleaned.documents.get("user_doc1", {}).get("manual.pdf")
    assert (read and any(read)) or any(entry["file"] == "manual.pdf" for entry in cleaned.left_out)


def test_a_pdf_that_is_only_pictures_is_said_to_be_unread(tmp_path):
    _, cleaned, place = run(tmp_path, ("user_doc", "scan.pdf", pdf("")))
    assert any(entry["file"] == "scan.pdf" for entry in cleaned.left_out)


def test_the_originals_go_away_when_the_filter_fails(tmp_path):
    name = hashlib.sha256(b"a: 1\n").hexdigest()
    (tmp_path / name).write_bytes(b"a: 1\n")
    message = {"schema": "hive.intake/v1", "robot_id": "rover-01", "not_provided": [], "by": "Tester",
               "inputs": [{"kind": "param_file", "path": "a.yaml", "content_hash": "sha256:" + name}]}
    taken = intake.take(message, tmp_path / "place", uploads=tmp_path)
    with pytest.raises(redact.NotClean):
        redact.clean(taken, tmp_path / "place", Path("/no/such/program"))
    assert [path for path in (tmp_path / "place").rglob("*") if path.is_file()] == []


def from_repository(tmp_path, path, files, links=()):
    """One input that is a folder of a repository, with a fetcher that writes these files."""
    def fetcher(repo, commit, folder):
        for name, content in files.items():
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_bytes(content)
        for name, to in links:
            (folder / name).symlink_to(to)

    inputs = [{"kind": "code", "path": path, "repo": "https://example.org/made-up", "commit": "1" * 40}]
    message = {"schema": "hive.intake/v1", "robot_id": "rover-01", "inputs": inputs, "not_provided": [], "by": "Tester"}
    place = tmp_path / "place"
    taken = intake.take(message, place, fetcher=fetcher)
    return taken, redact.clean(taken, place, Path(PROGRAM)), place


def test_a_pdf_beside_the_handed_in_folder_is_not_kept_as_text(tmp_path):
    """The whole repository is copied, but only the PDFs of the handed-in folder were taken out."""
    code = f'password: "{PASSWORD}"\n'.encode()
    _, cleaned, place = from_repository(tmp_path, "driver", {
        "driver/a.yaml": code, "docs/manual": pdf(f"Log in with {PASSWORD}"), "docs/two.pdf": pdf("The login is on the label")})
    assert PASSWORD not in everything(cleaned, place)
    assert not [path for path in (place / "clean").rglob("*") if path.is_file() and path.read_bytes().startswith(b"%PDF-")]


def test_a_password_in_the_name_of_a_file_is_hidden(tmp_path):
    taken, cleaned, place = from_repository(tmp_path, "driver", {
        "driver/a.yaml": f'password: "{PASSWORD}"\n'.encode(), f"driver/{PASSWORD}.txt": b"x\n"})
    names = [path.as_posix() for path in place.rglob("*")]
    assert PASSWORD not in repr(cleaned) + repr(names)


@pytest.mark.skipif(os.name == "nt", reason="Windows makes no links without a right: links were NOT tested here")
def test_a_link_out_of_the_repository_brings_nothing_in(tmp_path):
    (tmp_path / "own_key").write_text(PASSWORD)
    (tmp_path / "own_folder").mkdir()
    (tmp_path / "own_folder/key.yaml").write_text(PASSWORD)
    taken, cleaned, place = from_repository(tmp_path, "driver", {"driver/a.yaml": b"rate: 5\n"}, [
        ("driver/b.yaml", tmp_path / "own_key"), ("driver/more", tmp_path / "own_folder")])
    assert PASSWORD not in everything(cleaned, place)
    assert {one["file"] for one in taken.left_out} == {"driver/b.yaml", "driver/more"}
