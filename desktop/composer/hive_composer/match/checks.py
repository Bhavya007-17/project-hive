"""What has to hold before a fitting recognizer counts. Each check gives the first thing that is wrong, or None.

The recognizer says what the code is; these say that it runs, under which name, and that the packages and the robot
model agree. Nothing here repairs or guesses.
"""

import re

from ..describe import disagree, startup
from . import released

# The words with which a program says that it stands in for the robot. Short ones count only as a word of their own.
# A virtual wall or bumper, the null space of an arm and a test bench are words of real robots.
PRETENDS = re.compile(r"fake|mock|dummy|simulat|gazebo|emulat|pretend|webots|mujoco|sim(?![a-z0-9])"
                      r"|virtual(?!_?(wall|bumper|fence|border|boundary|zone|obstacle|joint|fixture|laser|scan))"
                      r"|(?<![a-z])(stubs?|tests?(?!_?(bench|stand|rig))|gz|ign|ignition|sitl|hitl|hil|null(?!_?space)|noop)(?![a-z])"
                      r"|_stub(?![a-z])")


def identity(facts: dict, release: dict, firmware: dict, ros_distro: str | None) -> str | None:
    """L4 only: the package is the released one, not the robot's own copy of it."""
    package, version = release["package"], released.version_of(release["package"])
    if package in firmware:
        return f"{package} is firmware and no released ROS 2 package."
    if any(one["name"] == package for one in facts["packages"]):
        return f"The robot brings its own copy of {package}, so it is read like the robot's own code."
    if version is None:
        return (f"Nothing says which version of {package} the robot has, and it is not in the list of released packages "
                f"({released.listed()['tag']}).")
    listed = released.listed()["ros_distro"]
    if ros_distro != listed:
        says = f"The robot runs ROS 2 {ros_distro}" if ros_distro else "Nobody has said which ROS 2 the robot runs"
        return f"{says}, and the list of released packages is of {listed}. So the version of {package} is not known."
    if not released.fits(version, release["versions"]):
        return f"{package} is released as {version}, the brick knows {release['versions']}."
    return None


def own_version(facts: dict, release: dict, firmware: dict, ros_distro: str | None) -> str | None:
    """L3 of a brick made from a released package: the robot's own copy, or its firmware, has a version the brick knows."""
    package = release["package"]
    copies = [one["version"] for one in facts["packages"] if one["name"] == package]
    versions = [firmware[package]] if package in firmware else copies
    if not versions:
        return identity(facts, release, firmware, ros_distro)
    wrong = [one for one in versions if not released.fits(one, release["versions"])]
    return f"The robot has {package} {wrong[0]}, the brick knows {release['versions']}." if wrong else None


def is_loaded(facts: dict, entry: dict) -> str | None:
    """A controller of ros2_control exists when a node that surely starts loads the file that sets it up."""
    source = entry["sources"][0]
    if startup.loading(facts, source):
        return None
    return f"No node that surely starts loads {source.get('file', '')}.{unpicked(facts)}"


def is_typed(facts: dict, entry: dict) -> str | None:
    """The manager makes no controller whose type it does not know."""
    if startup.hands_type_on(facts, entry):
        name = startup.controller_of(entry)
        if unread := startup.unread_files(facts, name):
            return f"The spawner of {name} is given a file that nobody read, {unread[0]}, and it may hold another type."
        other = next((one["value"] for one in startup.own_types(facts, name) if one["value"] != entry["value"]), None)
        return other and f"The files of {name} give it the type {other}, too."
    return (f"No spawner of {entry['node']} that surely starts finds its type in {entry['sources'][0].get('file', '')}."
            f"{unpicked(facts)}")


def is_active(facts: dict, name: str, managers: list[dict]) -> str | None:
    """It moves nothing until a spawner activates it in the manager that has it."""
    spawned = startup.spawned(facts, name, asked=managers or None)
    if spawned is None:
        return f"A spawner starts with an argument that nobody can read, so {name} may not be active."
    return None if spawned else f"No launch file surely spawns {name} as active.{unpicked(facts)}"


def program(facts: dict, entry: dict) -> str | None:
    """The robot's own code: a launch file starts the program, and it is no stand-in for a missing robot."""
    nodes = startup.nodes_of(facts, entry)
    if nodes is None:
        return f"Which program holds {entry['value']} is not known."
    if not nodes:
        return f"No launch file starts the program that holds {entry['value']}."
    if all("hangs_on" in node for node in nodes):
        return f"How the program that holds {entry['value']} starts is not settled{_open(facts, nodes)}.{unpicked(facts)}"
    code = entry["sources"][0].get("file", "").rpartition("/")[2]
    for node in nodes:
        words = [node["package"], node["program"], node.get("name", ""), code]
        if word := next((one for one in words if PRETENDS.search(one.lower())), None):
            return f"{node['package']}/{node['program']} calls itself a stand-in for the robot: {word}."
    return None


def _open(facts: dict, nodes: list[dict]) -> str:
    """What the start of these programs hangs on, in the words of the launch file: a condition, or a pushed namespace."""
    names = {one["id"]: one["name"] for one in facts["unclear"] if "name" in one}
    words = list(dict.fromkeys(names[one] for node in nodes for one in node["hangs_on"] if one in names))
    return f": {', '.join(words[:2])}{' and more' if len(words) > 2 else ''}" if words else ""


def loaded(facts: dict, value: dict) -> bool:
    """A value of a parameter file counts only when a launch file that surely starts loads that file."""
    return value["kind"] != "parameter" or bool(startup.loading(facts, value["sources"][0]))


def unpicked(facts: dict) -> str:
    """What a reason has to add while the code holds several setups."""
    if not any(startup.SETUP in node.get("hangs_on", []) for node in startup.started(facts)):
        return ""
    return f" The code has {len(startup.setups(facts))} setups, and nobody has picked the one of this robot."


def depends(facts: dict, package: str | None, needed: str | None) -> str | None:
    """The package.xml asks for what the code uses. `package` None: any package of the robot may ask for it."""
    if not needed or needed == package:
        return None
    asking = [one for one in facts["packages"] if package in (None, one["name"])]
    names = released.names_for(needed)
    if any(depend["name"] in names for one in asking for depend in one["depends"]):
        return None
    return f"The package.xml of {package} does not ask for {needed}." if package else f"No package.xml asks for {needed}."


def joints(facts: dict, name: str) -> str | None:
    """Every joint that the settings of this controller name is in the robot model."""
    model = {one["value"] for one in facts["facts"] if one["kind"] == "joint"}
    named = startup.joints_named(facts, name)
    if named and not model:
        return "There is no robot model with joints to check the joint names against."
    missing = [one for one in named if one not in model]
    if not missing:
        return None
    return f"The robot model has no joint {missing[0]}, which the settings of {name} name.{disagree.unread(facts, 'joint')}"


def motors(facts: dict, name: str) -> str | None:
    """What this controller moves or tells of is no stand-in for the motors, such as the mock hardware of ros2_control."""
    named = startup.joints_named(facts, name)  # none: a broadcaster that tells of every joint
    for one in facts["facts"]:
        if one["kind"] == "actuator" and (not named or one["value"] in named):
            if hardware := next((word for word in one.get("hardware", []) if PRETENDS.search(word.lower())), None):
                return f"The robot model gives the joint {one['value']} to {hardware}, a stand-in for the motors."
    return None


def picture(facts: dict, topic: dict, role: str) -> str | None:
    """A camera binds only as what its pictures can show. The message type of all of them is the same."""
    wanted = {"sensor.color_image": "color", "sensor.depth_image": "depth"}.get(role)
    if not wanted:
        return None
    if contradiction := disagree.picture(facts, topic):
        return contradiction
    named = [one["value"] for one in disagree.formats(facts, topic)]
    if not named:
        return f"The code does not say which format the pictures of {topic['value']} have."
    return None if disagree.shows(named[0]) == wanted else f"{topic['value']} sends {named[0]}, which is no {wanted}."
