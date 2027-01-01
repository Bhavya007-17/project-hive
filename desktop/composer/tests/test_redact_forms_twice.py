"""A password in a form that was written into another form, such as XML inside XML, and one with a letter outside of ASCII."""

import html
import json
import urllib.parse

import pytest

from .test_break_redact import everything, pytestmark, run  # noqa: F401


def percent(word: str) -> str:
    return urllib.parse.quote(word, safe="")


FORMS = {
    "XML in XML": lambda word: html.escape(html.escape(word)),
    "an address in an address": lambda word: percent(percent(word)),
    "an address in XML": lambda word: html.escape(f"a&b={percent(word)}"),
    "JSON in JSON": lambda word: json.dumps(json.dumps(word)),
    "JSON with only ASCII": json.dumps,
    "UTF-8": lambda word: word,
    "XML in an address": lambda word: percent(html.escape(word)),
    "JSON in an address in XML": lambda word: html.escape(f"a&b={percent(json.dumps(word))}"),
}
LATIN = "Gr8Müle/Kx27vQ".encode("latin-1")


@pytest.mark.parametrize("form", FORMS)
@pytest.mark.parametrize("password", ['Gr8Mule&"Kx27vQ', "Gr8Müle/Kx27vQ"])
def test_no_part_of_the_password_stays(tmp_path, password, form):
    _, cleaned, place = run(tmp_path, ("deploy_config", "wifi.yaml", f"wifi_password: '{password}'\n".encode()),
                            ("deploy_config", "a.txt", f"first line\ntry {FORMS[form](password)} first\nlast line\n".encode()))
    seen = everything(cleaned, place)
    assert "Kx27vQ" not in seen and "Gr8M" not in seen
    assert "first line" in seen and "last line" in seen


def test_a_password_in_a_file_that_is_not_utf_8(tmp_path):
    _, cleaned, place = run(tmp_path, ("deploy_config", "wifi.yaml", b"wifi_password: '" + LATIN + b"'\n"),
                            ("deploy_config", "a.txt", b"first line\ntry Gr8M%FCle%2FKx27vQ or " + LATIN + b" first\nlast line\n"))
    seen = everything(cleaned, place)
    assert "Kx27vQ" not in seen and "Gr8M" not in seen and "last line" in seen


def test_a_password_in_a_sentence_is_hidden_in_xml_too(tmp_path):
    _, cleaned, place = run(tmp_path, ("user_doc", "a.md", b"The password is Robots&Cats2024 for the whole lab.\n"),
                            ("deploy_config", "a.xml", b"<a>\n<b>type Robots&amp;Cats2024 first</b>\n<c>0.5</c></a>\n"))
    seen = everything(cleaned, place)
    assert "Cats2024" not in seen and "<c>0.5</c>" in seen


def test_code_that_was_hidden_beside_a_password_stays_in_the_other_files(tmp_path):
    """The filter hides the whole line after such a title. The line is no secret, and it stays where nothing says so."""
    line = "colcon build --packages-select px4_msgs"
    _, cleaned, place = run(tmp_path, ("user_doc", "a.md", f"# Password\n{line}\n".encode()),
                            ("deploy_config", "build.yaml", f"steps:\n  - run: {line}\n".encode()))
    text = {path.name: path.read_text() for path in place.rglob("*") if path.is_file()}
    assert line not in text["a.md"] and line in text["build.yaml"]


def test_a_file_that_is_named_in_a_hidden_line_stays(tmp_path):
    _, cleaned, place = run(tmp_path, ("user_doc", "a.md", b"The password is asked by ps4_controller.launch.py at the start.\n"),
                            ("deploy_config", "ps4_controller.launch.py", b"speed = 0.5\n"))
    assert any(path.name == "ps4_controller.launch.py" for path in place.rglob("*"))
