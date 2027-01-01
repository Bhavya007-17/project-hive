"""What a file asks of the computer while it is read is answered here by the sandbox. Each such answer has to be said, because
only the robot knows its own. Needs gVisor and runs like test_break_expand.py."""

import pytest

from .test_break_expand import programs, read, said
from .test_sandbox_expand import asked  # noqa: F401

pytestmark = pytest.mark.sandbox
XACRO = '<robot name="r" xmlns:xacro="http://www.ros.org/wiki/xacro"><link name="$(optenv ARM_MODEL none)"/><xacro:arg name="size" default="1"/></robot>'
NODE = "    return LaunchDescription([Node(package='small_robot', executable='base', parameters=[{'found': f'{found}'}])])\n"
START = "from launch import LaunchDescription\nfrom launch_ros.actions import Node\n\n\ndef generate_launch_description():\n"
QUESTIONS = {
    "import os; found = os.path.exists('/dev/lidar')": "/dev/lidar",
    "from pathlib import Path; found = Path('/etc/robot/model').is_file()": "/etc/robot/model",
    "import glob; found = glob.glob('/dev/ttyUSB*')": "/dev",
    "import subprocess; found = subprocess.run(['uname', '-m'], capture_output=True, text=True).stdout": "uname -m",
    "import os; found = os.popen('nproc').read()": "nproc",
    "import platform; found = platform.machine()": "kind of the computer",
    "import os; found = os.uname().nodename": "host name",
    "from pathlib import Path; found = Path.home() / 'maps'": "HOME",
    "from datetime import datetime; found = datetime.now().strftime('%Y%m%d-%H%M%S-%f')": "time",
    "import time; found = time.strftime('%H%M%S'), time.time()": "time",
    "\n    try: import jetson_stats as found\n    except ImportError: found = None": "jetson_stats",
}
QUIET = {
    "import os; found = os.path.exists(os.path.dirname(__file__))": "a folder of the code",
    "import platform; found = platform.system()": "Linux on every robot",
    "import os; found = os.environ['ROS_VERSION']": "2 on every robot",
    "from ament_index_python.packages import get_package_share_directory as at; found = at('small_robot')": "a package of the code",
    "import subprocess; found = subprocess.run(['cat', __file__], capture_output=True).returncode": "a file of the code",
    "import logging; logging.getLogger('up').warning('starting'); found = 1": "the time of a log line",
    "import shutil, tempfile; found = bool(shutil.copy(__file__, tempfile.mkdtemp()))": "a copy of a file of the code",
}


def asking(tmp_path, *lines: str) -> dict:
    """A launch file that asks all of this and puts what it found into a setting."""
    return read(tmp_path, "", **{"launch/up.launch.py": START + "".join(f"    {line}\n" for line in lines) + NODE})


def test_each_answer_of_the_sandbox_is_said(asked, tmp_path):  # noqa: F811
    facts = asking(tmp_path, *QUESTIONS)
    assert programs(facts) == {"base"}
    quiet = [question for question, word in QUESTIONS.items() if not said(facts, word)]
    assert not quiet, "\n".join(quiet) + f"\n{[one['text'] for one in facts['gaps']]}"


def test_a_program_that_the_description_itself_runs_is_said(asked, tmp_path):  # noqa: F811
    """Command of ROS runs it, and not a line of the launch file. Its answer is a setting of the robot all the same."""
    facts = read(tmp_path, """Node(package="small_robot", executable="base", parameters=[{"cores": Command(["nproc"])}])""")
    assert programs(facts) == {"base"} and said(facts, "nproc")


def test_the_time_is_the_same_in_every_run(asked, tmp_path):  # noqa: F811
    line = "from datetime import datetime; import time; found = datetime.now(), time.time(), time.strftime('%H%M%S')"
    assert asking(tmp_path / "one", line)["launch_nodes"] == asking(tmp_path / "two", line)["launch_nodes"]


def test_what_is_the_same_on_every_robot_is_no_gap(asked, tmp_path):  # noqa: F811
    facts = asking(tmp_path, *QUIET)
    assert programs(facts) == {"base"}
    assert not said(facts, "sandbox"), said(facts, "sandbox")


MODEL = """from launch import LaunchDescription
from launch.substitutions import Command, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    model = Command(["xacro ", PathJoinSubstitution([FindPackageShare("small_robot"), "urdf", "r.urdf.xacro"]), " size:=2"])
    return LaunchDescription([Node(package="robot_state_publisher", executable="robot_state_publisher",
                                   parameters=[{"robot_description": model}])])
"""


def test_a_variable_that_only_the_model_of_the_robot_asks_for(asked, tmp_path):  # noqa: F811
    """The launch file hands the xacro file to another program, so nobody listens there."""
    facts = read(tmp_path, "", **{"urdf/r.urdf.xacro": XACRO, "launch/up.launch.py": MODEL})
    assert programs(facts) == {"robot_state_publisher"} and said(facts, "ARM_MODEL")
