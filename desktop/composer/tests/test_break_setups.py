"""Start scripts as people write them, for the list of setups. The box is the stand-in of test_sandbox_setups.py."""

import pytest
from hive_composer.sandbox import scripts

from .test_sandbox_setups import FakeBox, Robot, launch

FILES = launch("sim.launch.py", "base.launch.py", "lidar.launch.py")


def of_the_script(tmp_path, script):
    listed = Robot(tmp_path, FILES | {"start.sh": script}).listed(FakeBox())
    return {title.replace("my_robot/launch/", "").replace(".launch.py", "") for title in listed if title.startswith("start.sh: ")}


def test_two_launch_files_in_one_branch_run_together(tmp_path):
    script = ('if [ "$1" = sim ]; then\n  ros2 launch my_robot sim.launch.py\nelse\n  ros2 launch my_robot base.launch.py &\n'
              "  ros2 launch my_robot lidar.launch.py\nfi\n")
    assert of_the_script(tmp_path, script) == {"start.sh: sim", "start.sh: base, lidar"}


def test_the_same_in_a_case(tmp_path):
    script = ('case "$1" in\n  sim)\n    ros2 launch my_robot sim.launch.py\n    ;;\n  *)\n    ros2 launch my_robot base.launch.py &\n'
              "    ros2 launch my_robot lidar.launch.py\n    ;;\nesac\n")
    assert of_the_script(tmp_path, script) == {"start.sh: sim", "start.sh: base, lidar"}


@pytest.mark.parametrize("script", [
    "sleep 5; exec ros2 launch my_robot base.launch.py\n",
    "tmux new-session -d -s base 'ros2 launch my_robot base.launch.py'\n",
    "ros2 launch my_robot base.launch.py > /tmp/log 2>&1 &\n",
    "timeout 60 ros2 launch my_robot base.launch.py\n",
    "ros2 launch --debug my_robot base.launch.py\n",
    "start() {\n  ros2 launch my_robot base.launch.py\n}\nstart\n",
])
def test_one_launch_file_is_found_in_every_way_of_writing_it(tmp_path, script):
    assert of_the_script(tmp_path, script) == {"start.sh: base"}


def test_a_branch_that_starts_nothing_is_a_setup_too(tmp_path):
    """Without the LiDAR the robot is another one, and only the person knows which of the two it is."""
    script = "ros2 launch my_robot base.launch.py arm:=true &\nif [ -e /dev/lidar ]; then\n  ros2 launch my_robot lidar.launch.py\nfi\n"
    assert of_the_script(tmp_path, script) == {"start.sh: base arm:=true", "start.sh: base arm:=true, lidar"}


@pytest.mark.parametrize("ends", ['[ -n "$NO_LIDAR" ] && return', 'if [ -n "$NO_LIDAR" ]; then\n    return 0\n  fi', '[ -n "$NO_LIDAR" ] && return 0'])
def test_a_function_that_may_return_early_starts_nothing_in_one_setup(tmp_path, ends):
    script = f"lidar() {{\n  {ends}\n  ros2 launch my_robot lidar.launch.py &\n}}\nros2 launch my_robot base.launch.py &\nlidar\nwait\n"
    assert of_the_script(tmp_path, script) == {"start.sh: base", "start.sh: base, lidar"}


def test_a_text_that_the_script_only_prints_starts_nothing(tmp_path):
    script = "cat <<EOF\nUse it like this:\n  ros2 launch my_robot sim.launch.py\nEOF\nros2 launch my_robot base.launch.py\n"
    assert of_the_script(tmp_path, script) == {"start.sh: base"}


def test_a_few_lines_never_become_thousands_of_launches():
    """Each function calls the next one twice: 12 lines are 4095 launches, 30 lines are more than any computer holds."""
    script = "".join(f"f{one}() {{ ros2 launch my_robot base.launch.py; f{one + 1}; f{one + 1}; }}\n" for one in range(12)) + "f0\n"
    found, more = scripts.ways(script)
    assert more and all(len(way) <= 1000 for way in found)


@pytest.mark.parametrize("line", [
    'trap "kill 0; exit 0" SIGINT SIGTERM',
    'echo "To stop it press Ctrl-C; exit 1 means that the lid is open"',
    "ssh lidar-pi 'sudo ip link set eth0 up; exit 0'",
    "(cd /tmp; rm -f old.log; exit 0)",
    'bash -c "source install/setup.bash; exec python3 lights.py"',
    'bash -c "\n  source install/setup.bash\n  exit 0\n"',
    "awk '{ if ($1) { print; exit 1 } }' /etc/robot.txt",
])
def test_an_exit_in_quotes_or_in_another_shell_does_not_end_the_script(tmp_path, line):
    script = f"{line}\nros2 launch my_robot base.launch.py &\nros2 launch my_robot lidar.launch.py\n"
    assert of_the_script(tmp_path, script) == {"start.sh: base, lidar"}


def test_exec_in_the_shell_of_another_window_does_not_end_the_script(tmp_path):
    window = 'gnome-terminal -- bash -c "source install/setup.bash; exec ros2 launch my_robot {}.launch.py"\n'
    assert of_the_script(tmp_path, window.format("base") + window.format("lidar")) == {"start.sh: base, lidar"}
