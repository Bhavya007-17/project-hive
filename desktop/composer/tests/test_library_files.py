"""The committed library: it loads, every module is a draft, and no robot of the examples is written into one."""

import json
import re

from hive_common import pages

from hive_composer import library


def test_it_loads_and_nothing_is_approved():
    everything = library.load(drafts=True)
    assert everything.roles and everything.modules
    assert all(thing["approved"] is None for thing in [*everything.bricks.values(), *everything.modules.values()])
    approved_only = library.load()
    assert approved_only.bricks == {} and approved_only.modules == {}


def test_no_module_names_a_certain_robot():
    for module in library.load(drafts=True).modules.values():
        assert not re.search(r"(rover|mule|drone)-\d\d", json.dumps(module["card"])), module["id"]


def test_every_skill_of_version_1_has_a_module():
    skills = {module["skill"] for module in library.load(drafts=True).modules.values()}
    assert skills == set(pages.values("package:skill"))


def test_a_brick_of_a_released_package_names_the_version_that_jazzy_has():
    """`versions` is the start of the version, cut at a point. PX4 and packages without a Jazzy release are not listed."""
    released = json.loads((library.HERE.parent / "match/jazzy.json").read_text(encoding="utf-8"))["packages"]
    for brick in library.load(drafts=True).bricks.values():
        release = brick.get("release")
        if release and release["package"] in released:
            have = released[release["package"]] + "."
            assert have.startswith(release["versions"] + "."), f"{brick['id']}: {release} against {have}"
