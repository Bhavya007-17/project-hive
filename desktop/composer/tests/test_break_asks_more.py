"""More questions to the robot's computer, beside those of test_sandbox_asks.py. Needs gVisor and runs like test_break_expand.py."""

import pytest

from .test_break_expand import programs, said
from .test_sandbox_asks import asking
from .test_sandbox_expand import asked  # noqa: F401

pytestmark = pytest.mark.sandbox
TRY = "\n    try: found = {}\n    except Exception as wrong: found = type(wrong).__name__"
QUESTIONS = {
    "import os; found = os.path.expanduser('~/robot.yaml')": "HOME",
    "import os; found = os.access('/dev/ttyACM0', os.R_OK)": "/dev/ttyACM0",
    "import os; found = os.path.realpath('/dev/lidar')": "/dev/lidar",
    "import os; found = os.path.islink('/dev/gripper')": "/dev/gripper",
    "import os" + TRY.format("os.stat('/dev/camera')"): "/dev/camera",
    "import shutil; found = shutil.which('nvidia-smi')": "nvidia-smi",
    "import os; found = os.cpu_count()": "kind of the computer",
    "import os; found = os.getuid()": "user",
    "import socket; found = socket.getfqdn()": "host name",
    "import platform; found = platform.release()": "kind of the computer",
    "from datetime import date; found = date.today()": "time",
    "import random; found = random.random()": "chance",
    "import uuid; found = uuid.uuid4()": "chance",
    "from ament_index_python.packages import get_package_prefix as at" + TRY.format("at('realsense2_camera')"): "realsense2_camera",
    "import importlib.util; found = importlib.util.find_spec('moveit_configs_utils')": "moveit_configs_utils",
}


def test_more_answers_of_the_sandbox_are_said(asked, tmp_path):  # noqa: F811
    facts = asking(tmp_path, *QUESTIONS)
    assert programs(facts) == {"base"}
    quiet = [question for question, word in QUESTIONS.items() if not said(facts, word)]
    print("SAID", *[one["text"] for one in facts["gaps"]], sep="\nSAID ")
    assert not quiet, "QUIET " + "\nQUIET ".join(quiet)


def test_a_name_made_by_chance_is_the_same_in_every_run_or_said(asked, tmp_path):  # noqa: F811
    line = "import random, uuid; found = f'{random.random()}_{uuid.uuid4().hex[:6]}'"
    one, two = (asking(tmp_path / name, line) for name in ("one", "two"))
    assert one["launch_nodes"] == two["launch_nodes"] or said(one, "chance"), one["launch_nodes"]
