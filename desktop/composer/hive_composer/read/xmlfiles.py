"""package.xml, URDF and xacro, read with lxml. Nothing is fetched, and a file with a DOCTYPE is refused."""

import math
from collections.abc import Callable

from lxml import etree

from .code import File
from .items import Actuator, Found, Joint, LaunchNode, Package, Sensor

DEPENDS = ("depend", "build_depend", "build_export_depend", "buildtool_depend", "exec_depend")
UNITS = ("lower", "upper", "velocity", "effort")
SIMULATED_CONTROL = ("gz_ros2_control", "ign_ros2_control")  # the plugins of Gazebo that run the controllers themselves


def parse(file: File, found: Found):
    """The root element, or None with a gap when the file is no XML, or has a DOCTYPE.

    A DOCTYPE can hold parts of the file, which ROS fills in and lxml leaves out here without a word."""
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)
    why = "has a DOCTYPE, which can hold parts of the file. None of it was read."
    try:
        root = etree.fromstring(file.data, parser)
        if root.getroottree().docinfo.internalDTD is None:
            return root
    except etree.XMLSyntaxError:
        why = "is not readable XML."
    found.gaps.append({"id": f"{file.input}.xml{len(found.gaps) + 1}", "kind": "unreadable_source", "about": file.name[:200],
                       "text": f"{file.name[:200]} {why}", "blocks": "nothing", "closed_by": "person"})
    return None


def tag_of(element) -> str:
    """robot, joint, or xacro:macro."""
    name = etree.QName(element)
    return f"{element.prefix}:{name.localname}" if element.prefix else name.localname


def start_line(file: File, element) -> int:
    """lxml names the line where a start tag ends, so the line with "<name" is searched upwards."""
    line, wanted = element.sourceline, f"<{tag_of(element)}"
    while line > 1 and wanted not in file.lines[line - 1]:
        line -= 1
    return line


def source_of(file: File, element, ref: str, kind: str = "urdf_element", whole: bool = False) -> dict:
    """The start tag of an element, and with `whole` the lines up to its end."""
    first, last = start_line(file, element), element.sourceline
    if whole and (closing := f"</{tag_of(element)}>") not in file.lines[last - 1] and len(element):
        while last < len(file.lines) and closing not in file.lines[last - 1]:
            last += 1
    return file.source(first, last, kind, ref=ref)


def _ros1_only(element) -> bool:
    """condition="$ROS_VERSION == 1". Another condition is not judged, and the dependency stays."""
    words = "".join(element.get("condition", "").split()).replace('"', "").replace("'", "")
    return words in ("$ROS_VERSION==1", "$ROS_VERSION!=2")


def package_xml(file: File, found: Found) -> Package | None:
    root = parse(file, found)
    if root is None or tag_of(root) != "package" or (name := root.find("name")) is None:
        return None
    if not (name.text or "").strip():
        found.gaps.append({"id": f"{file.input}.package{len(found.gaps) + 1}", "kind": "unreadable_source",
                           "about": file.name[:200], "text": f"{file.name} gives its package no name."[:300],
                           "blocks": "nothing", "closed_by": "person"})
        return None
    version, license_ = root.find("version"), root.find("license")
    depends = [((one.text or "").strip(), kind, file.source(start_line(file, one), one.sourceline))
               for kind in DEPENDS for one in root.findall(kind) if (one.text or "").strip() if not _ros1_only(one)]
    folder = file.name.rpartition("/")[0]
    return Package((name.text or "").strip(), (version.text or "").strip() if version is not None else "",
                   (license_.text or "").strip() if license_ is not None else "",
                   tuple(depends), file.input, folder, file.source(start_line(file, name), name.sourceline))


def urdf(file: File, found: Found, package: str) -> bool:
    """Links, joints and limits. False when the file has no robot in it."""
    root = parse(file, found)
    if root is None or tag_of(root) != "robot":
        return False
    for element in root.iter(etree.Element):
        tag, name = tag_of(element), element.get("name", "")
        if tag == "link" and element.getparent() is not None and tag_of(element.getparent()) == "group":
            continue  # MoveIt only names a link there
        if tag in ("link", "joint") and name:
            around = next((one for one in element.iterancestors() if tag_of(one) in ("xacro:if", "xacro:unless")), None)
            if around is not None:
                found.guarded[file.input, file.name, tag, name] = f"{tag_of(around)} {around.get('value', '')}"[:80]
        if tag == "link" and name:
            found.links.append((name, source_of(file, element, f"link[@name='{name}']")))
            _placeholder(found, package, name, source_of(file, element, f"link[@name='{name}']"))
        elif tag == "sensor" and name and element.get("type"):
            _sensor(file, element, package, found)
        elif tag == "ros2_control":
            _actuators(file, element, package, found)
        elif tag == "joint" and name:
            if element.get("type") is None:  # <transmission> and <ros2_control> only name a joint
                found.skipped_joint_tags += 1
                continue
            found.joints.append(_joint(file, element, name))
            _placeholder(found, package, name, source_of(file, element, f"joint[@name='{name}']"))
    return True


def _sensor(file: File, element, package: str, found: Found) -> None:
    around = element.getparent()
    link = around.get("reference", "") if around is not None else ""
    format_ = next(iter(element.iter("format")), None)
    encoding = ()
    if format_ is not None and (format_.text or "").strip():
        encoding = (format_.text.strip(), source_of(file, format_, f"sensor[@name='{element.get('name')}']//format"))
    topic = (element.findtext("topic") or element.findtext(".//topicName") or "").strip()
    found.sensors.append(Sensor(element.get("name"), element.get("type"), link, encoding, topic, package,
                                source_of(file, element, f"sensor[@name='{element.get('name')}']")))


def _actuators(file: File, block, package: str, found: Found) -> None:
    """What ros2_control commands and reads for each joint, and through which hardware."""
    hardware = tuple(dict.fromkeys(filter(None, (_text(one) for one in block.iterfind(".//hardware//plugin")))))
    for joint in block.iter("joint"):
        commands = tuple(one.get("name", "") for one in joint.findall("command_interface") if one.get("name"))
        states = tuple(one.get("name", "") for one in joint.findall("state_interface") if one.get("name"))
        if joint.get("name") and (commands or states):
            found.actuators.append(Actuator(joint.get("name"), commands, states, hardware, package,
                                            source_of(file, joint, f"ros2_control/joint[@name='{joint.get('name')}']")))


def simulated_manager(file: File, launch_file: str, named: Callable[[str], str]) -> list[LaunchNode]:
    """The controller manager that Gazebo starts when this model is put into it. `named` gives a file its name in the facts."""
    root, managers = parse(file, Found()), []
    for plugin in root.iterfind("gazebo/plugin") if root is not None else ():
        package, _, program = plugin.get("name", "").partition("::")
        if package not in SIMULATED_CONTROL:
            continue
        source = source_of(file, plugin, f"plugin[@name='{plugin.get('name')}']")
        renames = [_text(one).split(":=") for one in plugin.iterfind("ros/remapping")]
        managers.append(LaunchNode(
            package, program, _text(plugin.find("controller_manager_name")) or "controller_manager", _text(plugin.find("ros/namespace")),
            tuple((*pair, source) for pair in renames if len(pair) == 2),
            tuple((None, named(_text(one)), source) for one in plugin.iterfind("parameters")), "", source, launch_file))
    return managers


def _text(element) -> str:
    return (element.text or "").strip() if element is not None else ""


def _joint(file: File, element, name: str) -> Joint:
    ref = f"joint[@name='{name}']"
    parent, child, origin = element.find("parent"), element.find("child"), element.find("origin")
    limit = element.find("limit")
    limits = {key: limit.get(key) for key in UNITS if limit is not None and limit.get(key) is not None}
    return Joint(name, element.get("type"), parent.get("link", "") if parent is not None else "",
                 child.get("link", "") if child is not None else "", limits,
                 {key: origin.get(key) for key in ("xyz", "rpy") if origin is not None and origin.get(key)},
                 source_of(file, element, ref),
                 source_of(file, limit, f"{ref}/limit") if limit is not None else None, _axis(element))


def _axis(joint) -> tuple:
    element = joint.find("axis")
    words = element.get("xyz", "").split() if element is not None else []
    try:
        values = tuple(float(word) for word in words)
    except ValueError:  # ${...}
        return ()
    return values if len(values) == 3 and all(map(math.isfinite, values)) else ()


def _placeholder(found: Found, package: str, name: str, source: dict) -> None:
    if "${" in name or "$(" in name:
        found.unsettled(name, "The name has a placeholder that only xacro fills in.", package, source)
