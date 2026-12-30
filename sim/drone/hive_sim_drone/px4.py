"""Finds the built PX4 on this computer and works out how to start it for a drone that already stands in Gazebo."""

import os
import re
from pathlib import Path

import yaml

VERSION = "v1.18.0"
GUIDE = "https://bhavya007-17.github.io/project-hive/#setup/px4"
BUILD = Path("build") / "px4_sitl_default"
EXAMPLE_AIRFRAME = 4001  # gz_x500: PX4's example drone. Our settings go on top of it


def build_folder(px4):
    """The folder with the built program. Stops with a clear error when PX4 is missing or is another version."""
    build = Path(px4).expanduser() / BUILD
    if not (build / "bin" / "px4").is_file():
        raise FileNotFoundError(f"no built PX4 in {px4}. Build it as in {GUIDE}, or set PX4_DIR")
    headers = list((build / "src" / "lib" / "version").glob("build_git_version.h"))
    tag = re.search(r'PX4_GIT_TAG_STR "([^"]*)"', headers[0].read_text()) if headers else None
    if tag is None or tag[1] != VERSION:
        raise RuntimeError(f"PX4 in {px4} is {tag[1] if tag else 'of an unknown version'}, but we fly {VERSION}")
    return build


def read_settings(files):
    """Reads files with "NAME: number" lines. A setting that stands in two files is an error."""
    settings = {}
    for file in files:
        for name, value in yaml.safe_load(Path(file).read_text(encoding="utf-8")).items():
            if name in settings:
                raise ValueError(f"{file}: {name} is already set in another file")
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"{file}: {name} needs a number, not {value!r}")
            settings[name] = value
    return settings


def environment(world, model, settings):
    """What PX4 reads at its start. It joins the drone that is already in the world and does not place one itself."""
    return {
        "PX4_GZ_STANDALONE": "1",
        "PX4_GZ_WORLD": world,
        "PX4_GZ_MODEL_NAME": model,
        "PX4_SYS_AUTOSTART": str(EXAMPLE_AIRFRAME),
        **{f"PX4_PARAM_{name}": str(value) for name, value in settings.items()},
    }


def default_folder():
    return os.environ.get("PX4_DIR", "~/PX4-Autopilot")
