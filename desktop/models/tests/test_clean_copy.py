"""No password reaches the copy. The scan itself is replaced here; test_betterleaks.py runs the real program."""

import re

import pytest

from hive_models import clean_copy
from hive_models.clean_copy import HIDDEN, NotClean, _hide, field_values, make

SECRET = "Xq7-Lab net"  # made up


def cleaned(text):
    return _hide(text, field_values(text))


@pytest.mark.parametrize("text", [
    f'password: "{SECRET}"',
    f"wifi_password: {SECRET}",
    f"Wifi-Password = '{SECRET}'  # speed: 3",
    f'{{"ssid": "lab", "psk": "{SECRET}", "speed": 3}}',
    f'std::string api_key_ = "{SECRET}";',
    f'std::string wifiPassword{{"{SECRET}"}};',
    f'#define WIFI_PASSWORD "{SECRET}"',
    f'this->declare_parameter("password", rclcpp::ParameterValue("{SECRET}"));',
    f"DeclareLaunchArgument('password', description='of the net (lab)',\n    default_value='{SECRET}')",
    f'<param name="wifi_password" value="{SECRET}"/>',
    f'<arg default="{SECRET}"\n     name="password"/>',
    f'<param name="password">{SECRET}</param>',
    f"<password>{SECRET}</password>",
    f"password: |\n  {SECRET}\n  {SECRET}\nspeed: 3",
    f"token:\n- {SECRET}\nspeed: 3",
    f"- name: password\n  value: {SECRET}\n- name: speed",
    f'{{"name": "password", "value": "{SECRET}"}}',
    f'config["token"] = "{SECRET}"',
    f'if token == "{SECRET}":\n    drive()',
    f'secret = """\n{SECRET}\n"""\nspeed = 3',
    f'const std::string password =\n    "{SECRET}";\nint speed = 3;',
    f"run --password {SECRET}",
    f'f("password", "a) b", "{SECRET}")',
])
def test_the_value_of_a_secret_field_is_hidden_and_no_line_moves(text):
    clean = cleaned(text)
    assert "Xq7" not in clean and "Lab net" not in clean and HIDDEN in clean
    assert clean.count("\n") == text.count("\n")
    assert re.search("password|psk|token|secret|api_key", clean, re.IGNORECASE)  # that the field exists may be known


@pytest.mark.parametrize("text", [
    "class Token:\n    speed = 3",
    "auto kind = token::number;",
    "std::string password;",
    "compass: 3\ntokenizer: x\npassword_file: /etc/x",
    'password: ""',
    "max_speed: 0.6",
])
def test_what_holds_no_value_stays_as_it_is(text):
    assert cleaned(text) == text


def test_the_words_around_the_value_stay():
    assert cleaned('{"psk": "a1", "speed": 3}') == f'{{"psk": "{HIDDEN}", "speed": 3}}'
    assert cleaned("password: a b\r\nspeed: 3\r\n") == f"password: {HIDDEN}\r\nspeed: 3\r\n"
    assert cleaned('<param name="token" value="a1" speed="3"/>') == f'<param name="token" value="{HIDDEN}" speed="3"/>'


def folder(tmp_path, **files):
    code = tmp_path / "code"
    for name, content in files.items():
        file = code / name.replace("__", "/")
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(content if isinstance(content, bytes) else content.encode())
    return code


def finds(*places):
    """A scan that finds these places in the code and nothing in the copy."""
    def scan(program, where):
        return [{"rule_id": "made-up", "location": {"path": str(where / name), "start_line": line, "end_line": last,
                                                    "start_column": start, "end_column": end}}
                for name, line, last, start, end in places] if where.name == "code" else []
    return scan


def test_the_copy_hides_finds_repeats_and_names_the_places(tmp_path, monkeypatch):
    code = folder(tmp_path, **{
        "a.yaml": 'maß: 1\nhost: "ü" key4711abc\n', "src__b.cpp": "// ask key4711abc\nint x;\n", "c.bin": b"a\0key4711abc",
        "k.pem": "one\nBEGIN\nzz\nEND x\n"})
    monkeypatch.setattr(clean_copy, "scan", finds(("a.yaml", 2, 2, 12, 21), ("k.pem", 2, 4, 1, 3)))
    copy = make(code, tmp_path / "clean", tmp_path)
    assert (copy.folder / "a.yaml").read_text("utf-8") == f'maß: 1\nhost: "ü" {HIDDEN}\n'
    assert (copy.folder / "src/b.cpp").read_text("utf-8") == f"// ask {HIDDEN}\nint x;\n"
    assert (copy.folder / "k.pem").read_text("utf-8") == f"one\n{HIDDEN}\n{HIDDEN}\n{HIDDEN} x\n"
    assert copy.hidden == [{"file": "a.yaml", "line": 2, "why": "made-up"}, {"file": "k.pem", "line": 2, "why": "made-up"},
                           {"file": "src/b.cpp", "line": 1, "why": "the same value again"}]
    assert copy.left_out == [{"file": "c.bin", "why": "It is not a text file."}]
    assert not (copy.folder / "c.bin").exists()


def test_a_password_from_a_field_is_hidden_in_the_readme_too(tmp_path, monkeypatch):
    monkeypatch.setattr(clean_copy, "scan", finds())
    code = folder(tmp_path, **{"net.yaml": "psk: robot2026  # the lab\n", "README.md": "Join with robot2026.\n"})
    copy = make(code, tmp_path / "clean", tmp_path)
    assert (copy.folder / "README.md").read_text("utf-8") == f"Join with {HIDDEN}.\n"


@pytest.mark.parametrize(("places", "words"), [
    ([("gone.txt", 1, 1, 1, 2)], "a file that was not read"),
    ([("a.txt", 9, 9, 1, 2)], "a line that is not in the file"),
    ([("a.txt", 1, 1, 5, 99)], "a place that is not in the file"),
])
def test_a_find_that_cannot_be_placed_stops_the_copy(tmp_path, monkeypatch, places, words):
    monkeypatch.setattr(clean_copy, "scan", finds(*places))
    with pytest.raises(NotClean, match=words):
        make(folder(tmp_path, **{"a.txt": "speed 3\n"}), tmp_path / "clean", tmp_path)
    assert not (tmp_path / "clean").exists()


def test_a_copy_in_which_something_is_left_is_taken_away(tmp_path, monkeypatch):
    left = [{"rule_id": "made-up", "location": {"path": str(tmp_path / "clean/a.txt"), "start_line": 1}}]
    monkeypatch.setattr(clean_copy, "scan", lambda program, where: left if where.name == "clean" else [])
    with pytest.raises(NotClean, match="a.txt line 1"):
        make(folder(tmp_path, **{"a.txt": "speed 3\n"}), tmp_path / "clean", tmp_path)
    assert not (tmp_path / "clean").exists()


def test_an_old_copy_is_never_written_over(tmp_path):
    (tmp_path / "clean").mkdir()
    with pytest.raises(NotClean, match="exists already"):
        make(folder(tmp_path, **{"a.txt": "x"}), tmp_path / "clean", tmp_path)


def test_without_the_program_there_is_no_copy(tmp_path):
    with pytest.raises(NotClean, match="gave no report"):
        make(folder(tmp_path, **{"a.txt": "x"}), tmp_path / "clean", tmp_path / "no-such-program")
