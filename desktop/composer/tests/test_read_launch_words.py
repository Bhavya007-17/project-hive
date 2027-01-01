"""Launch files of real robots that the wild rounds of stage 2 showed: the folder of an include stands in a variable."""

import pytest

from hive_composer.read import launch
from hive_composer.read.code import File
from hive_composer.read.items import Found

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
