"""Which programs a launch file starts, read as text. Python, XML and YAML alike; nothing is run."""

import posixpath
import re
import shlex
from dataclasses import replace

import yaml
from lxml import etree

from . import environment, params, reached, ros_args, safety, tree, xmlfiles
from .code import File
from .items import Found, LaunchNode
from .python import arguments, called, literal

PROCESSES = ("ExecuteProcess", "ExecuteLocal")
LOADS = ("ros2", "control", "load_controller")  # the command line of ros2_control
SHELLS = ("sh", "bash")
SHELL_SIGN = re.compile(r"[;&|#<>`$!\n]")  # with one of these a shell does more than one command, or another one
AT_THE_END = "OnShutdown"  # what this event starts only runs when everything else stops
STATES = ("active", "start")  # with one of these the command also switches the controller on; "start" was the older word
NODES = ("Node", "ComposableNode", "LifecycleNode", "ComposableNodeContainer")
# What a launch group sets for everything in it, by its Python, XML and YAML names.
SETS = ("PushRosNamespace", "PushROSNamespace", "SetRemap", "push-ros-namespace", "push_ros_namespace",
        "set_remap")
# How Python puts a path together: with a slash between the words, or only around the path.
JOINS = ("join", "PathJoinSubstitution", "PathSubstitution", "Path")
SAME_PATH = ("get_package_share_directory", "get_package_share_path", "FindPackageShare", "TextSubstitution", "str",
             "abspath", "normpath", "realpath")
# Where Python writes to a variable, with the field that names it; and the calls that change a list or a dictionary.
WRITES = {"assignment": "left", "augmented_assignment": "left", "for_statement": "left", "for_in_clause": "left",
          "named_expression": "name"}
LOOPS = ("for_statement", "for_in_clause")
CHANGES = ("append", "extend", "insert", "remove", "pop", "clear", "update", "setdefault")
SEVERAL = "one of several "  # in the braces of a variable that is written more than once


def read(file: File, package: str, found: Found) -> None:
    if file.name.endswith(".py"):
        _python(file, package, found)
    elif file.name.endswith((".xml", ".launch")):
        _xml(file, package, found)
    else:
        _yaml(file, package, found)


class _Names:
    """What stands on the right side of each variable, to follow `parameters=[params]`.

    A variable that is written more than once, or changed, is not followed: what it holds where it is used is not worked out."""

    def __init__(self, root):
        self.other = _other_names(root)
        self.own = {tree.text(node.child_by_field_name("name")) for node in tree.walk(root)
                    if node.type in ("function_definition", "class_definition")}  # what the file makes may do anything
        self.written: dict[tuple, list] = {}  # (function, name): the right sides, None where it is not a plain one
        self.shared = {tree.text(name) for node in tree.walk(root) if node.type in ("global_statement", "nonlocal_statement")
                       for name in node.named_children}  # another function writes them
        changed = []
        for node in tree.walk(root):
            if node.type == "function_definition":
                for one in node.child_by_field_name("parameters").named_children:
                    self._write(next((word for word in tree.walk(one) if word.type == "identifier"), None))
            elif node.type == "call" and called(node) in CHANGES:
                changed.append(node.child_by_field_name("function").child_by_field_name("object"))
            elif node.type == "as_pattern_target":
                for one in node.named_children:
                    self._write(one)
            elif node.type in WRITES and (node.type != "assignment" or node.child_by_field_name("right")):
                target = node.child_by_field_name(WRITES[node.type])
                plain = node.type == "assignment" and target.type == "identifier"
                if target.type in ("subscript", "attribute"):
                    changed.append(target.named_children[0])
                    continue
                for one in tree.walk(target):
                    self._write(one, node.child_by_field_name("right") if plain else None)
                    if node.type in LOOPS:  # a loop writes it again and again
                        self._write(one)
        for one in changed:
            if one is not None and self._of(one):
                self._of(one).append(None)

    def _write(self, name, value=None) -> None:
        if name is not None and name.type == "identifier":
            self.written.setdefault((tree.function(name).id, tree.text(name)), []).append(value)

    def _of(self, name) -> list:
        """What is written to this variable, in the nearest function around it that writes one of this name."""
        place = tree.function(name)
        while (place.id, tree.text(name)) not in self.written and place.parent:
            place = tree.function(place.parent)
        return self.written.get((place.id, tree.text(name)), [])

    def value(self, name):
        written = self._of(name)
        return written[0] if len(written) == 1 and not self.several(name) else None

    def several(self, name) -> bool:
        return len(self._of(name)) > 1 or tree.text(name) in self.shared


def _python(file: File, package: str, found: Found) -> None:
    root = tree.PYTHON.parse(file.data).root_node
    names = _Names(root)

    def action(node) -> str:
        return names.other.get(called(node), called(node))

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
            where = file.source(tree.line(node), tree.last_line(node))
            words = [tree.text(one).strip("'\"") for one in tree.walk(given) if one.type == "string"] if given else []
            _process(file, found, _command(_resolve(given, names)), words or [tree.text(node)[:80]], where, _when(node, named),
                     not starts(node))
        elif action(node) == "IncludeLaunchDescription":
            count = len(found.launch)
            _include(file, package, found, node, names)
            if len(found.launch) > count and not starts(node):
                found.launch[-1] = replace(found.launch[-1], unstarted=True)
        elif action(node) in ("SetParameter", "SetParametersFromFile"):
            plain, named = arguments(node)
            name = literal(named.get("name", plain[0] if plain else None))[1] if action(node) == "SetParameter" else ""
            found.for_all.append(name if isinstance(name, str) else "")
        elif action(node) == "SetEnvironmentVariable":
            plain, named = arguments(node)
            name, value = (literal(_resolve(named.get(key, plain[at] if len(plain) > at else None), names))[1]
                           for at, key in enumerate(("name", "value")))
            conditional = not starts(node) or _held(node) or "condition" in named
            _set(found, name, None if conditional else value, root.text.decode("utf-8", "replace"), package,
                 file.source(tree.line(node), tree.last_line(node)))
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


def _command(given) -> list[str]:
    """The words of a command in Python. A word that only a run knows is its code in braces."""
    if given is None:
        return []
    if given.type in ("list", "tuple"):  # the parts of one word stand in a list of their own
        return ["".join(_command(one)) for one in given.named_children if one.type != "comment"]
    ok, word = literal(given)
    if ok and isinstance(word, str):
        return [word]
    if given.type == "call" and called(given) in ("FindExecutable", "split"):
        return [tree.text(one).strip("'\"") for one in tree.walk(given) if one.type == "string"]
    return [_braced(tree.text(given))]


def started(command: list[str], condition: str, source: dict, file_name: str) -> LaunchNode | None:
    """The spawner that does the same as a command that loads a controller. None for any other command, and for one of a
    shell that holds more than this: what the rest does, and whether it comes to this at all, is not followed."""
    if len(command) == 3 and command[0].rpartition("/")[2] in SHELLS and re.fullmatch(r"-\w*c", command[1]):
        command = command[2:]
    whole = re.sub(r"\{[^{}]*\}", lambda match: "".join(match[0].split()), " ".join(command))
    words = whole.replace("--set-state=", "--set-state ").split()
    if ("".join(words[:1]).rpartition("/")[2], *words[1:3]) != LOADS or SHELL_SIGN.search(re.sub(r"\{[^{}]*\}", "", whole)):
        return None
    given, state = words[3:], ""
    if "--set-state" in given:
        place = given.index("--set-state")
        state = "".join(given[place + 1:place + 2])
        given[place:place + 2] = []
    said = (state,) if "{" in state else tuple(given) if state in STATES else (*given, "--inactive")
    return LaunchNode("controller_manager", "spawner", "", "", (), (), condition, source, file_name, arguments=said)


def _process(file: File, found: Found, command: list[str], words: list[str], source: dict, condition: str = "",
             unstarted: bool = False) -> None:
    """A program that is started as it is, beside the nodes. A known sender of commands counts as its node. `words` are those
    of the command that stand in the file as plain text."""
    if spawner := started(command, condition, source, file.name):
        found.launch.append(replace(spawner, unstarted=unstarted))
        return
    if name := safety.sender(words):
        found.launch.append(LaunchNode(name, words[-1], "", "", (), (), "", source, file.name))
        return
    said = f"{file.name} starts a program that was not read: {' '.join(words)}"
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
    return _above(_shares(value))


def _shares(value: str) -> str:
    return re.sub(r"\$\(find(?:-pkg-share)?\s+([^\s()$]+)\s*\)", r"\1", value)


def _above(path: str) -> str:
    """own/../other/a.yaml is other/a.yaml. What only a run knows may hold folders itself, so beside it the path stays."""
    return posixpath.normpath(path) if ".." in path.split("/") and not re.search(r"\{|\$\(", path) else path


def _split(value: str) -> tuple[str, ...]:
    """`args="a -c b"`, split like a shell does."""
    try:
        return tuple(shlex.split(_substituted(_shares(value))))
    except ValueError:
        return (_braced(value),)


def _words(args: str, ros_args: str) -> tuple[str, ...]:
    """The words of `args` and, marked as for ROS, those of `ros_args`."""
    return (*_split(args), *(("--ros-args", *_split(ros_args), "--") if ros_args else ()))


def _when(node, named: dict) -> str:
    """The condition under which an action of a Python launch file runs, or ""."""
    return tree.text(named["condition"])[:80] if "condition" in named else _held(node)


def _node(file, package, found, node, names, class_name: str) -> None:
    others, named = arguments(node)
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
            if not ok and ros_args.controller_files((*result[-1:], path := _above(_path(one, names, {})))) and (
                    path.endswith((".yaml", ".yml")) and "{" not in path):
                ok, word = True, path
            if not ok or not isinstance(word, str):
                found.unsettled(f"{key} {tree.text(one)[:80]}", "The launch file builds it at run time.", package,
                                file.source(tree.line(one), tree.last_line(one)))
                word = _braced(tree.text(one))
            result.append(word)
        return tuple(result)

    for one in others:  # **settings: any of its arguments may stand there
        found.unsettled(tree.text(one)[:80], "The launch file builds it at run time.", package,
                        file.source(tree.line(one), tree.last_line(one)))
    ros = (*words("ros_arguments"), *(_braced(tree.text(one)) for one in others))
    conditional = _when(node, named)
    remaps = _remaps(file, package, found, named.get("remappings"), names)
    parameters = _parameters(file, package, found, named.get("parameters"), names)
    found.launch.append(LaunchNode(text_of("package"), text_of("executable") or text_of("plugin"), text_of("name", True),
                                   text_of("namespace", True), remaps, parameters, conditional, start, file.name,
                                   "component" if class_name == "ComposableNode" else "node",
                                   arguments=(*words("arguments"), *(("--ros-args", *ros, "--") if ros else ()))))


def _include(file, package, found, node, names) -> None:
    plain, named = arguments(node)
    target = named.get("launch_description_source", plain[0] if plain else None)
    target = _resolve(target, names)
    if target is None:
        return
    # an unknown folder in front is left out: the end of the path is enough to look for the file
    try:
        path = _above(re.sub(rf"^(\{{(?!{SEVERAL})[^{{}}'\"]*\}}/*)+", "", _path(target, names, {})))[:400]
    except RecursionError:
        path = ""
    if "{" in path:
        found.unsettled(tree.text(target)[:80], "The launch file builds the path of this include at run time.", package,
                        file.source(tree.line(target), tree.last_line(target)))
    path = path or tree.text(target)[:120]
    conditional = _when(node, named)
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
        if around.type == "call" and called(around) == AT_THE_END:
            return AT_THE_END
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


def _same_path(call, names) -> bool:
    """Whether a call gives the path back that it is given, or the folder of that package."""
    if called(call) == "find":  # many things have a method of this name
        return "FindPackageShare" in tree.text(call.child_by_field_name("function"))
    return called(call) not in names.own and (called(call) in SAME_PATH or called(call).endswith("LaunchDescriptionSource"))


def _joins_folders(call, names) -> bool:
    """Whether a call puts a path together. `'_'.join` puts a text together."""
    if called(call) in names.own:
        return False
    if called(call) != "join":
        return called(call) in JOINS
    module = tree.text(call.child_by_field_name("function")).rpartition(".")[0]
    return not module or names.other.get(module, module).rpartition(".")[2] == "path"


def _path(node, names: _Names, held: dict) -> str:
    """The path that this code builds, with what its variables hold. What only a run knows stays as its code in braces.

    `held` is what the variables hold, each read once and cut: else one that names itself would never end, and a few
    lines that double each other would fill the memory."""
    def each(nodes, between: str = "") -> str:
        words = [_path(one, names, held) for one in nodes if one.type != "comment"]
        top = max((place for place, word in enumerate(words) if between and word.startswith("/")), default=0)
        return between.join(words[top:])  # os.path.join leaves out what stands before a path that starts at the top

    if node.type == "identifier" and names.several(node):
        return _braced(SEVERAL + tree.text(node))
    if node.type == "identifier" and (value := names.value(node)):
        if value.id not in held:
            held[value.id] = _braced(tree.text(node))
            held[value.id] = _path(value, names, held)[:400]
        return held[value.id]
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
        if _joins_folders(node, names):
            return each(given[0].named_children if len(given) == 1 and given[0].type == "list" else given, "/")
        if given and _same_path(node, names):
            return each(given)
    return _braced(tree.text(node))


def _set(found: Found, name, value, text: str, package: str, where: dict) -> None:
    """A variable of the environment that the file sets, for what it starts after it. `text` is the file: where it also takes
    the variable away again, nobody knows which of the two a node sees."""
    if not isinstance(name, str) or name not in environment.VALUES or value == "":
        return
    taken_away = re.search(rf"(?i)unset_?env\w*\W[^)>]*?\b{name}\b", text)
    environment.told(found, name, value if isinstance(value, str) and not taken_away else None, package, where)


def _resolve(node, names: _Names):
    for _ in range(3):
        if node is not None and node.type == "identifier":
            node = names.value(node) or node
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
            text = _parameter_file(real, names)
            settings.append((None, text, file.source(tree.line(entry), tree.last_line(entry))))
            if not text:
                found.unsettled(tree.text(entry)[:80], "The parameter file is named at run time.", package,
                                file.source(tree.line(entry), tree.last_line(entry)))
    return tuple(settings)


def _parameter_file(node, names) -> str:
    """The path of a parameter file, with what the variables hold. What only a run knows stands in it in braces."""
    if node.type == "call" and called(node) == "ParameterFile":
        plain, named = arguments(node)
        node = named.get("param_file", plain[0] if plain else node)
    try:
        path = _above(_path(node, names, {}))
    except RecursionError:
        return ""
    return path if path.endswith((".yaml", ".yml")) else ""


def _xml(file: File, package: str, found: Found) -> None:
    root = xmlfiles.parse(file, found)
    if root is None:
        params.lost(file, found, r"\w+")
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
        command = _substituted(element.get("cmd", "")).split()
        _process(file, found, command, command, xmlfiles.source_of(file, element, "executable", "code_line"), _condition(element))
    for element in root.iter("set_env"):
        _set(found, element.get("name"), None if _condition(element) else element.get("value"), "\n".join(file.lines), package,
             xmlfiles.source_of(file, element, "set_env", "code_line"))
    for element in root.iter("set_parameter", "set_parameters_from_file"):
        found.for_all.append(element.get("name", ""))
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
        params.lost(file, found, r"\w+")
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
                command = _substituted(str(inner.get("cmd", ""))).split()
                _process(file, found, command, command, start, own)
            elif what == "set_env" and isinstance(inner, dict):
                name, written = (_pairs(value).get(word, (None, None))[1] for word in ("name", "value"))
                _set(found, getattr(name, "value", None), None if own else getattr(written, "value", None), "\n".join(file.lines),
                     package, start)
            elif what in ("set_parameter", "set_parameters_from_file") and isinstance(inner, dict):
                found.for_all.append(str(inner.get("name", "")))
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
