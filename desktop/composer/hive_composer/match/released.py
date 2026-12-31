"""Which ROS 2 packages are released, and in which version: the list of rosdistro at one pinned tag.

jazzy.json is made from jazzy/distribution.yaml of https://github.com/ros/rosdistro (BSD-3-Clause); tag and commit
stand in the file. `brings` are the packages that a collection package installs, from its package.xml.
"""

import json
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def listed() -> dict:
    return json.loads((Path(__file__).parent / "jazzy.json").read_text("utf-8"))


def version_of(package: str) -> str | None:
    return listed()["packages"].get(package)


def names_for(package: str) -> set[str]:
    """The names under which a package.xml can ask for this package: its own, or a collection that brings it."""
    return {package} | {name for name, parts in listed()["brings"].items() if package in parts}


def fits(version: str, wanted: str) -> bool:
    """A brick's "4" fits 4.43.1 and not 40.1; "1.18" fits 1.18.0."""
    parts = wanted.split(".")
    return version.split(".")[: len(parts)] == parts
