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


NOT_IN_JAZZY = {"sensor.rplidar_node_scan"}  # its program came after the release that Jazzy has: only a copy holds it


def test_a_brick_of_a_released_package_names_the_version_that_jazzy_has():
    """`versions` is the start of the version, cut at a point. PX4 and packages without a Jazzy release are not listed."""
    released = json.loads((library.HERE.parent / "match/jazzy.json").read_text(encoding="utf-8"))["packages"]
    for brick in library.load(drafts=True).bricks.values():
        release = brick.get("release")
        if release and release["package"] in released:
            have = released[release["package"]] + "."
            fits = have.startswith(release["versions"] + ".")
            assert fits == (brick["id"] not in NOT_IN_JAZZY), f"{brick['id']}: {release} against {have}"


def terms(value):
    """Every part of a setting's value, the nested ones too."""
    yield value
    if isinstance(value, dict):
        for part in [*value.get("lowest_of", []), *value.get("highest_of", []), *([value["of"]] if "of" in value else [])]:
            yield from terms(part)


def test_no_margin_is_taken_from_a_made_up_example():
    for module in library.load(drafts=True).modules.values():
        for setting in module["settings"]:
            for term in terms(setting["value"]):
                if isinstance(term, dict) and "stated_in" in term:
                    assert "examples/" not in term["stated_in"], f"{module['id']}.{setting['name']}"


def test_the_safe_test_tries_every_speed_and_time_limit_of_its_module():
    """An unconfirmed fact grants only when the skill's own test tries it, so a limit left out blocks for ever."""
    for module in library.load(drafts=True).modules.values():
        used = {t for s in module["settings"] for t in terms(s["value"]) if isinstance(t, str)}
        missing = {fact for fact in used if fact.endswith(("speed_limit", "turn_rate_limit", "command_timeout"))}
        assert missing <= set(module["safe_test"]["checks"]), module["id"]


def test_a_share_names_its_source_in_the_modules_test():
    for module in library.load(drafts=True).modules.values():
        if any(isinstance(s["value"], dict) and "share" in s["value"] for s in module["settings"]):
            assert "start-values.json creep-arm" in module["safe_test"]["what"], module["id"]


def test_a_controller_brick_names_the_package_of_its_plugin():
    """L4 compares the version of that package; the source line may stand in the package it inherits from."""
    for brick in library.load(drafts=True).bricks.values():
        clause = brick["recognizer"]["interface"]
        if clause.get("name") == "$controller.type" and isinstance(clause["value"], str):
            namespace = clause["value"].split("/")[0]
            package = {"parallel_gripper_action_controller": "parallel_gripper_controller"}.get(namespace, namespace)
            assert brick["release"]["package"] == package, brick["id"]


def test_arm_skills_need_the_joint_ranges_and_driving_skills_the_footprint():
    """site/notes/software/composer.md, "Capability modules": joint limits for a pose, a footprint to drive."""
    for module in library.load(drafts=True).modules.values():
        used = {t for s in module["settings"] for t in terms(s["value"]) if isinstance(t, str)}
        roles = {need["role"] for need in module["roles"]}
        if "arm.trajectory_action" in roles:
            assert "arm.position_limit" in used, module["id"]
            assert "joint_position" in {limit["quantity"] for limit in module["limits"]}, module["id"]
        if "base.velocity_command" in roles and module["hazard"] != "none":
            assert "base.footprint" in used, module["id"]


def test_nobody_stands_beside_propellers():
    everything = library.load(drafts=True)
    takes = [one for one in everything.bricks.values()
             if "multirotor" in one["bodies"] and everything.roles[one["role"]]["direction"] == "robot_takes"]
    assert len(takes) >= 15
    assert [one["id"] for one in takes if "person" in one["safe_test"] or "propellers off" not in one["safe_test"]] == []


def test_a_take_off_without_a_height_is_told():
    assert "takes no height" in library.load(drafts=True).roles["base.takeoff_command"]["what"]
