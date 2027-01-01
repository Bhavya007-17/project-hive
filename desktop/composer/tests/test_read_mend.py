"""After the filter a launch file can still be opened, and nothing of what was hidden comes back."""

import ast
import builtins
import keyword
import re
import time

import pytest
import yaml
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
    ("a.yaml", f"password: [{SECRET}\n"),  # it was no YAML before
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


@pytest.mark.parametrize("before, now, after", [  # lines of depthai-ros, clearpath_robot and common_interfaces
    ("raise E(f'Expected {token!r}. No flags; pass literal {kind}')\n", "raise E(f'Expected {token<hidden>\n", "raise E(f'Expected {token}<hidden>')\n"),
    ("print(f\"All: {'PASS' if passed else 'FAIL'} ({len(a)})\")\n", "print(f\"All: {'PASS<hidden>\n", "print(f\"All: {'PASS'}<hidden>\")\n"),
    ("x = f'| {a} | {b.ljust(3)} | {(c if d else \"\").ljust(4)} |'\n", "x = f'| {a} | {b<hidden>\n", "x = f'| {a} | {b}<hidden>'\n"),
    ("x = f'{f(a[0], b)} and pass {c}'\n", "x = f'{f(a[0<hidden>\n", "x = f'{f(a[0])}<hidden>'\n"),
    ("x = f'{a}({b} pass)'\n", "x = f'{a}({b<hidden>\n", "x = f'{a}({b}<hidden>'\n"),
    ("x = f'{a:>3} {f\"{b} pass\"}'\n", "x = f'{a:>3} {f\"{b<hidden>\n", "x = f'{a:>3} {f\"{b}\"}<hidden>'\n"),
    ("x = f'{token} pass {c}'\n", "x = f'{tok<hidden>\n", "x = f'{tok_hidden}<hidden>'\n"),
    ("x = f'{a} pass {{b}} {c}'\n", "x = f'{a} pass {{<hidden>\n", "x = f'{a} pass {{<hidden>'\n"),
    ("x = f'{a} pass {b}'\n", "x = f'{a} pass <hidden>\n", "x = f'{a} pass <hidden>'\n"),
    ("assert a, \\\n  'Pass an array \\\n   with types.'\nb = 1\n", "assert a, \\\n  'Pass <hidden>\n<hidden>\nb = 1\n",
     "assert a, \\\n  'Pass <hidden>\\\n<hidden>'\nb = 1\n"),
])
def test_a_text_that_was_cut_in_one_of_its_values_or_at_the_end_of_a_line_is_closed(before, now, after):
    ast.parse(before), ast.parse(after)
    assert mend._python(before.encode(), now.encode()).decode() == after


MODELS = {  # lines of ros2_kortex, franka_ros2 and franka_description; the filter took the end of the comment, the tag or the quote
    "kortex": ('<robot xmlns:xacro="http://www.ros.org/wiki/xacro">\n  <xacro:arg name="username" default="{}" />\n'
               '  <xacro:arg name="password" default="{}" />\n  <xacro:arg name="port" default="10000" />\n</robot>\n',
               {"username": "<hidden>", "password": "<hidden>", "port": "10000"}),
    "comment": ('<robot>\n  <!-- aligned with the axis of \'direction\' you pass along.        -->\n'
                '  <!--                                           -->\n  <arg name="port" default="1"/>\n</robot>\n', {"port": "1"}),
    "warning": ('<robot>\n  <!-- pass the policy on -->\n  <async policy="a" thread_priority="5"/>\n  <arg name="port" default="1"/>\n</robot>\n',
                {"port": "1"}),
    "element": ('<robot>\n  <param name="a">1</param><password>{}</password><arg name="port" default="1"/>\n</robot>\n', None),
}


@pytest.mark.parametrize("text, defaults", MODELS.values(), ids=MODELS)
def test_a_model_keeps_its_tags_when_a_part_of_a_line_was_hidden(tmp_path, no_scanner, text, defaults):  # noqa: F811
    root = etree.fromstring(cleaned(tmp_path, "a.urdf.xacro", text.replace("{}", SECRET)).encode())
    found = {one.get("name"): one.get("default") for one in root if one.get("default")}
    assert defaults is None or found == defaults


def test_the_parameters_of_a_macro_keep_their_names(tmp_path, no_scanner):  # noqa: F811
    """The filter marked the spaces in front of the word password, and the macro had a parameter <hidden>password."""
    text = ('<robot xmlns:xacro="http://www.ros.org/wiki/xacro">\n  <xacro:macro name="arm" params="\n    username\n    password\n'
            '    port:=1">\n    <param name="password">${password}</param>\n    <param name="port">${port}</param>\n  </xacro:macro>\n</robot>\n')
    macro, = etree.fromstring(cleaned(tmp_path, "a.xacro", text).encode())
    assert macro.get("params").split() == ["username", "password", "port:=1"]
    assert [(one.tag, one.text) for one in macro] == [("param", "<hidden>"), ("param", "<hidden>")]  # the filter took the next line too


XML_DECIDES = [
    '<xacro:arg name="password" default="{}"/>\n<xacro:if value="${password == \'x\'}"><a/></xacro:if>',
    '<xacro:property name="b" value="${{}}"/>\n<a n="${1 if b else 2}"/>'.replace("{}", "password='{}'"),
    '<xacro:macro name="m" params="password:={} c"><xacro:unless value="${password}"><a/></xacro:unless></xacro:macro>',
    '<arg name="password" default="{}"/>\n<node pkg="a" exec="b" if="$(eval \'$(var password) == 1\')"/>',
]


@pytest.mark.parametrize("text", XML_DECIDES)
def test_a_hidden_value_that_decides_something_in_a_model_keeps_it_closed(tmp_path, no_scanner, text):  # noqa: F811
    text = f'<robot xmlns:xacro="http://www.ros.org/wiki/xacro">\n{text.replace("{}", SECRET)}\n</robot>\n'
    etree.fromstring(text)
    with pytest.raises(etree.XMLSyntaxError):
        etree.fromstring(cleaned(tmp_path, "a.xacro", text).encode())


@pytest.mark.parametrize("condition, decides", [("${c}", True), ("${d == 1}", False)])
def test_what_was_made_of_a_hidden_value_decides_too(condition, decides):
    model = (f'<r><arg name="a-b" default="&lt;hidden&gt;"/><property name="c" value="$(arg a-b)"/><property name="d" value="1"/>'
             f'<if value="{condition}"/></r>')
    assert mend._model_decides(model.encode()) == decides


def test_a_tag_that_nobody_knows_keeps_the_model_closed(tmp_path, no_scanner):  # noqa: F811
    """With a made-up name for it, xacro would copy it, and what it says would be lost unseen."""
    text = f'<robot>\n <password>{SECRET}</password><arm_of_ours reach="1"/>\n</robot>\n'
    assert "arm_of_ours" not in cleaned(tmp_path, "a.xacro", text)
    with pytest.raises(etree.XMLSyntaxError):
        etree.fromstring((tmp_path / "clean/repo1/src/a.xacro").read_bytes())


SETTINGS = {  # septentrio_gnss_driver, axis_camera and made-up ones
    'a:\n  login:\n    user: ""\n    password: ""\n  rate: 5\n': {"a": {"login": {"<hidden>": ""}, "rate": 5}},
    "a:\n  - user: {}  # the password\n    rate: 5\n  - user: b\n    rate: 6\n": {"a": [{"user": "<hidden>", "rate": 5}, {"user": "b", "rate": 6}]},
    "a:\n  # pass it on with the token of the robot\n  rate: 5\n": {"a": {"rate": 5}},
    "a: {password: '{}', rate: 5}\nb: 1\n": None,
    "a:\n  token: '{}'\n  on: true  # low pass filter\n  rate: 5\n": None,
}


@pytest.mark.parametrize("text", SETTINGS)
def test_a_settings_file_can_be_read_again(tmp_path, no_scanner, text):  # noqa: F811
    result = yaml.safe_load(cleaned(tmp_path, "a.yaml", text.replace("{}", SECRET)))
    assert SETTINGS[text] is None or result == SETTINGS[text]


@pytest.mark.parametrize("before, now, after", [
    ("a: 'x y'  # so\nb: 1\n", "a: 'x <hidden>\nb: 1\n", "a: 'x <hidden>'  # <hidden>\nb: 1\n"),
    ("a: [1, 'x', y]\na: 2\n", "<hidden>\na: 2\n", "a: [<hidden>, '<hidden>', <hidden>]\na: 2\n"),
    ("hunter2: 5\nb: true\nc: |\n  x\n", "<hidden>\nb: <hidden>\nc: <hidden>\n  x\n", "<hidden>: <hidden>\nb: true\nc: |\n  x\n"),
    ("- a: 1\n- b: 2\n", "<hidden>\n- b: 2\n", "- <hidden>: <hidden>\n- b: 2\n"),
])
def test_the_signs_of_a_settings_file_come_back_and_no_word(before, now, after):
    assert mend._yaml(before.encode(), now.encode()).decode() == after
