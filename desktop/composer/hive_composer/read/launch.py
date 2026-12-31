"""Which programs a launch file starts, read as text. Python, XML and YAML alike; nothing is run."""

import re
import shlex

import yaml
from lxml import etree

from . import tree, xmlfiles
from .code import File
from .items import Found, LaunchNode
from .python import arguments, called, literal

NODES = ("Node", "ComposableNode", "LifecycleNode", "ComposableNodeContainer")


def read(file: File, package: str, found: Found) -> None:
    if file.name.endswith(".py"):
        _python(file, package, found)
    elif file.name.endswith((".xml", ".launch")):
        _xml(file, package, found)
    else:
        _yaml(file, package, found)


def _python(file: File, package: str, found: Found) -> None:
    root = tree.PYTHON.parse(file.data).root_node
    names = {}  # variable: the text that stands on its right side, to follow `parameters=[params]`
    for node in tree.walk(root):
        if node.type == "assignment" and node.child_by_field_name("left").type == "identifier" and node.child_by_field_name("right"):
            names[tree.text(node.child_by_field_name("left"))] = node.child_by_field_name("right")
    for node in tree.walk(root):
        if node.type != "call":
            continue
        if called(node) == "DeclareLaunchArgument":
            plain, named = arguments(node)
            ok, name = literal(named.get("name", plain[0] if plain else None))
            default = literal(named.get("default_value", plain[1] if len(plain) > 1 else None))[1]
            where = file.source(tree.line(node), tree.last_line(node))
            if ok:
                found.launch_args.append((name, default, package, where))
        elif called(node) in NODES:
            _node(file, package, found, node, names)
        elif called(node) == "IncludeLaunchDescription":
            _include(file, found, node, names)


def _braced(code: str) -> str:
    """Stands where a word is that only a run would know, so that the plain name never looks certain."""
    return "{" + " ".join(code.replace("{", "").replace("}", "").split())[:80] + "}"


def _substituted(value: str) -> str:
    """/$(var ns)/scan is /{var ns}/scan."""
    return re.sub(r"\$\(([^()]*)\)", lambda match: _braced(match[1]), value)


def _split(value: str) -> tuple[str, ...]:
    """`args="a -c b"`, split like a shell does."""
    try:
        return tuple(shlex.split(_substituted(value)))
    except ValueError:
        return (_braced(value),)


def _node(file, package, found, node, names) -> None:
    _, named = arguments(node)
    start = file.source(tree.line(node), tree.last_line(node))

    def text_of(key, keep=False):
        value = named.get(key)
        if value is None:
            return ""
        ok, word = literal(value)
        if ok and isinstance(word, str):
            return word
        found.unsettled(f"{key}={tree.text(value)[:80]}", "The launch file builds it at run time.", package,
                        file.source(tree.line(value), tree.last_line(value)))
        return _braced(tree.text(value)) if keep else ""

    def words() -> tuple[str, ...]:
        value = _resolve(named.get("arguments"), names)
        if value is None:
            return ()
        listed = value.named_children if value.type in ("list", "tuple") else [value]
        result = []
        for one in (one for one in listed if one.type != "comment"):
            ok, word = literal(one)
            if not ok or not isinstance(word, str):
                found.unsettled(f"arguments {tree.text(one)[:80]}", "The launch file builds it at run time.", package,
                                file.source(tree.line(one), tree.last_line(one)))
                word = _braced(tree.text(one))
            result.append(word)
        return tuple(result)

    conditional = tree.text(named["condition"])[:80] if "condition" in named else tree.condition(node)
    remaps = _remaps(file, package, found, named.get("remappings"), names)
    parameters, files = _parameters(file, package, found, named.get("parameters"), names)
    found.launch.append(LaunchNode(text_of("package"), text_of("executable") or text_of("plugin"), text_of("name", True),
                                   text_of("namespace", True), remaps, parameters, files, conditional, start, file.name,
                                   "component" if called(node) == "ComposableNode" else "node", arguments=words()))


def _include(file, found, node, names) -> None:
    plain, named = arguments(node)
    target = named.get("launch_description_source", plain[0] if plain else None)
    target = _resolve(target, names)
    if target is None:
        return
    words = [tree.text(one).strip("\"'") for one in tree.walk(_followed(target, names)) if one.type == "string"]
    path = "/".join(word for word in words if word) or tree.text(target)[:120]
    conditional = tree.text(named["condition"])[:80] if "condition" in named else tree.condition(node)
    found.launch.append(LaunchNode("", "", "", "", (), (), (), conditional,
                                   file.source(tree.line(node), tree.last_line(node)), file.name, "include", path))


def _followed(node, names):
    """PythonLaunchDescriptionSource(path) where `path` was set above."""
    for one in tree.walk(node):
        if one.type == "identifier" and tree.text(one) in names:
            return names[tree.text(one)]
    return node


def _resolve(node, names):
    for _ in range(3):
        if node is not None and node.type == "identifier" and tree.text(node) in names:
            node = names[tree.text(node)]
    return node


def _remaps(file, package, found, value, names) -> tuple:
    value = _resolve(value, names)
    if value is None:
        return ()
    if value.type not in ("list", "tuple"):
        where = file.source(tree.line(value), tree.last_line(value))
        found.unsettled(tree.text(value)[:80], "The renamed topics are built at run time.", package, where)
        return ((_braced(tree.text(value)), _braced(tree.text(value)), where),)
    result = []
    for entry in value.named_children:
        if entry.type == "comment":
            continue
        ok, pair = literal(entry)
        where = file.source(tree.line(entry), tree.last_line(entry))
        if ok and len(pair) == 2 and all(isinstance(one, str) for one in pair):
            result.append((pair[0], pair[1], where))
        else:
            found.unsettled(tree.text(entry)[:80], "A renamed topic is built at run time.", package, where)
            sides = entry.named_children if entry.type in ("tuple", "list") else []
            if len(sides) != 2:
                sides = [entry, entry]
            read_sides = [literal(side) for side in sides]
            result.append((*(word if ok and isinstance(word, str) else _braced(tree.text(side))
                             for (ok, word), side in zip(read_sides, sides)), where))
    return tuple(result)


def _parameters(file, package, found, value, names) -> tuple[tuple, tuple]:
    value = _resolve(value, names)
    if value is None:
        return (), ()
    listed = value.named_children if value.type in ("list", "tuple") else [value]
    settings, files = [], []
    for entry in (one for one in listed if one.type != "comment"):
        real = _resolve(entry, names)
        if real.type == "dictionary":
            for pair in (one for one in real.named_children if one.type == "pair"):
                key, given = pair.child_by_field_name("key"), pair.child_by_field_name("value")
                ok_key, name = literal(key)
                ok, content = literal(given)
                where = file.source(tree.line(pair), tree.last_line(pair))
                settings.append((name if ok_key else tree.text(key), content if ok else None, where))
                if not ok or not ok_key:
                    found.unsettled(name if ok_key else tree.text(key), "A launch argument or run-time value sets it.",
                                    package, where)
        else:
            text = _paths(real)
            files.append((text, file.source(tree.line(entry), tree.last_line(entry))))
            if not text:
                found.unsettled(tree.text(entry)[:80], "The parameter file is named at run time.", package,
                                file.source(tree.line(entry), tree.last_line(entry)))
    return tuple(settings), tuple(files)


def _paths(node) -> str:
    """The file name of a parameter file, when the code joins it from fixed words."""
    words = [tree.text(one).strip("\"'") for one in tree.walk(node) if one.type == "string"]
    return "/".join(words) if words and words[-1].endswith((".yaml", ".yml")) else ""


def _xml(file: File, package: str, found: Found) -> None:
    root = xmlfiles.parse(file, found)
    if root is None or root.tag != "launch":
        return

    def settled(value: str, where: dict) -> str:
        if "$(" in value:
            found.unsettled(value[:80], "A launch argument or run-time value sets it.", package, where)
            return ""
        return value

    def named(value: str, where: dict) -> str:
        settled(value, where)
        return _substituted(value)

    for element in root.iter("arg"):
        where = xmlfiles.source_of(file, element, f"arg[@name='{element.get('name')}']", "code_line")
        if element.get("name"):
            found.launch_args.append((element.get("name"), element.get("default"), package, where))
    for element in root.iter("include"):
        if element.get("file"):
            found.launch.append(LaunchNode(
                "", "", "", "", (), (), (), _condition(element),
                xmlfiles.source_of(file, element, "include", "code_line"), file.name, "include", element.get("file")))
    for element in root.iter("node"):
        start = xmlfiles.source_of(file, element, "node", "code_line")
        remaps, settings, files = [], [], []
        for child in element.iterchildren(etree.Element):
            where = xmlfiles.source_of(file, child, child.tag, "code_line")
            if child.tag == "remap":
                pair = named(child.get("from", ""), where), named(child.get("to", ""), where)
                if all(pair):
                    remaps.append((*pair, where))
            elif child.tag == "param" and child.get("from"):
                files.append(("" if "$(" in child.get("from") else child.get("from"), where))
            elif child.tag == "param" and child.get("name"):
                settings.append((child.get("name"), settled(child.get("value", ""), where) or None, where))
        conditional = _condition(element)
        found.launch.append(LaunchNode(
            settled(element.get("pkg", ""), start), settled(element.get("exec", element.get("type", "")), start),
            named(element.get("name", ""), start), named(element.get("namespace", element.get("ns", "")), start),
            tuple(remaps), tuple(settings), tuple(files), conditional, start, file.name,
            arguments=_split(element.get("args", ""))))


def _condition(element) -> str:
    for one in (element, *element.iterancestors()):
        for key in ("if", "unless"):
            if one.get(key):
                return f"{key} {one.get(key)}"[:80]
    return ""


def _yaml(file: File, package: str, found: Found) -> None:
    try:
        data = yaml.safe_load(file.data.decode("utf-8", errors="replace"))
    except yaml.YAMLError:
        data = None
    if not isinstance(data, dict) or not isinstance(data.get("launch"), list):
        return
    lines = [number for number, line in enumerate(file.lines, 1) if re.match(r"\s*-\s*node\s*:", line)]
    nodes = [entry["node"] for entry in data["launch"] if isinstance(entry, dict) and isinstance(entry.get("node"), dict)]
    for node, line in zip(nodes, lines):
        start = file.source(line)
        conditional = next((f"{key} {node[key]}"[:80] for key in ("if", "unless") if key in node), "")
        words = {key: str(node.get(key, "")) for key in ("pkg", "exec", "name", "namespace")}
        for key, value in words.items():
            if "$(" in value:
                found.unsettled(value[:80], "A launch argument or run-time value sets it.", package, start)
                words[key] = _substituted(value) if key in ("name", "namespace") else ""
        found.launch.append(LaunchNode(words["pkg"], words["exec"], words["name"], words["namespace"], (), (), (),
                                       conditional, start, file.name, arguments=_split(str(node.get("args", "")))))
