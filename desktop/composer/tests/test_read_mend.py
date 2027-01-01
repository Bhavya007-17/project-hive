"""After the filter a launch file can still be opened, and nothing of what was hidden comes back."""

import ast

import pytest
from lxml import etree

from hive_composer.read import mend, redact
from .test_read_redact import PROGRAM, SECRET, no_scanner, nowhere, taken  # noqa: F401


def cleaned(tmp_path, name, text):
    found = redact.clean(taken(tmp_path, {f"src/{name}": text.encode()}), tmp_path, PROGRAM)
    assert nowhere(tmp_path, SECRET)
    result = (found.folders["code1"] / "src" / name).read_text()
    assert result.count("\n") == text.count("\n")
    return result


@pytest.mark.parametrize("code, line", [
    ("x = {\n 'password': os.getenv('NTRIP_PASSWORD', ''),\n 'port': 1,\n}\n", " 'password': \"<hidden>\","),
    (f"f(user='me', password=get('{SECRET}'))\n", "f(user='me', password=\"<hidden>\")"),
    (f"f([{{'password': get('{SECRET}'), 'rate': 5}}])\nz = 1\n", "f([{'password': \"<hidden>\"}])"),
    (f"a = Declare('password', default_value='{SECRET}', description='x')\n", "a = Declare('password', default_value=\"<hidden>\")"),
    ("x = dict(password=os.getenv(\n  'NTRIP'), port=3)\n", 'x = dict(password="<hidden>"'),
    ("password = secret()\nq = [password, 1]\n", 'password = "<hidden>"'),
])
def test_python_can_be_opened_again(tmp_path, no_scanner, code, line):  # noqa: F811
    result = cleaned(tmp_path, "a.launch.py", code)
    ast.parse(result)
    assert line in result.split("\n")


@pytest.mark.parametrize("name", ["a.launch.xml", "a.launch", "a.urdf.xacro"])
def test_xml_can_be_opened_again(tmp_path, no_scanner, name):  # noqa: F811
    text = f'<launch>\n <arg name="password" default="{SECRET}" description="x"/>\n <arg name="b" default="5"/>\n</launch>\n'
    root = etree.fromstring(cleaned(tmp_path, name, text).encode())
    assert [one.get("default") for one in root] == ["<hidden>", "5"]


@pytest.mark.parametrize("name, text", [
    ("a.py", f"password = '{SECRET}'\n"),  # the filter left it readable
    ("a.py", f"password = ({SECRET}\n"),  # it was no Python before
    ("a.yaml", f"password: {SECRET}\n"),
    ("a.xml", f"<password>{SECRET}</password>\n"),  # the filter took a part of the tag: nobody knows what stood there
])
def test_what_needs_no_mending_or_cannot_be_mended_stays_as_the_filter_left_it(tmp_path, no_scanner, monkeypatch, name, text):  # noqa: F811
    result = cleaned(tmp_path / "with", name, text)
    monkeypatch.setattr(mend, "mend", lambda *_: None)
    assert result == cleaned(tmp_path / "without", name, text)
