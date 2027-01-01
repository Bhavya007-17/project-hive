"""After the filter a launch file can still be opened, and nothing of what was hidden comes back."""

import ast
import builtins
import keyword
import re
import time

import pytest
import yaml
from lxml import etree

from hive_composer.read import mend, parse, redact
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
    # given to a function of the file, or to what makes an object
    "def start(mode, word):\n    return 1 if word == 'a' else 2\n\n\npassword = get('{}')\nx = start(1, password)\n",
    "class A:\n    def start(self, word):\n        return 1 if word else 2\n\n    def f(self):\n        password = get('{}')\n        return self.start(password)\n",
    "def start(mode=1, *, word=None):\n    return 1 if word else 2\n\n\npassword = get('{}')\nx = start(word=password)\n",
    "class A:\n    def __init__(self, word):\n        self.it = word\n\n    def f(self):\n        return 1 if self.it else 2\n\n\npassword = get('{}')\na = A(password)\n",
    # given back by a function
    "def mode():\n    password = '{}'\n    return password\n\n\nstart = 1 if mode() == 'a' else 2\n",
    "def mode():\n    password = '{}'\n    return password\n\n\nstart = 1 if mode().startswith('a') else 2\n",
    # the ROS names under another name
    "from launch.conditions import LaunchConfigurationEquals as Eq\na = DeclareLaunchArgument('password', default_value='{}')\n"
    "b = Node(condition=Eq('password', 'none'))\n",
    "a = DeclareLaunchArgument('password', default_value='{}')\nb = Node(condition=only_if('password', 'none'))\n",
    # a list became one text, so that nobody knows how many it had: with the text there were eight nodes
    "token_sides = [get('{}'), 'right']\nx = [Node(namespace=one) for one in token_sides]\n",
    "token_sides = [get('{}'), 'right']\nfor at, one in enumerate(token_sides):\n    start(one)\n",
    "class A:\n    def f(self):\n        self.tokens = [get('{}'), 'right']\n        for one in self.tokens:\n            start(one)\n",
    "token_sides = [get('{}'), 'right']\nx = Node(name=token_sides[0])\n",  # the first letter of the text
    "token_sides = [get('{}'), 'right']\nx = Node(arguments=[*token_sides])\n",
    "token_sides = [get('{}'), 'right']\nx = Node(count=len(token_sides))\n",
    "token_sides = ['{}', 'right']\nx = [1 if one == 'left' else 2 for one in token_sides]\n",
    # a table in which nobody can look it up
    "password = get('{}')\nx = Node(package=names.get(password, 'simulated'))\n",
    "password = get('{}')\nx = Node(package=names[password])\n",
    "password = '{}'\ntry:\n    rate = int(password)\nexcept ValueError:\n    rate = 5\n",
    "def start(context, word):\n    return 1 if word == 'a' else 2\n\n\npassword = get('{}')\nx = OpaqueFunction(function=start, args=[password])\n",
]


@pytest.mark.parametrize("code", DECIDES)
def test_a_hidden_value_that_decides_something_stops_the_file(tmp_path, no_scanner, code):  # noqa: F811
    """Nobody knows which way the real value goes, so no name stands for it, and Python says so."""
    result = cleaned(tmp_path, "a.launch.py", code.replace("{}", SECRET))
    ast.parse(result)
    assert mend.UNKNOWN in result


@pytest.mark.parametrize("code", [
    "password = get('{}')\nif sim:\n    start(parameters=[{'password': password}])\n",
    "def start(word, sim):\n    return Node(parameters=[{'password': word}]) if sim else None\n\n\npassword = it = get('{}')\nx = start(it, 1)\n",
    "def start():\n    return Node(parameters=[{'password': get('{}')}])\n\n\nx = [start(), start()]\n",
    "for name, value in [('password', get('{}')), ('b', 1)]:\n    declare(name, value)\n",  # the list is there with all its entries
    "given = [{'name': 'password', 'default': get('{}')}, {'name': 'b', 'default': 1}]\nx = [declare(**one) for one in given]\n",
    "for password in ['{}', 'b']:\n    start(password)\n",
    "token_sides = ['{}', 'right']\nx = [Node(namespace=one) for one in token_sides]\n",
    "def start(context):\n    return [Node(parameters=[{'password': get('{}')}])] if context.sim else []\n\n\nx = OpaqueFunction(function=start)\n",
])
def test_a_hidden_value_that_only_goes_to_a_node_stops_nothing(tmp_path, no_scanner, code):  # noqa: F811
    result = cleaned(tmp_path, "a.launch.py", code.replace("{}", SECRET))
    ast.parse(result)
    assert mend.UNKNOWN not in result and "<hidden>" in result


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


@pytest.mark.parametrize("line", ["a{0} = a{1}\n", "def f{0}(x{0}):\n    return f{1}(x{0})\n"])
def test_a_long_way_of_a_hidden_value_is_followed_in_seconds(line):
    code = "".join(line.format(number, number + 1) for number in range(1500)) + "a1500 = f1500 = '<hidden>'\nif f0(a0):\n    start = 1\n"
    started = time.perf_counter()
    assert mend._decides(code.encode()) and time.perf_counter() - started < 5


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
    ("x = f\"\"\"{a}\"\"\"\nb = 1\n", "x = f\"\"\"{a}\"<hidden>\nb = 1\n", "x = f\"\"\"{a}\"\"\"\nb = 1\n"),  # only a part of the quote is hidden
    ("x = f(\"\"\"a\"\"\", 1)\n", "x = f(\"\"\"a\"\"<hidden>\n", "x = f(\"\"\"a\"\"\", \"<hidden>\")\n"),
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


def test_the_names_of_a_macro_and_of_a_property_come_back_when_they_are_used(tmp_path, no_scanner):  # noqa: F811
    """Without the name width:= the size was the 0.9 of the property with the same name, and nothing said so."""
    text = ('<robot xmlns:xacro="http://www.ros.org/wiki/xacro">\n  <xacro:property name="width" value="0.9"/>\n'
            '  <xacro:macro name="m" params="password:={} width:=0.5 a:=\'b c\' *e">\n    <box size="${width}"/>\n  </xacro:macro>\n'
            '  <xacro:property name="width" value="${2 * token}"/>\n</robot>\n')
    _, macro, again = etree.fromstring(cleaned(tmp_path, "a.xacro", text.replace("{}", SECRET)).encode())
    assert macro.get("params") == "password:=<hidden> width:=<hidden> <hidden>:=<hidden> *<hidden>"
    assert (again.get("name"), again.get("value")) == ("width", "${2 * token}")


MODE = '<xacro:property name="password" value="{}"/>\n<xacro:property name="mode"\n value="${password}"/>\n'
XML_DECIDES = [
    '<xacro:property name="password" value="{}"/>\n<xacro:macro name="m" params="mode">\n<xacro:if value="${mode == \'none\'}"><a/></xacro:if>\n'
    '</xacro:macro>\n<xacro:m mode="${password}"/>',
    MODE + '<joint name="a" type="${[\'revolute\', \'fixed\'][mode in [\'none\']]}"/>',
    MODE + '<joint name="a" type="${[\'revolute\', \'fixed\'][mode not in [\'none\']]}"/>',
    MODE + '<joint name="a" type="${mode and \'fixed\' or \'revolute\'}"/>',
    MODE + '<joint name="a" type="${[\'fixed\', \'revolute\'][not mode]}"/>',
    MODE + '<joint name="a" type="${dict(none=\'fixed\').get(mode, \'revolute\')}"/>',
    MODE + '<xacro:if value="${mode.strip() == \'none\'}"><a/></xacro:if>',
    MODE + '<param name="a">${mode in [\'none\']}</param>',
    '<arg name="password" default="{}"/>\n<node pkg="a" exec="b" name="$(equals $(var password) none)"/>',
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


@pytest.mark.parametrize("use", [
    '<link name="${mode}_link"/>', '<a b="${2 * (mode + 1) - c.d / 3}"/>', '<a b="${\'x\' + \'$(arg password)\'}"/>', '<a b="$(find c)/$(arg mode)"/>',
    '<xacro:m mode="${mode}"/>\n<xacro:if value="${other == \'mod\'}"><a/></xacro:if>', '<param name="a">${mode}</param>',
])
def test_a_hidden_value_that_is_only_written_down_keeps_the_model_open(tmp_path, no_scanner, use):  # noqa: F811
    text = f'<robot xmlns:xacro="http://www.ros.org/wiki/xacro">\n{MODE.replace("{}", SECRET)}{use}\n</robot>\n'
    assert etree.fromstring(cleaned(tmp_path, "a.xacro", text).encode())[0].get("value") == "<hidden>"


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


@pytest.mark.parametrize("before, now, after", [
    ('a: {b: "5\\" pipe", token: "k", "rate": 5}\n', 'a: {b: "5\\" pipe", token: <hidden>\n', 'a: {b: "5\\" pipe", token: "<hidden>", "<hidden>": <hidden>}\n'),
    ('a: ["\\"", "k", b]\n', 'a: ["\\"", <hidden>\n', 'a: ["\\"", "<hidden>", <hidden>]\n'),
])
def test_a_quote_inside_of_a_text_does_not_end_it(before, now, after):
    assert mend._yaml(before.encode(), now.encode()).decode() == after


@pytest.mark.parametrize("before, now, after", [
    ("<!-- a > b -->", "<!-- a > <hidden>", "<!-- a > &lt;hidden&gt; -->"),
    ("<![CDATA[a > b]]>", "<![CDATA[a > <hidden>", "<![CDATA[a > &lt;hidden&gt;]]>"),
])
def test_a_comment_of_a_model_ends_with_its_own_sign(before, now, after):
    assert mend._xml(before.encode(), now.encode()).decode() == after


def test_what_the_patterns_do_not_know_is_marked_and_does_not_vanish():
    assert mend._by_part(b"a: b c\n", b"a: <hidden>\n", lambda text: [], "<hidden>", set()) == b"a: <hidden>\n"


LAUNCH_DECIDES = [  # the lines of a launch file in YAML
    "- let:\n    name: password\n    value: '{}'\n- let:\n    name: mode\n    value: $(var password)\n- node:\n    pkg: a\n    if: $(var mode)\n",
    "- let:\n    name: password\n    value: '{}'\n- group:\n  - unless: $(var password)\n  - node:\n      pkg: a\n",
    "- let: {name: password, value: '{}'}\n- node:\n    pkg: a\n    name: $(eval '\"b\" if \"$(var password)\" else \"c\"')\n",
    "- let: &a\n    name: password\n    value: '{}'\n- let: *a\n- node:\n    pkg: a\n    args: [x, $(not $(var password))]\n",
]


@pytest.mark.parametrize("lines", LAUNCH_DECIDES)
def test_a_hidden_value_that_decides_something_stops_a_launch_file_in_yaml(tmp_path, no_scanner, lines):  # noqa: F811
    """ROS says "Unknown substitution", because nobody knows which way the real value goes."""
    result = cleaned(tmp_path, "a.launch.yaml", "launch:\n" + lines.replace("{}", SECRET))
    assert list(yaml.safe_load(result)) == ["launch"]
    assert f"$({mend.UNKNOWN})" in result and "<hidden>" not in result


@pytest.mark.parametrize("text", [
    "launch:\n- let:\n    name: password\n    value: '{}'\n- node:\n    pkg: $(find-pkg-share a)/$(var password)\n    if: $(var sim)\n",
    "arm:\n  launch:\n    password: '{}'\n    if: $(eval password)\n",  # settings, and no launch file
])
def test_a_hidden_value_that_decides_nothing_stays_marked_in_yaml(tmp_path, no_scanner, text):  # noqa: F811
    result = cleaned(tmp_path, "a.launch.yaml", text.replace("{}", SECRET))
    assert mend.UNKNOWN not in result and "<hidden>" in result


def test_a_letter_whose_byte_looks_like_a_blank_ends_no_value(tmp_path, no_scanner):  # noqa: F811
    """The last byte of "à" counted as a blank, so the # began a comment, and the password was empty without a mark."""
    result = yaml.safe_load(cleaned(tmp_path, "a.yaml", "a: {rate: 5, token: 1}\npassword: voilà#1\nb: 1\n"))
    assert result == {"a": {"rate": 5, "token": "<hidden>"}, "password": "<hidden>", "b": 1}


SPOKEN = {  # a hidden value with letters outside of ASCII (@); the filter takes signs of the code with it, so that each file is mended
    "a.yaml": ["a: {token: x@y@z, rate: 5}\nrate: 5\n", "a: {token: {b@: [@x, y@]}}\n", "a: {token: 1, b: x@}\npassword: @x @#y@\nb: 1\n"],
    "a.xacro": ["<robot>\n <password>\n @x y@</password>\n</robot>\n",
                '<robot>\n <arg name="password" default="@x@"/><!-- the password is @x y@-->\n</robot>\n'],
    "a.json": ['{\n "password": ["@x y@"],\n "b": 1\n}\n'],
    "a.py": ["a = f(password=g('@x@'), b='y@ @z')  # @\n", "password = [\n  '@x@',\n  'y@']\n"],
}


@pytest.mark.parametrize("letter", ["à", "Å", "ê", "名", "\u00a0"])
@pytest.mark.parametrize("name, text", [(name, text) for name, texts in SPOKEN.items() for text in texts])
def test_no_byte_of_a_hidden_letter_comes_back(tmp_path, no_scanner, name, text, letter):  # noqa: F811
    """In UTF-8 a byte of "à" and "Å" looks like a blank, and blanks come back. Of the token xàyàz three parts and two such bytes
    were left in YAML. A model with one of them could not be opened."""
    redact.clean(taken(tmp_path, {f"src/{name}": text.replace("@", letter).encode()}), tmp_path, PROGRAM)
    result = (tmp_path / "clean/repo1/src" / name).read_bytes()
    assert result.isascii() and b"hidden" in result
    assert mend.WAYS[name[2:].replace("xacro", "xml")][0](result)


def test_the_end_of_a_word_that_is_shown_is_no_name_that_is_shown():
    """The word xàf was cut at the byte of "à" that looks like a blank, so the hidden name f came back."""
    before, now = "# xàf\na = g(f)\n", "# xàf\n<hidden>\n"
    assert mend._python(before.encode(), now.encode()).decode() == "# xàf\nhidden_1 = hidden_2(hidden_3)\n"


@pytest.mark.parametrize("name, hides, line", [
    ("a.yaml", "password: [{}]\n", "e: x" + " " * 40_000 + "y\n"),
    ("a.xacro", "<r><password>{}</password>", "<![CDATA[ > <" + "a" * 40_000 + "< ]]></r>"),
    ("a.xacro", "<r><password>{}</password>", '<a b="' + "${" * 40_000 + '"/></r>'),
], ids=["blanks", "cdata", "expressions"])
def test_a_long_line_is_mended_in_seconds(tmp_path, name, hides, line):
    for folder, text in (("stage", hides.format("x")), ("clean", hides.format("<hidden>\n").partition("\n")[0])):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / name).write_text(text + "\n" * (not text.endswith("\n")) + line)
    started = time.perf_counter()
    mend.mend(tmp_path / "stage", tmp_path / "clean")
    assert time.perf_counter() - started < 5
    assert mend.WAYS[name[2:].replace("xacro", "xml")][0]((tmp_path / "clean" / name).read_bytes())


NODE = "launch:\n- node:\n    pkg: a\n    exec: b\n    # the password is only for the simulation\n    {}\n    name: c\n"  # the comment takes the next line


@pytest.mark.parametrize("line, key, value", [
    ("if: $(var sim)", "if", f"$({mend.UNKNOWN})"),
    ("unless: $(var real)", "unless", f"$({mend.UNKNOWN})"),
    ("namespace: left", "namespace", "<hidden>"),
    ("remap:\n    - {from: scan, to: left/scan}", "remap", [{"from": "scan", "to": "left/scan"}]),
    ("param:\n    - {name: rate, value: 5}", "param", [{"name": "rate", "value": 5}]),
])
def test_a_hidden_key_of_a_launch_file_in_yaml_comes_back_when_ros_gave_it(tmp_path, no_scanner, line, key, value):  # noqa: F811
    """Without its `if` a node counted as one that surely starts, and without `remap` its topics had other names."""
    node = yaml.safe_load(cleaned(tmp_path, "a.launch.yaml", NODE.replace("{}", line)))["launch"][0]["node"]
    assert node[key] == value
    assert set(node) == {"pkg", "exec", "name", key}


def test_a_node_with_a_hidden_condition_does_not_surely_start(tmp_path, no_scanner):  # noqa: F811
    cleaned(tmp_path, "a.launch.yaml", NODE.replace("{}", "if: $(var sim)"))
    node, = parse.read_folder(tmp_path / "clean/repo1").launch
    assert node.condition == f"if $({mend.UNKNOWN})"


LOST = {  # a key that nobody can know any more, outside of what belongs to a password
    "a.yaml": ["camera:\n  ros__parameters:\n    # the password is not needed\n    enable_depth: false\n    rate: 5\n",
               "camera:\n  ros__parameters:\n    # the password is not needed\n    enable_depth: false\n",  # it opened with one text as the settings
               "a: 1\ncamera: {ros__parameters: {enable_depth: false}}  # no password\n",
               "token_reader:\n  ros__parameters:\n    enable_depth: false\nb: 1\n",
               "token_space:\n  camera:\n    ros__parameters:\n      enable_depth: false\nb: 1\n"],  # a node with such a name has settings like any other
    "a.launch.yaml": ["launch:\n- node:\n    pkg: a\n    exec: b\n    # the password is in the next one\n    own_key_of_us: 5\n    name: c\n"],
}


@pytest.mark.parametrize("name, text", [(name, text) for name, texts in LOST.items() for text in texts])
def test_a_settings_file_that_lost_a_key_stays_closed(tmp_path, no_scanner, name, text):  # noqa: F811
    """enable_depth: false was lost without a word, and the camera gave a depth image."""
    yaml.safe_load(text)
    result = cleaned(tmp_path, name, text)
    with pytest.raises(yaml.YAMLError):
        yaml.safe_load(result)
    found = parse.read_folder(tmp_path / "clean/repo1")
    assert [one["about"] for one in found.gaps] == [f"src/{name}"] and not found.settings and not found.launch


@pytest.mark.parametrize("text, result", [
    ("c:\n  # the password is not needed\n  ros__parameters:\n    rate: 5\n", {"c": {"ros__parameters": {"rate": 5}}}),
    ("c:\n  rate: 5\n  # the password is not needed\n  rate_2: 6\nd:\n  rate_2: 7\n", {"c": {"rate": 5, "rate_2": "<hidden>"}, "d": {"rate_2": 7}}),
    ("c:\n  login: {user: me, port: 5}\n  # pass it on\n  rate: 5\n  # the password\n  rate: 6\n", {"c": {"login": {"<hidden>": "<hidden>"}, "rate": "<hidden>"}}),
])
def test_a_settings_file_that_lost_no_key_that_counts_can_be_read(tmp_path, no_scanner, text, result):  # noqa: F811
    assert yaml.safe_load(cleaned(tmp_path, "a.yaml", text)) == result


@pytest.mark.parametrize("value, count", [("['left', 'right']", 2), ("['left']", 1), ("(\n  'left',  # a\n  'right',\n  'arm',\n)", 3), ("[[1, 2], [3, 4]]", 2),
                                          ("[]", 0)])
def test_a_hidden_list_in_python_keeps_its_number_of_entries(tmp_path, no_scanner, value, count):  # noqa: F811
    """It was one text, and a launch file started a node for each of its letters."""
    space = {}
    exec(cleaned(tmp_path, "a.launch.py", f"token_sides = {value}\nx = [[one] for one in token_sides]\n"), space)
    assert len(space["x"]) == count and not re.search("left|right|arm|[1-4]", repr(space["x"]))


@pytest.mark.parametrize("end, opens", [("\r", True), ("\u0085", False), ("\u2028", False)])
def test_a_line_that_yaml_ends_and_the_filter_does_not_stops_nobody(tmp_path, end, opens):
    """For the scanner those letters are others, so it could not read the file, and its error came out of here."""
    shown = "# rate:\na: 1\n"
    for folder, text in (("stage", f"c: {{password: 1}}{end}rate: 5\n"), ("clean", "c: {password: <hidden>\n")):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "a.yaml").write_bytes((text + shown).encode())
    mend.mend(tmp_path / "stage", tmp_path / "clean")
    assert (mend._yaml_opens((tmp_path / "clean/a.yaml").read_bytes()) is not None) == opens


BETWEEN = ('<launch>\n <node pkg="a" exec="b"><param name="x"><![CDATA[token > 5]]></param></node>{}\n <node pkg="c" exec="d"/>\n'
           ' <node pkg="e" exec="f"><param name="y"><![CDATA[a > 5]]></param></node>\n</launch>\n')


def test_a_node_between_two_raw_texts_does_not_vanish(tmp_path, no_scanner):  # noqa: F811
    """The filter took the ]]> with it, so that all up to the next ]]> was one text, and the file could be opened."""
    root = etree.fromstring(cleaned(tmp_path, "a.launch.xml", BETWEEN.replace("{}", "")).encode())
    assert [one.get("pkg") for one in root] == ["a", "c", "e"]


def test_a_file_that_opens_only_because_a_part_of_it_vanished_is_closed(tmp_path, no_scanner):  # noqa: F811
    with pytest.raises(etree.XMLSyntaxError):
        etree.fromstring(cleaned(tmp_path, "a.launch.xml", BETWEEN.replace("{}", "<arm_of_ours/>")).encode())
    assert parse.read_folder(tmp_path / "clean/repo1").gaps


@pytest.mark.parametrize("text, result", [
    ("password: |\n  [[{,}]]\n  - x: [y]\n\n  true\nb: 2\n", "password: |\n  <hidden>\n  <hidden>\n\n  <hidden>\nb: 2\n"),
    ("password: >-\n  true: no\nb: 2\n", "password: >-\n  <hidden>\nb: 2\n"),
    ("password: |\n  true\nb: 2\n", "password: |\n  <hidden>\nb: 2\n"),
    ("a:\n- password: |2-  # {x}\n      'x': {y}\nb: 2\n", "a:\n- password: |2-  # <hidden>\n      <hidden>\nb: 2\n"),
    ("password: \"Qz[7,\n  {x}: y]\\\n  true\"  # {x}\nb: 2\n", "password: \"<hidden>\n  <hidden>\n  <hidden>\"  # <hidden>\nb: 2\n"),
    ("password: Qz[7,\n  {x}y]\nb: 2\n", "password: <hidden>\n  <hidden>\nb: 2\n"),
])
def test_of_a_hidden_text_over_several_lines_no_sign_comes_back(text, result):
    now = "\n".join(line if line == "b: 2" or not line.strip() else "<hidden>" for line in text.split("\n"))
    shown = "password a"  # both names stand somewhere else
    assert mend._yaml(f"{text}# {shown}\n".encode(), f"{now}# {shown}\n".encode()).decode() == f"{result}# {shown}\n"


@pytest.mark.parametrize("text, result", [
    ("joints: [\n  'left',  # the password\n  'right',\n  'arm']\n", ["<hidden>", "right", "arm"]),
    ("joints: [left,  # the password\n  right, 'the arm',\n  {name: 1}]\n", ["<hidden>", "<hidden>", "<hidden>", {"name": "<hidden>"}]),
    ("joints: [1, 2]  # the password\nb: 1\n", ["<hidden>", "<hidden>"]),
])
def test_a_list_over_several_lines_keeps_its_number_of_entries(tmp_path, no_scanner, text, result):  # noqa: F811
    assert yaml.safe_load(cleaned(tmp_path, "a.yaml", text))["joints"] == result
