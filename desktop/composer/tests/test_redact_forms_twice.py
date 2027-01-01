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


@pytest.mark.parametrize("password", ["Gr8Mule.Kx27vQ", "Gr8Mule_Kx27vQ", "Gr8Mule:Kx27vQ", "Gr8Mule,Kx27vQ", "Gr8Mule(Kx27vQ"])
def test_a_password_of_a_camera_address_is_hidden_in_the_other_files(tmp_path, password):
    """In a sentence a word with such a sign is a file or a topic. Between the name of a user and the address it is not."""
    _, cleaned, place = run(tmp_path, ("deploy_config", "camera.yaml", f"url: rtsp://pilot:{password}@192.0.2.7:554/live\n".encode()),
                            ("deploy_config", "a.txt", f"first line\ntype {password} or {percent(password)} first\nlast line\n".encode()))
    seen = everything(cleaned, place)
    assert "Kx27vQ" not in seen and "Gr8Mule" not in seen
    assert "first line" in seen and "last line" in seen


def test_the_name_of_the_user_in_an_address_stays(tmp_path):
    honest = "the pilot of pilot_station1 flies, pilot%5Fstation1 and operator_12 look on\n"
    _, _, place = run(tmp_path, ("deploy_config", "camera.yaml", b"a: rtsp://pilot:Gr8Mule.Kx27vQ@192.0.2.7/live\nb: rtsp://pilot_station1:Gr8Mule.Kx27vQ@192.0.2.7/live\n"),
                      ("deploy_config", "a.txt", honest.encode()))
    assert next(place.rglob("a.txt")).read_text() == honest


def test_a_token_that_stands_alone_in_an_address(tmp_path):
    _, cleaned, place = run(tmp_path, ("deploy_config", "a.repos", b"url: https://Gr8Mule_Kx27vQ@example.org/lab.git\n"),
                            ("deploy_config", "a.txt", b"first line\nGr8Mule_Kx27vQ or Gr8Mule%5FKx27vQ\nlast line\n"))
    seen = everything(cleaned, place)
    assert "Kx27vQ" not in seen and "first line" in seen and "last line" in seen


@pytest.mark.parametrize("code, honest", [
    ('PASSWORD = os.path.join(MAIN_DIR_1, "keys")', 'logs = os.path.join(MAIN_DIR_1, "logs")'),
    ('client.connect(password=os.environ.get("BRIDGE_2_WORD", None), port=1883)', 'name = os.environ.get("BRIDGE_2_NAME", None)'),
    ("password=None if robot_1 else token_2", "value=None if robot_1 else other"),
    ("token=self.token if robot_1 else None", "other=self.token"),
    ("MQTT_PASSWORD=${BRIDGE_2_WORD} ros2 launch bridge_2 a.launch.py", "echo ${BRIDGE_2_WORD} bridge_2"),
])
def test_code_behind_an_equals_sign_is_no_password(tmp_path, code, honest):
    """A word with an open bracket is the start of a call: a shell line cannot hold it without quotes."""
    _, _, place = run(tmp_path, ("deploy_config", "keys.py", f"{code}\n".encode()), ("deploy_config", "other.py", f"{honest}\n".encode()))
    assert next(place.rglob("other.py")).read_text() == f"{honest}\n"
