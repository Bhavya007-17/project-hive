"""Which programs a launch file starts, read as text. Python, XML and YAML alike; nothing is run."""

import re
import shlex
from dataclasses import replace

import yaml
from lxml import etree

from . import params, reached, safety, tree, xmlfiles
from .code import File
from .items import Found, LaunchNode
from .python import arguments, called, literal

PROCESSES = ("ExecuteProcess", "ExecuteLocal")
NODES = ("Node", "ComposableNode", "LifecycleNode", "ComposableNodeContainer")
# What a launch group sets for everything in it, by its Python, XML and YAML names.
SETS = ("PushRosNamespace", "PushROSNamespace", "SetRemap", "push-ros-namespace", "push_ros_namespace",
        "set_remap")
# How Python puts a path together: with a slash between the words, or only around the path.
JOINS = ("join", "PathJoinSubstitution", "Path")
SAME_PATH = ("get_package_share_directory", "get_package_share_path", "FindPackageShare", "find", "TextSubstitution", "str",
             "abspath", "normpath", "realpath")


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
    other = _other_names(root)

    def action(node) -> str:
        return other.get(called(node), called(node))

    before = len(found.launch)
    sets = [node for node in tree.walk(root) if node.type == "call" and action(node) in SETS]
    group = tree.text(sets[0])[:80] if sets else ""
    for node in sets:
        _not_applied(file, found, tree.text(node), file.source(tree.line(node), tree.last_line(node)))
    starts = reached.Reached(root)
    for node in tree.walk(root):
        if node.type != "call":
            continue
        if action(node) == "DeclareLaunchArgument":
            plain, named = arguments(node)
            ok, name = literal(named.get("name", plain[0] if plain else None))
            default = literal(named.get("default_value", plain[1] if len(plain) > 1 else None))[1]
            where = file.source(tree.line(node), tree.last_line(node))
            if ok:
                found.launch_args.append((name, default, package, where))
        elif action(node) in NODES:
            _node(file, package, found, node, names, action(node))
            if not starts(node):
                found.launch[-1] = replace(found.launch[-1], unstarted=True)
        elif action(node) in PROCESSES:
            plain, named = arguments(node)
            given = named.get("cmd", plain[0] if plain else None)
            words = [tree.text(one).strip("'\"") for one in tree.walk(given) if one.type == "string"] if given else []
            _process(file, package, found, words or [tree.text(node)[:80]], file.source(tree.line(node), tree.last_line(node)))
        elif action(node) == "IncludeLaunchDescription":
            count = len(found.launch)
            _include(file, found, node, names)
            if len(found.launch) > count and not starts(node):
                found.launch[-1] = replace(found.launch[-1], unstarted=True)
    if group:  # which nodes the group holds is not followed, so each of the file waits for the expanded one
        found.launch[before:] = [replace(one, group=group) for one in found.launch[before:]]


def _typed(written: str, kind: str | None):
    """The value of a parameter in XML. launch reads its text as YAML, unless `type` says what it is. None: not known."""
    if kind == "str":
        return written
    value = params.word(written)
    if kind is None and type(_as_yaml(written)) is not type(value):  # launch reads with PyYAML: 1e3 stays text there
        return None
    if kind is None:
        return value
    if kind == "float" and type(value) in (int, float):
        return float(value)
    return value if kind == "int" and type(value) is int or kind == "bool" and type(value) is bool else None


def _as_yaml(written: str):
    try:
        return yaml.safe_load(written)
    except yaml.YAMLError:
        return written


def _not_read(file: File, found: Found, what: str, source: dict) -> None:
    said = f"This was not read: {what}."
    found.gaps.append({"id": f"{file.input}.param{len(found.gaps) + 1}", "kind": "unreadable_source",
                       "about": file.name[:200], "text": said[:300], "blocks": "nothing", "closed_by": "person",
                       "source": source})


def _not_applied(file: File, found: Found, what: str, source: dict) -> None:
    said = f"A launch group sets this for what stands in it, and it is not applied: {' '.join(what.split())}"
    found.gaps.append({"id": f"{file.input}.group{len(found.gaps) + 1}", "kind": "unreadable_source",
                       "about": file.name[:200], "text": said[:300], "blocks": "nothing", "closed_by": "person",
                       "source": source})


def _process(file: File, package: str, found: Found, command: list[str], source: dict) -> None:
    """A program that is started as it is, beside the nodes. A known sender of commands counts as its node."""
    if name := safety.sender(command):
        found.launch.append(LaunchNode(name, command[-1], "", "", (), (), "", source, file.name))
        return
    said = f"{file.name} starts a program that was not read: {' '.join(command)}"
    found.gaps.append({"id": f"{file.input}.process{len(found.gaps) + 1}", "kind": "unreadable_source",
                       "about": file.name[:200], "text": said[:300], "blocks": "nothing", "closed_by": "person",
                       "source": source})


def _other_names(root) -> dict:
    """`from x import Node as RosNode`: the other name, and the name that it stands for."""
    return {tree.text(one.child_by_field_name("alias")): tree.text(one.child_by_field_name("name")).rpartition(".")[2]
            for one in tree.walk(root) if one.type == "aliased_import"}


def _braced(code: str) -> str:
    """Stands where a word is that only a run would know, so that the plain name never looks certain."""
    return "{" + " ".join(code.replace("{", "").replace("}", "").split())[:80] + "}"


def _substituted(value: str) -> str:
    """/$(var ns)/scan is /{var ns}/scan."""
    return re.sub(r"\$\(([^()]*)\)", lambda match: _braced(match[1]), value)


def _share(value: str) -> str:
    """$(find-pkg-share own)/a.yaml is own/a.yaml, as get_package_share_directory("own") is in Python."""
    return re.sub(r"\$\(find(?:-pkg-share)?\s+([^\s()$]+)\s*\)", r"\1", value)


def _split(value: str) -> tuple[str, ...]:
    """`args="a -c b"`, split like a shell does."""
    try:
        return tuple(shlex.split(_substituted(value)))
    except ValueError:
        return (_braced(value),)


def _words(args: str, ros_args: str) -> tuple[str, ...]:
    """The words of `args` and, marked as for ROS, those of `ros_args`."""
    return (*_split(args), *(("--ros-args", *_split(ros_args), "--") if ros_args else ()))


def _node(file, package, found, node, names, class_name: str) -> None:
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

    def words(key: str) -> tuple[str, ...]:
        value = _resolve(named.get(key), names)
        if value is None:
            return ()
        if value.type not in ("list", "tuple", "string"):  # any rename may stand in a list that nobody can read
            found.unsettled(f"{key} {tree.text(value)[:80]}", "The launch file builds it at run time.", package,
                            file.source(tree.line(value), tree.last_line(value)))
            return ("--ros-args", _braced(tree.text(value)), "--")
        listed = value.named_children if value.type in ("list", "tuple") else [value]
        result = []
        for one in (one for one in listed if one.type != "comment"):
            ok, word = literal(one)
            if not ok or not isinstance(word, str):
                found.unsettled(f"{key} {tree.text(one)[:80]}", "The launch file builds it at run time.", package,
                                file.source(tree.line(one), tree.last_line(one)))
                word = _braced(tree.text(one))
            result.append(word)
        return tuple(result)

    ros = words("ros_arguments")
    conditional = _held(node) if "condition" not in named else tree.text(named["condition"])[:80]
    remaps = _remaps(file, package, found, named.get("remappings"), names)
    parameters = _parameters(file, package, found, named.get("parameters"), names)
    found.launch.append(LaunchNode(text_of("package"), text_of("executable") or text_of("plugin"), text_of("name", True),
                                   text_of("namespace", True), remaps, parameters, conditional, start, file.name,
                                   "component" if class_name == "ComposableNode" else "node",
                                   arguments=(*words("arguments"), *(("--ros-args", *ros, "--") if ros else ()))))


def _include(file, found, node, names) -> None:
    plain, named = arguments(node)
    target = named.get("launch_description_source", plain[0] if plain else None)
    target = _resolve(target, names)
    if target is None:
        return
    # an unknown folder in front is left out: the end of the path is enough to look for the file
    try:
        path = re.sub(r"^(\{[^{}'\"]*\}/*)+", "", _path(target, names, {}))[:400]
    except RecursionError:
        path = ""
    path = path or tree.text(target)[:120]
    conditional = _held(node) if "condition" not in named else tree.text(named["condition"])[:80]
    found.launch.append(LaunchNode("", "", "", "", (), (), conditional,
                                   file.source(tree.line(node), tree.last_line(node)), file.name, "include", path))


def _held(node, seen: set | None = None) -> str:
    """The condition that decides about an action: of an `if`, of an earlier `return`, of an action around it, or of one
    that holds its variable or calls its function.

    `seen` are the names that were followed on any way: twice the same one, inside each other, would double each time."""
    seen = set() if seen is None else seen
    if found := tree.condition(node) or _returned_before(node):
        return found
    around, root, variable, function = node, node, "", ""
    while around := around.parent:
        root = around
        if around.type == "call" and "condition" in arguments(around)[1]:
            return tree.text(arguments(around)[1]["condition"])[:80]
        if around.type == "assignment" and not variable and around.child_by_field_name("left").type == "identifier":
            variable = tree.text(around.child_by_field_name("left"))
        if around.type == "function_definition" and not function:
            function = tree.text(around.child_by_field_name("name"))
    for name in (variable, "" if function == reached.START else function):
        if not name or name in seen:
            continue
        seen.add(name)
        uses = (one for one in tree.walk(root) if one.type == "identifier" and tree.text(one) == name
                and not (one.parent.type == "assignment" and one.parent.child_by_field_name("left") == one)
                and not (one.parent.type == "function_definition" and one.parent.child_by_field_name("name") == one))
        if found := next(filter(None, (_held(one, seen) for one in uses)), ""):
            return found
    return ""


def _returned_before(node) -> str:
    """What decides about an earlier `return` of the same function, which leaves out everything behind it."""
    while (parent := node.parent) and node.type != "function_definition":
        if parent.type == "block":
            for one in parent.named_children:
                if one.start_byte >= node.start_byte:
                    break
                if _returns(one):
                    decides = one.child_by_field_name("condition")
                    return tree.text(decides).strip("() ")[:80] if decides else "an earlier return"
        node = parent
    return ""


def _returns(node) -> bool:
    if node.type == "return_statement":
        return True
    return node.type not in ("function_definition", "class_definition") and any(map(_returns, node.named_children))


def _path(node, names, held: dict) -> str:
    """The path that this code builds, with what its variables hold. What only a run knows stays as its code in braces.

    `held` is what the variables hold, each read once and cut: else one that names itself would never end, and a few
    lines that double each other would fill the memory."""
    def each(nodes, between: str = "") -> str:
        return between.join(_path(one, names, held) for one in nodes if one.type != "comment")

    if node.type == "identifier" and (name := tree.text(node)) in names:
        if name not in held:
            held[name] = _braced(name)
            held[name] = _path(names[name], names, held)[:400]
        return held[name]
    if node.type == "string_content":
        return tree.text(node)
    if node.type == "interpolation":
        return _path(node.child_by_field_name("expression"), names, held)
    if node.type == "string":
        return each(one for one in node.named_children if one.type in ("string_content", "interpolation"))
    if node.type in ("concatenated_string", "parenthesized_expression", "list", "tuple"):
        return each(node.named_children)
    if node.type == "binary_operator" and (sign := tree.text(node.child_by_field_name("operator"))) in "+/":
        return each((node.child_by_field_name("left"), node.child_by_field_name("right")), sign.strip("+"))
    if node.type == "call":
        plain, named = arguments(node)
        given = [*plain, *named.values()]
        if called(node) in JOINS:
            return each(given[0].named_children if len(given) == 1 and given[0].type == "list" else given, "/")
        if given and (called(node) in SAME_PATH or called(node).endswith("LaunchDescriptionSource")):
            return each(given)
    return _braced(tree.text(node))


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


def _parameters(file, package, found, value, names) -> tuple:
    value = _resolve(value, names)
    if value is None:
        return ()
    listed = value.named_children if value.type in ("list", "tuple") else [value]
    settings = []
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
            settings.append((None, text, file.source(tree.line(entry), tree.last_line(entry))))
            if not text:
                found.unsettled(tree.text(entry)[:80], "The parameter file is named at run time.", package,
                                file.source(tree.line(entry), tree.last_line(entry)))
    return tuple(settings)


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
    for element in root.iter("executable"):
        _process(file, package, found, element.get("cmd", "").split(),
                 xmlfiles.source_of(file, element, "executable", "code_line"))
    for element in root.iter("include"):
        if element.get("file"):
            found.launch.append(LaunchNode(
                "", "", "", "", (), (), _condition(element),
                xmlfiles.source_of(file, element, "include", "code_line"), file.name, "include", _share(element.get("file")),
                group=_group(element)))
    for element in root.iter(*SETS):
        words = " ".join([element.tag, *(f"{key}={value}" for key, value in element.attrib.items())])
        _not_applied(file, found, words, xmlfiles.source_of(file, element, element.tag, "code_line"))
    for element in root.iter("node", "node_container", "composable_node"):
        component = element.tag == "composable_node"
        start = xmlfiles.source_of(file, element, element.tag, "code_line")
        remaps, settings = [], []
        for child in element.iterchildren(etree.Element):
            if child.tag == "param" and child.get("name") and child.find("param") is not None:
                _not_read(file, found, "a parameter that holds further parameters",
                          xmlfiles.source_of(file, child, "param", "code_line"))
                continue
            where = xmlfiles.source_of(file, child, child.tag, "code_line")
            if child.tag == "remap":
                pair = named(child.get("from", ""), where), named(child.get("to", ""), where)
                if all(pair):
                    remaps.append((*pair, where))
            elif child.tag == "param" and child.get("from"):
                path = _share(child.get("from"))
                settings.append((None, "" if "$(" in path else path, where))
            elif child.tag == "param" and child.get("name"):
                written = settled(child.get("value", ""), where)
                value = _typed(written, child.get("type")) if written and not child.get("value-sep") else None
                if written and value is None:
                    _not_read(file, found, f"the value of the parameter {child.get('name')} as it is typed here", where)
                settings.append((child.get("name"), value, where))
        conditional = _condition(element)
        program = element.get("plugin", "") if component else element.get("exec", element.get("type", ""))
        found.launch.append(LaunchNode(
            settled(element.get("pkg", ""), start), settled(program, start),
            named(element.get("name", ""), start), named(element.get("namespace", element.get("ns", "")), start),
            tuple(remaps), tuple(settings), conditional, start, file.name, "component" if component else "node",
            arguments=_words(element.get("args", ""), element.get("ros_args", "")), group=_group(element)))


def _group(element) -> str:
    """What a group around it, or the file itself, sets for it."""
    for around in element.iterancestors():
        for child in around.iterchildren(*SETS):
            return f"{child.tag} {' '.join(child.attrib.values())}"[:80]
    return ""


def _condition(element) -> str:
    for one in (element, *element.iterancestors()):
        for key in ("if", "unless"):
            if one.get(key):
                return f"{key} {one.get(key)}"[:80]
    return ""


def _yaml(file: File, package: str, found: Found) -> None:
    loader = params.Loader(file.data.decode("utf-8", errors="replace"))
    try:
        root = loader.get_single_node()
        top = _pairs(root).get("launch") if root is not None else None
        if top is not None:
            _yaml_entries(file, package, found, loader, top[1], "", "")
    except (yaml.YAMLError, ValueError, RecursionError) as wrong:
        found.gaps.append({"id": f"{file.input}.launch{len(found.gaps) + 1}", "kind": "unreadable_source",
                           "about": file.name[:200], "text": params.unread(file, wrong),
                           "blocks": "nothing", "closed_by": "person"})
    finally:
        loader.dispose()


def _pairs(node) -> dict:
    """key: (key node, value node) of a YAML mapping."""
    if not isinstance(node, yaml.MappingNode):
        return {}
    return {key.value: (key, value) for key, value in node.value if isinstance(key, yaml.ScalarNode)}


def _yaml_entries(file, package, found, loader, node, conditional: str, group: str) -> None:
    """The entries of a launch list or of a group, in their order."""
    entries = [_pairs(one) for one in node.value] if isinstance(node, yaml.SequenceNode) else []
    group = group or next((f"{key}" for entry in entries for key in entry if key in SETS), "")
    for entry in entries:
        for what, (key, value) in entry.items():
            inner = loader.construct_object(value, deep=True)
            if not isinstance(inner, dict | list):
                continue
            own = next((f"{word} {inner[word]}"[:80] for word in ("if", "unless")
                        if isinstance(inner, dict) and word in inner), conditional)
            start = file.source(key.start_mark.line + 1)
            if what == "group":
                children = _pairs(value).get("children", (None, value))[1]
                _yaml_entries(file, package, found, loader, children, own, group)
            elif what == "include" and isinstance(inner, dict) and inner.get("file"):
                found.launch.append(LaunchNode("", "", "", "", (), (), own, start, file.name, "include",
                                               _share(str(inner["file"])), group=group))
            elif what == "executable" and isinstance(inner, dict):
                _process(file, package, found, str(inner.get("cmd", "")).split(), start)
            elif what == "node" and isinstance(inner, dict):
                found.launch.append(_yaml_node(file, package, found, inner, own, group, start))


def _yaml_node(file, package, found, node: dict, conditional: str, group: str, start: dict) -> LaunchNode:
    words = {key: str(node.get(key, "")) for key in ("pkg", "exec", "name", "namespace")}
    for key, value in words.items():
        if "$(" in value:
            found.unsettled(value[:80], "A launch argument or run-time value sets it.", package, start)
            words[key] = _substituted(value) if key in ("name", "namespace") else ""
    listed = {key: [one for one in node.get(key) or [] if isinstance(one, dict)] for key in ("remap", "param")}
    remaps = tuple((_substituted(str(one.get("from", ""))), _substituted(str(one.get("to", ""))), start)
                   for one in listed["remap"] if one.get("from") and one.get("to"))
    settings = []
    for one in listed["param"]:
        if "from" in one:
            path = _share(str(one["from"]))
            settings.append((None, "" if "$(" in path else path, start))
        elif "name" in one:
            value = one.get("value")
            if "$(" in str(value):
                found.unsettled(str(value)[:80], "A launch argument or run-time value sets it.", package, start)
                value = None
            settings.append((str(one["name"]), value, start))
    return LaunchNode(words["pkg"], words["exec"], words["name"], words["namespace"], remaps, tuple(settings),
                      conditional, start, file.name, arguments=_words(str(node.get("args", "")), str(node.get("ros_args", ""))), group=group)
