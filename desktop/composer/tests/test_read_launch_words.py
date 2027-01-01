"""Launch files of real robots that the wild rounds of stage 2 showed: the folder of an include stands in a variable."""

import pytest

from hive_composer.describe import startup
from hive_composer.read import launch, tree
from hive_composer.read.code import File
from hive_composer.read.items import Found

from .test_break_parse import PACKAGE, PYTHON
from .test_read_environment import read

HEAD = """import os
from ament_index_python.packages import get_package_share_directory
def generate_launch_description():
    name = 'mower'
    share = get_package_share_directory(name)
"""


def included(body):
    found = Found()
    launch.read(File("code1", "a.launch.py", (HEAD + body).encode()), "mower", found)
    return [one.file.replace("//", "/") for one in found.launch if one.what == "include"]


@pytest.mark.parametrize("path", [
    "os.path.join(share, 'launch', 'gps.launch.py')",
    "[share, '/launch/gps.launch.py']",
    "[os.path.join(share, 'launch/gps.launch.py')]",
    "share + '/launch/gps.launch.py'",
    "f'{share}/launch/gps.launch.py'",
])
def test_an_include_keeps_the_path_behind_the_variable_with_its_folder(path):
    body = f"    return LaunchDescription([IncludeLaunchDescription(PythonLaunchDescriptionSource({path}))])\n"
    assert included(body) == ["mower/launch/gps.launch.py"]


def test_a_path_that_stands_in_a_variable_itself():
    body = "    gps = os.path.join(share, 'launch', 'gps.launch.py')\n    return LaunchDescription([IncludeLaunchDescription(gps)])\n"
    assert included(body) == ["mower/launch/gps.launch.py"]


def test_a_variable_that_names_itself_ends():
    body = "    share = share + '/launch'\n    return LaunchDescription([IncludeLaunchDescription([share, '/gps.launch.py'])])\n"
    assert included(body) == ["launch/gps.launch.py"]


def test_a_word_that_only_a_run_knows_is_not_left_out_of_the_path():
    """Without it the path would name another file, perhaps one that is there."""
    body = ("    return LaunchDescription([IncludeLaunchDescription([share, '/launch/', LaunchConfiguration('which'), "
            "'.launch.py'])])\n")
    assert included(body) != ["mower/launch/.launch.py"] and "which" in included(body)[0]


@pytest.mark.parametrize("path", [
    "os.path.join(os.path.dirname(__file__), 'gps.launch.py')",
    "Path(__file__).parent / 'gps.launch.py'",
    "os.path.join(given, 'gps.launch.py')",
    "PathJoinSubstitution([ThisLaunchFileDir(), 'gps.launch.py'])",
])
def test_a_folder_in_front_that_nobody_can_read_leaves_the_end_of_the_path(path):
    assert included(f"    return LaunchDescription([IncludeLaunchDescription({path})])\n") == ["gps.launch.py"]


@pytest.mark.parametrize("path", [
    "PathJoinSubstitution([FindPackageShare('mower'), 'launch', 'gps.launch.py'])",
    "PathJoinSubstitution([FindPackageShare(package=name), 'launch', [which, '.launch.py']])",
    "get_package_share_path('mower') / 'launch' / 'gps.launch.py'",
    "str(Path(share) / 'launch/gps.launch.py')",
    "os.path.join(share, 'launch', which + '.launch.py')",
    "(share + '/launch/' 'gps.launch.py')",
])
def test_every_usual_way_to_build_the_path(path):
    body = f"    which = 'gps'\n    return LaunchDescription([IncludeLaunchDescription(PythonLaunchDescriptionSource({path}))])\n"
    assert included(body) == ["mower/launch/gps.launch.py"]


def test_variables_that_double_each_other_and_a_very_deep_line_come_to_an_end():
    doubled = "".join(f"    a{one} = a{one + 1} + a{one + 1}\n" for one in range(60)) + "    a60 = 'x'\n"
    deep = " + ".join(["'x'"] * 5000)
    for path in ("a0", deep):
        file, = included(f"{doubled}    return LaunchDescription([IncludeLaunchDescription({path})])\n")
        assert len(file) <= 400


def test_a_file_in_which_the_filter_hid_too_much_is_read_to_its_end():
    """Python cannot open it, and its tree has no beginning."""
    text = """    name = re.sub(r'_+', '_', name).strip('_')
    name = NAMES.get(compact_token<hidden>
    if name is None:
    if not isinstance(value, str) or not value.strip():
    if name == 'auto':
    if name == 'true':
    if name == 'false':
    raise ValueError("""
    assert tree.PYTHON.parse(text.encode()).root_node.type == "ERROR"
    launch.read(File("code1", "a.launch.py", text.encode()), "mower", Found())


SETUP = "from setuptools import setup\nsetup(name='own', packages=['own'], entry_points={'console_scripts': ['ready = own.ready:main']})\n"
NODE = {"package": "own", "executable": "ready", "name": "ready", "namespace": "left"}


def started(folder, text, name="up.launch.py"):
    """The one launch entry, the topic /ready of its program, and the facts."""
    built = read(folder, {"package.xml": PACKAGE, "setup.py": SETUP, "own/ready.py": PYTHON, f"launch/{name}": text})
    (node,), (topic,) = built["launch_nodes"], [one for one in built["facts"] if one["kind"] == "topic"]
    return node, topic, built


def python_node(more="", **changed):
    words = ", ".join(f"{key}={value!r}" for key, value in (NODE | changed).items())
    return f"def generate_launch_description():\n    return LaunchDescription([Node({words}{more})])\n"


def hidden(built):
    return [one for one in built["gaps"] if "secret filter" in one["text"]]


@pytest.mark.parametrize("name, text", [
    ("up.launch.py", python_node(", remappings=[('<hidden>', '<hidden>')]")),
    ("up.launch.py", python_node(", remappings=[('/ready', '/<hidden>')]")),
    ("up.launch.py", python_node(", arguments=['--ros-args', '-r', '<hidden>']")),
    ("up.launch.xml", "<launch><node pkg='own' exec='ready'><remap from='&lt;hidden&gt;' to='/b'/></node></launch>\n"),
    ("up.launch.yaml", "launch:\n- node:\n    pkg: own\n    exec: ready\n    remap:\n    - from: /ready\n      to: '<hidden>'\n"),
    ("up.launch.py", python_node(package="<hidden>")),
    ("up.launch.py", python_node(executable="<hidden>")),
])
def test_a_word_of_a_launch_file_that_the_filter_hid_leaves_the_name_of_the_topic_open(tmp_path, name, text):
    node, topic, built = started(tmp_path, text, name)
    assert startup.sure_name(built, topic) is None
    assert not [one for one in node["renames"] if "<hidden>" in one["from"] + one["to"]]
    assert node.get("package") != "<hidden>" != node.get("program") and len(hidden(built)) == 1


def test_a_hidden_name_namespace_setting_and_file_are_not_read(tmp_path):
    more = ", parameters=['/opt/<hidden>.yaml', {'speed': '<hidden>'}], arguments=['--ros-args', '-p', 'rate:=a<hidden>']"
    node, _, built = started(tmp_path, python_node(more, name="<hidden>", namespace="a<hidden>"))
    assert (node["name"], node["namespace"]) == ("{hidden}", "a{hidden}")
    assert [(one.get("name"), one.get("value"), one.get("file")) for one in node["settings"]] == [
        ("rate", None, None), (None, None, None), ("speed", None, None)]
    assert len(hidden(built)) == 1


def test_a_hidden_default_of_a_launch_argument_is_asked(tmp_path):
    text = "<launch><arg name='side' default='&lt;hidden&gt;'/><node pkg='own' exec='ready'/></launch>\n"
    assert [one["name"] for one in started(tmp_path, text, "up.launch.xml")[2]["unclear"]] == ["side"]


def test_a_launch_file_in_which_nothing_was_hidden_keeps_its_words(tmp_path):
    node, topic, built = started(tmp_path, python_node(", remappings=[('/ready', '/hidden')]"))
    assert startup.sure_name(built, topic) == "/hidden" and node["namespace"] == "left" and not hidden(built)
