"""After the filter a launch file can still be opened, and nothing of what was hidden comes back."""

import ast
import builtins
import keyword
import re
import time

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
    (f"f([{{'password': get('{SECRET}'), 'rate': 5}}])\nz = 1\n", "f([{'password': \"<hidden>\", \"<hidden>\": \"<hidden>\"}])"),
    (f"n = Node(package='a', parameters=[{{'password': get('{SECRET}')}}], namespace='left')\n",
     "n = Node(package='a', parameters=[{'password': \"<hidden>\"}], namespace=\"<hidden>\")"),
    (f"a = Declare('password', default_value='{SECRET}', description='x')\n", "a = Declare('password', default_value=\"<hidden>\", description=\"<hidden>\")"),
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


# Code of real robots in which nothing is secret. The filter takes the words token and pass for the name of a secret.
CODE = {
    "def read_token(value):\n    return value.strip()\n\n\nname = read_token(value)\n": "def read_token(value):",
    "class A:\n    def __init__(self, target: str | None = None, token: str | None = None) -> None:\n        self.target = target\n":
        "    def __init__(self, target: str | None = None, token: \"<hidden>\" = None) -> None:",
    "from .token import with_token\nx = with_token\n": "from .token import with_token",
    "from .token import with_token\n": "from .token import hidden_1",
    "def f(name):\n    return Result(name, PASS, 'fine', 1234)\n": None,
    "def f(x):\n    print(f\"PASS: {x}\")\n    return x\n": "    print(f\"PASS: <hidden>\")",
    "def f():\n    \"\"\"It must pass all\n    of them.\n    \"\"\"\n    return 1\n": None,
    "class A:\n    def f(self):\n        self.user_name = getpass.getuser()\n": None,
    "class A:\n    def f(self):\n        pass  # the token is there\n\n    def g(self):\n        return 1\n": None,
    "a = {'token': 7, 'b': [1, 2]}; c = f(token=7, d=(3, 4))\n": None,
}


@pytest.mark.parametrize("code", CODE)
def test_code_that_holds_no_secret_can_be_opened_again(tmp_path, no_scanner, monkeypatch, code):  # noqa: F811
    result = cleaned(tmp_path / "with", "a.launch.py", code)
    ast.parse(result)
    assert CODE[code] is None or CODE[code] in result.split("\n")
    monkeypatch.setattr(mend, "mend", lambda *_: None)
    shown = cleaned(tmp_path / "without", "a.launch.py", code)
    new = {word for word in re.findall(r"\w+", result) if not re.fullmatch(r"_?hidden_?\d*", word)} - set(re.findall(r"\w+", shown))
    assert not {word for word in new if not keyword.iskeyword(word) and word not in dir(builtins) and word not in mend.KEPT}


def test_two_hidden_places_in_one_line():
    before = b"f(token='abc', b=1); g(token='abc', c=2)\n"
    after = mend._python(before, b"f(token=<hidden>, b=1); g(token=<hidden>\n")
    assert after == b"f(token=\"<hidden>\", b=1); g(token=\"<hidden>\", hidden_1=\"<hidden>\")\n"


@pytest.mark.parametrize("before, now, after", [
    ("a = 0.12345, 1\n", "a = 0.12<hidden>\n", "a = 0.12<hidden>, \"<hidden>\"\n"),  # 0.125 would be another number
    ("a = f(x, 12345)\n", "a = f(<hidden>45)\n", "a = f(\"<hidden>\", <hidden>45)\n"),
    ("a = f(x)  # so it is\n", "a = f(<hidden> is\n", "a = f(\"<hidden>\")  #  is\n"),
    ("a = f(secret_name)\n", "a = f(sec<hidden>\n", "a = f(sec_hidden)\n"),
    ("a = f('abc', 'def')\n", "a = f(<hidden>ef')\n", "a = f(\"<hidden>\", '<hidden>ef')\n"),
    ("from a import b\n", "from a impor<hidden>b\n", "from a import b\n"),
    ("a = 'abcdef', f(\n", "a = 'a<hidden>f', f(\n", "a = 'a<hidden>f', f(\n"),
])
def test_a_place_that_cuts_a_word_in_two(before, now, after):
    assert mend._python(before.encode(), now.encode()).decode() == after


@pytest.mark.parametrize("line", [
    "pass_through = False", "use_auth = True", "token = None  # not yet", "self.pass_through = False", "login: bool = False",
])
def test_a_plain_true_false_or_none_is_no_secret_and_keeps_its_meaning(line):
    """As a text it would be true, and the launch file would start the other program."""
    start = line.index("=") + 2
    code = f"def f(self, sim, a):\n    {line}\n    return [a for a in sim if a]\n"
    after = mend._python(code.encode(), code.replace(line[start:], "<hidden>").encode()).decode()
    assert line.split("  #")[0] in after
    compile(after, "a.launch.py", "exec")


ARGUMENTS = [
    ("password = DeclareLaunchArgument('password', default_value=EnvironmentVariable(name='A', default_value='{}'))",
     'password = DeclareLaunchArgument("<hidden>", default_value="<hidden>")'),
    ("password = DeclareLaunchArgument(name='password', default_value='{}', choices=['{}', 'b'], description='x')",
     'password = DeclareLaunchArgument(name="<hidden>", default_value="<hidden>", choices=["<hidden>", "<hidden>"], description="<hidden>")'),
    ("password = SetEnvironmentVariable('PASSWORD', get('{}'),)", 'password = SetEnvironmentVariable("<hidden>", "<hidden>",)'),
]


@pytest.mark.parametrize("line, after", ARGUMENTS)
def test_a_launch_argument_with_a_hidden_value_stays_a_launch_argument(tmp_path, no_scanner, line, after):  # noqa: F811
    """As a text in the list of a launch description it would stop the launch file, with every other node in it."""
    code = f"from launch.actions import DeclareLaunchArgument, SetEnvironmentVariable\n{line.replace('{}', SECRET)}\nx = [password]\n"
    assert after in cleaned(tmp_path, "a.launch.py", code).split("\n")


DECIDES = [
    "password = get('{}')\nif password:\n    start = 1\n",
    "password = get('{}')\nstart = 1 if not password else 2\n",
    "password = get('{}')\nlogin = password.strip()\nstart = [1, 2][login == 'none']\n",
    "class A:\n    def f(self):\n        self.password = get('{}')\n\n    def g(self):\n        while self.password:\n            pass\n",
    "password = '{}'\nif password:\n    start = 1\n",  # the filter left it readable
    "password = \"\"\"{}\nx\"\"\"; a = 1\nif password:\n    start = 1\n",
    "password = f'{}'\nif password:\n    start = 1\n",
    "def f(password=get('{}')):\n    return 1 if password else 2\n",
    "from a import Node, LaunchConfigurationEquals\na = DeclareLaunchArgument('password', default_value=get('{}'))\n"
    "b = Node(condition=LaunchConfigurationEquals('password', 'none'))\n",
    "a = DeclareLaunchArgument('password', default_value=get('{}'))\nb = LaunchConfiguration('password').perform(c)\nif b == 'none':\n    start = 1\n",
]


@pytest.mark.parametrize("code", DECIDES)
def test_a_hidden_value_that_decides_something_stops_the_file(tmp_path, no_scanner, code):  # noqa: F811
    """Nobody knows which way the real value goes, so no name stands for it, and Python says so."""
    result = cleaned(tmp_path, "a.launch.py", code.format(SECRET))
    ast.parse(result)
    assert mend.UNKNOWN in result


def test_a_hidden_value_that_only_goes_to_a_node_stops_nothing(tmp_path, no_scanner):  # noqa: F811
    code = f"password = get('{SECRET}')\nif sim:\n    start(parameters=[{{'password': password}}])\n"
    assert mend.UNKNOWN not in cleaned(tmp_path, "a.launch.py", code)


@pytest.mark.parametrize("line, after", [
    ('   "says": "The low pass filter of the arm",', '   "says": "<hidden>",'),
    ('   "password": "abc"', '   "password": "<hidden>"'),
    ('   "pass_through": false,', '   "pass_through": false,'),
    ('    "--password abc"', '    "<hidden>"'),
])
def test_a_result_of_the_sandbox_can_be_read_again(line, after):
    """The filter took the closing quote as well, and every node of the launch file was lost."""
    start = line.index("pass ") + 5 if "pass " in line else line.index("abc") if "--" in line else line.find(":") + 2
    before, now, wanted = ((' "nodes": [\n' + one + "\n ]\n").encode() for one in (line, line[:start] + "<hidden>", after))
    assert mend._json(before, now) == wanted


def test_a_hidden_key_of_a_result_comes_back_only_when_it_stands_at_another_place():
    before = '{\n "name": "a",\n "name": "b",\n "hunter2": [\n  "c"\n ]\n}'
    now = '{\n "name": "a",\n<hidden>\n<hidden>\n<hidden>"\n ]\n}'
    wanted = '{\n "name": "a",\n "name": "<hidden>",\n "<hidden>": [\n  "<hidden>"\n ]\n}'
    assert mend._json(before.encode(), now.encode()).decode() == wanted


def test_a_big_file_is_mended_in_seconds():
    code = "".join(f"a{number} = f(password='x{number}', b=[1, 2])\n" for number in range(3000))
    started = time.perf_counter()
    after = mend._python(code.encode(), re.sub("'x.*", "<hidden>", code).encode())
    assert ast.parse(after) and time.perf_counter() - started < 5


def test_a_text_that_is_whole_or_empty_is_not_marked(tmp_path, no_scanner):  # noqa: F811
    """EnvironmentVariable('PWD') became 'PWD<hidden>', another variable, and an empty password became a true one."""
    code = "password = ''\nhere = Join([EnvironmentVariable('PWD'), custom_config]),\nb = custom_config\nif password:\n    start = 1\n"
    assert cleaned(tmp_path, "a.launch.py", code) == code
