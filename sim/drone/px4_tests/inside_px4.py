"""What the running PX4 says about itself. These are its own programs, no MAVLink."""

import re
import subprocess

from hive_sim_drone import px4


def ask_px4(program, *words):
    program = px4.build_folder(px4.default_folder()) / "bin" / f"px4-{program}"
    return subprocess.run([str(program), *words], capture_output=True, text=True, timeout=20, check=True).stdout


def listen(topic):
    """The newest message of a PX4 topic, as text."""
    return ask_px4("listener", topic, "-n", "1")


def field(topic, name):
    """One field of the newest message. Times are in microseconds on PX4's clock, which is the simulator's."""
    return re.search(rf"^\s*{name}: (\S+)", listen(topic), re.MULTILINE)[1]
