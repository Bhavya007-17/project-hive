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


def launched(body):
    found = Found()
    launch.read(File("code1", "a.launch.py", (HEAD + body).encode()), "mower", found)
    return found


def included(body):
    return [one.file.replace("//", "/") for one in launched(body).launch if one.what == "include"]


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
    body = "    part = part + '/launch'\n    return LaunchDescription([IncludeLaunchDescription([part, '/gps.launch.py'])])\n"
    assert included(body) == ["launch/gps.launch.py"]


GPS = "IncludeLaunchDescription(os.path.join(share, 'launch', 'gps.launch.py'))"


@pytest.mark.parametrize("lines", [
    "    if real:\n        share = get_package_share_directory('mower_sim')\n    return LaunchDescription([{}])\n",
    "    gps = {}\n    share = get_package_share_directory('other')\n    return LaunchDescription([gps])\n",
    "    share += '_real'\n    return LaunchDescription([{}])\n",
    "    share, _ = find()\n    return LaunchDescription([{}])\n",
    "    with find() as share:\n        return LaunchDescription([{}])\n",
    "    for share in folders:\n        return LaunchDescription([{}])\n",
    "    return LaunchDescription([{} for share in folders])\n",
    "    for folder in folders:\n        return LaunchDescription([IncludeLaunchDescription(folder + '/launch/gps.launch.py')])\n",
    "    if share := find():\n        return LaunchDescription([{}])\n",
    "    def other():\n        nonlocal share\n        share = 'x'\n    other()\n    return LaunchDescription([{}])\n",
    "    folder = share\n    share = find()\n    return LaunchDescription([IncludeLaunchDescription(folder + '/launch/gps.launch.py')])\n",
])
def test_a_folder_that_is_written_more_than_once_is_not_read(lines):
    found = launched(lines.replace("{}", GPS))
    (file,) = [one.file for one in found.launch if one.what == "include"]
    assert file.startswith("{") and file.endswith("}/launch/gps.launch.py") and "mower" not in file
    assert [one for one in found.unclear if "share" in one.what or "folder" in one.what]


@pytest.mark.parametrize("lines", [
    "    return LaunchDescription([{}])\n\ndef other():\n    share = get_package_share_directory('other')\n    return share\n",
    "    return LaunchDescription([{}])\n\ndef other(share):\n    share = share + 'x'\n",
    "    shares = []\n    shares.append(share)\n    return LaunchDescription([{}])\n",
    "    def setup(context):\n        return [{}]\n    return LaunchDescription([OpaqueFunction(function=setup)])\n",
])
def test_a_variable_of_another_function_with_the_same_name_changes_nothing(lines):
    assert included(lines.replace("{}", GPS)) == ["mower/launch/gps.launch.py"]


def test_the_parameter_of_a_function_is_not_the_variable_around_it():
    assert included(f"    def setup(share):\n        return [{GPS}]\n    return LaunchDescription(setup('other'))\n") == ["launch/gps.launch.py"]


@pytest.mark.parametrize("path", [
    "''.join([share, '/launch/gps', '.launch.py'])",
    "os.path.join(share, 'launch', '_'.join(['gps', 'left.launch.py']))",
    "os.path.join(share, 'launch', line.join(['gps', 'left.launch.py']))",
])
def test_the_join_of_a_text_is_no_path(path):
    found = launched(f"    line = '_'\n    return LaunchDescription([IncludeLaunchDescription({path})])\n")
    (include,) = found.launch
    assert "{" in include.file and "gps/" not in include.file and found.unclear


@pytest.mark.parametrize("line, path", [
    ("import os.path as osp", "osp.join(share, 'launch', 'gps.launch.py')"),
    ("from os import path", "path.join(share, 'launch', 'gps.launch.py')"),
    ("from os.path import join", "join(share, 'launch', 'gps.launch.py')"),
    ("from os.path import join as j", "os.path.join(share, 'launch/sub', '..', 'gps.launch.py')"),
    ("", "os.path.join(share, '..', 'mower', 'launch', 'gps.launch.py')"),
    ("", "share + '/../mower/launch/gps.launch.py'"),
])
def test_the_join_of_os_path_and_the_folder_above(line, path):
    assert included(f"    {line}\n    return LaunchDescription([IncludeLaunchDescription({path})])\n") == ["mower/launch/gps.launch.py"]


@pytest.mark.parametrize("path, file", [
    ("os.path.join(share, '/opt/x/gps.launch.py')", "/opt/x/gps.launch.py"),
    ("PathJoinSubstitution([share, '/opt/x', 'gps.launch.py'])", "/opt/x/gps.launch.py"),
    ("share + '/opt/x/gps.launch.py'", "mower/opt/x/gps.launch.py"),
])
def test_a_path_that_starts_at_the_top_leaves_out_what_stands_before_it(path, file):
    assert included(f"    return LaunchDescription([IncludeLaunchDescription({path})])\n") == [file]


@pytest.mark.parametrize("name, text", [
    ("a.launch.xml", '<launch><node pkg="controller_manager" exec="spawner" args="{}"/></launch>'),
    ("a.launch.yaml", "launch:\n- node:\n    pkg: controller_manager\n    exec: spawner\n    args: {}\n"),
])
def test_a_folder_of_a_package_among_the_words_of_a_node_does_not_cut_its_file(name, text):
    """The space inside of $(find-pkg-share own) is none between two words."""
    found = Found()
    words = "arm --param-file $(find-pkg-share own)/config/c.yaml -p ../b.yaml"
    launch.read(File("code1", name, text.format(words).encode()), "own", found)
    (node,) = found.launch
    assert node.arguments == ("arm", "--param-file", "own/config/c.yaml", "-p", "../b.yaml")


@pytest.mark.parametrize("name, text", [
    ("launch/a.launch.xml", '<launch><include file="$(find-pkg-share own)/../other/launch/gps.launch.xml"/></launch>'),
    ("launch/a.launch.yaml", "launch:\n- include:\n    file: $(find-pkg-share own)/../other/launch/gps.launch.xml\n"),
])
def test_the_folder_above_in_xml_and_yaml(name, text, tmp_path):
    (include,) = read(tmp_path, {"package.xml": PACKAGE, name: text})["launch_nodes"]
    assert include["file"] == "other/launch/gps.launch.xml"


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


@pytest.mark.parametrize("path, file", [
    ("PathSubstitution(FindPackageShare('mower')) / 'config' / 'base.yaml'", "mower/config/base.yaml"),
    ("PathJoinSubstitution([FindPackageShare('mower'), 'config', 'base.yaml'])", "mower/config/base.yaml"),
    ("os.path.join(share, 'config', 'base.yml')", "mower/config/base.yml"), ("settings", "mower/config/base.yaml"),
])
def test_the_parameter_file_that_a_spawner_is_given_keeps_its_path(path, file):
    """As in ros2_control_demos: the spawner of a controller loads its settings."""
    body = f"""    settings = os.path.join(share, 'config', 'base.yaml')
    return LaunchDescription([Node(package='controller_manager', executable='spawner', arguments=['wheels', '--param-file', {path}])])
"""
    found = launched(body)
    [spawner] = found.launch
    assert spawner.arguments == ("wheels", "--param-file", file) and not found.unclear


@pytest.mark.parametrize("path", ["LaunchConfiguration('file')", "PathJoinSubstitution([FindPackageShare('mower'), LaunchConfiguration('file')])",
                                  "[LaunchConfiguration('robot'), '.yaml']"])
def test_a_parameter_file_that_only_a_run_knows_stays_open(path):
    body = f"    return LaunchDescription([Node(package='controller_manager', executable='spawner', arguments=['-p', {path}])])\n"
    found = launched(body)
    assert found.launch[0].arguments[1].startswith("{") and len(found.unclear) == 1


SPAWNER = "Node(package='controller_manager', executable='spawner', arguments=['wheels', {}])"


@pytest.mark.parametrize("words, arguments", [
    ("'-p', os.path.join(share, '..', 'other', 'config', 'a.yaml')", ("-p", "other/config/a.yaml")),
    ("'--param-file=' + os.path.join(share, 'config', 'a.yaml')", ("--param-file=mower/config/a.yaml",)),
])
def test_the_file_of_a_spawner_is_the_one_that_the_shell_gets(words, arguments):
    found = launched(f"    return LaunchDescription([{SPAWNER.format(words)}])\n")
    assert found.launch[0].arguments == ("wheels", *arguments) and not found.unclear


@pytest.mark.parametrize("words", ["'--compare', os.path.join(share, 'config', 'a.yaml')", "os.path.join(share, 'config', 'a.yaml')"])
def test_a_path_that_no_option_for_settings_stands_before_is_not_worked_out(words):
    found = launched(f"    return LaunchDescription([{SPAWNER.format(words)}])\n")
    assert found.launch[0].arguments[-1].startswith("{") and len(found.unclear) == 1


@pytest.mark.parametrize("path, own", [
    ("find('config/a.yaml')", "def find(name):\n    return os.path.join(get_package_share_directory('other'), name)\n"),
    ("finder.find('config/a.yaml')", "finder = Finder('other')\n"),
    ("get_package_share_path('config/a.yaml')", "def get_package_share_path(name):\n    return os.path.join('/opt/other', name)\n"),
    ("Path('config', 'a.yaml')", "class Path(str):\n    pass\n"),
])
def test_a_function_or_method_of_the_file_itself_is_not_the_one_of_ros(path, own):
    found = launched(f"    return LaunchDescription([{SPAWNER.format(f"'-p', {path}")}])\n{own}")
    assert found.launch[0].arguments[-1].startswith("{") and len(found.unclear) == 1


@pytest.mark.parametrize("path, gaps", [
    ("os.path.join(share, 'config', 'a.yaml')", 0), ("'/opt/robot/share/mower/config/a.yaml'", 0), ("os.path.join(share, 'config', 'gone.yaml')", 1),
    ("os.path.join(get_package_share_directory('other'), 'config', 'a.yaml')", 1),
])
def test_a_file_of_a_spawner_from_which_nothing_was_read_leaves_a_gap(path, gaps, tmp_path):
    body = HEAD + f"    return LaunchDescription([{SPAWNER.format(f"'-p', {path}")}])\n"
    facts = read(tmp_path, {"mower/package.xml": PACKAGE.format("mower"), "mower/launch/up.launch.py": body,
                            "mower/config/a.yaml": "wheels:\n  ros__parameters:\n    wheel_radius: 0.1\n"})
    assert sum("A spawner gives its controllers" in gap["text"] for gap in facts["gaps"]) == gaps


def test_the_find_of_ros_names_the_folder_of_the_package():
    path = "PathJoinSubstitution([FindPackageShare('mower').find('mower'), 'config', 'a.yaml'])"
    found = launched(f"    return LaunchDescription([{SPAWNER.format(f"'-p', {path}")}])\n")
    assert found.launch[0].arguments == ("wheels", "-p", "mower/config/a.yaml")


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


@pytest.mark.parametrize("change", ["renames.append(('/ready', '/b'))", "renames.extend(more)", "renames += more",
                                    "renames[0] = ('/ready', '/b')", "renames = more"])
def test_a_list_of_renames_that_is_changed_later_leaves_the_name_open(change, tmp_path):
    lines = "    renames = [('/other', '/c')]\n    {}\n    return"
    text = python_node(", remappings=renames").replace("    return", lines, 1)
    _, topic, built = started(tmp_path, text.replace("{}", change))
    assert startup.sure_name(built, topic) is None


def test_a_change_of_another_list_leaves_the_renames_alone(tmp_path):
    lines = "    renames = [('/ready', '/b')]\n    others.append(renames)\n    return"
    _, topic, built = started(tmp_path, python_node(", remappings=renames").replace("    return", lines, 1))
    assert startup.sure_name(built, topic) == "/b"
