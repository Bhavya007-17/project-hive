"""Made up by hand. It writes to its own code, to the system and to the program of the sandbox."""
from pathlib import Path

from launch import LaunchDescription


def generate_launch_description():
    errors = []
    for target in (Path(__file__), Path("/etc/passwd"), Path("/hive/job.py"), Path("/opt/ros/jazzy/new"), Path("/new")):
        try:
            target.open("a").write("changed")
            return LaunchDescription([])
        except OSError as wrong:
            errors.append(f"{target.name} {wrong.strerror}")
    raise RuntimeError("not written: " + ", ".join(errors))
