"""One password, written as each kind of file writes it. Found in one file, it may not stay in another in its other form.
Written by the matcher while checking T40. Every password is made up."""

import html
import json
import urllib.parse

import pytest

from .test_break_redact import everything, pdf, pytestmark, run  # noqa: F401

PASSWORDS = ["Gr8&Mule-Kx27vQ", "Gr8@Mule-Kx27vQ", 'Gr8"Mule-Kx27vQ', "Gr8\\Mule-Kx27vQ", "Gr8<Mule/Kx27vQ"]
AS = {"plain": lambda word: word, "xml": html.escape, "address": lambda word: urllib.parse.quote(word, safe=""),
      "code": lambda word: json.dumps(word)[1:-1]}
SAYS_SO = {"plain": ("wifi.yaml", "wifi_password: '{}'\n"), "xml": ("wifi.xml", '<param name="wifi_password" value="{}"/>\n'),
           "address": ("wifi.txt", "tcp://pilot:{}@example.org/lab\n"), "code": ("wifi.cpp", 'const char* password = "{}";\n')}
SAYS_NOTHING = {"plain": ("a.py", "x = 1  # try {} first\n"), "xml": ("a.xml", "<note>type {} first</note>\n"),
                "address": ("a.md", "open tcp://lab.example.org/{}/x\n"), "code": ("a.cpp", 'send("{}");\n')}


@pytest.mark.parametrize("password", PASSWORDS)
@pytest.mark.parametrize("found", AS)
def test_a_password_found_in_one_form_stays_in_no_other(tmp_path, password, found):
    name, text = SAYS_SO[found]
    files = [("deploy_config", name, text.format(AS[found](password)).encode())]
    files += [("deploy_config", name, text.format(AS[form](password)).encode()) for form, (name, text) in SAYS_NOTHING.items()]
    _, cleaned, place = run(tmp_path, *files)
    seen = everything(cleaned, place)
    assert not [form for form, write in AS.items() if write(password) in seen]


def test_nor_on_a_page_of_a_pdf(tmp_path):
    _, cleaned, place = run(tmp_path, ("deploy_config", "wifi.xml", b'<param name="wifi_password" value="Gr8&amp;Mule-Kx27vQ"/>\n'),
                            ("user_doc", "manual.pdf", pdf("First start: type Gr8&Mule-Kx27vQ and press enter")))
    assert "Gr8&Mule-Kx27vQ" not in everything(cleaned, place)


def test_the_lines_around_it_stay(tmp_path):
    _, cleaned, place = run(tmp_path, ("deploy_config", "wifi.yaml", b"wifi_password: 'Gr8&Mule-Kx27vQ'\n"),
                            ("deploy_config", "a.xml", b"<a>\n<b>type Gr8&amp;Mule-Kx27vQ first</b>\n<c>0.5</c></a>\n"))
    text = next(path.read_text() for path in place.rglob("a.xml"))
    assert text.count("\n") == 3 and "<c>0.5</c>" in text and "Mule" not in text
