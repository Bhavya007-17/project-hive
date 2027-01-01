"""Runs inside the sandbox as its only program: expands one xacro file or walks one launch file, and writes text to /out.
"fingerprint" and "compare" do the same, but only hashes of the results come out.

It starts no node. Actions that would start a program are written down and never executed.
Do not run it anywhere else: loading a launch file runs the robot's code.
"""

import filecmp
import importlib
import itertools
import json
import math
import os
import random
import re
import shutil
import sys
import tempfile
from bisect import bisect
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path

import hive_asked
from hive_asked import CODE, GONE, ROBOT

OUT = Path("/out")
SKIP = {".git", "build", "install", "log"}
INSTALL = re.compile(r"(?is)\binstall\s*\(\s*(?:DIRECTORY|FILES|PROGRAMS)\b([^()]*?)\bDESTINATION\s+([^\s()]+)([^()]*)")
COMMENT = re.compile(r"(?s)#\[(=*)\[.*?\]\1\]|#[^\n]*")
TRACE = re.compile(r"Traceback \(most recent call last\):\n(?:[ \t].*\n)+")
# How launch says that nobody gave an argument. Python says something like it about a function.
MISSING = re.compile(r"""(?:Included launch description missing required|Required launch) argument (['"])([^'"]{1,80})\1 (?:\(description: |was not provided)""")
COLOR = re.compile(r"\x1b\[[\d;]*m")
NO_BOX, FAILED = 70, 3
MOST = 32  # sets of arguments that are compared for one file; chosen
OTHER = {"true": ["false"], "false": ["true"], "True": ["False"], "False": ["True"]}


def main() -> int:
    if not os.uname().release.endswith("-gvisor"):
        print("This is not gVisor, so no robot code is loaded.", file=sys.stderr)
        return NO_BOX
    order = json.loads(sys.argv[1])
    if order["do"] == "nothing":  # it only shows that the sandbox starts
        return 0
    try:
        prepare()
        for name, value in order.get("environment", {}).items():
            os.environ.setdefault(name, value)  # one that the sandbox has for itself stays, and who asks for it gets a gap
        done = {"xacro": expand_xacro, "launch": walk_launch, "compare": compare, "fingerprint": fingerprint}[order["do"]](
            CODE / order["file"], order["arguments"])
    except BaseException as wrong:  # also SystemExit and what a robot's own code raises
        print(f"\n{reason(wrong)}", file=sys.stderr)
        return FAILED
    write("result.json", json.dumps({"file": order["file"], "arguments": order["arguments"]} | done, indent=1,
                                    ensure_ascii=False, default=str) + "\n")
    return 0


def prepare() -> None:
    """Makes the robot's source folders look installed, because nothing is built here, and makes made-up names repeat."""
    index = ROBOT / "share/ament_index/resource_index/packages"
    index.mkdir(parents=True)
    python = ROBOT / "python"  # only the packages themselves: a folder called launch next to one would hide ROS's launch
    python.mkdir()
    for name, folder in packages(CODE).items():
        (index / name).touch()
        hive_asked.said |= dict.fromkeys(install(folder, name, ROBOT / "share" / name))
        if (folder / name / "__init__.py").is_file():
            (python / name).symlink_to(folder / name)
    sys.path.insert(0, str(python))
    os.environ["AMENT_PREFIX_PATH"] = f"{ROBOT}:{os.environ['AMENT_PREFIX_PATH']}"
    os.environ["PYTHONPATH"] = ":".join(path for path in sys.path if path)
    random.seed(0)
    tempfile._name_sequence = (f"{number:04}" for number in range(10**4))
    hive_asked.listen()


def packages(top: Path) -> dict[str, Path]:
    """Every package of the code with its folder. A name that is there twice is left out: nobody knows which one runs."""
    found, twice = {}, set()
    for folder, below, names in os.walk(top):
        below[:] = sorted(set(below) - SKIP)
        if "package.xml" in names:
            text = Path(folder, "package.xml").read_text(errors="replace")
            if name := re.search(r"<name>\s*([A-Za-z0-9_-]+)\s*</name>", text):
                twice |= {name[1]} & found.keys()
                found[name[1]] = Path(folder)
    return {name: folder for name, folder in found.items() if name not in twice}


def install(folder: Path, name: str, share: Path) -> list[str]:
    """Lays a package out as its build does. Gives a sentence for each line of its CMakeLists.txt that nobody can follow."""
    lay(folder, share)
    said = []
    for source, place, sure in dict.fromkeys(moved(folder, name)):
        try:
            open_ = lay(source, share / place, sure)
        except OSError:  # such as a name that is too long
            open_ = [share / place]
        if open_:
            said.append(f"The CMakeLists.txt of {name} installs {str(source.relative_to(folder))[:80]} at "
                        f"{str(open_[0].relative_to(share))[:80]}{f' and {len(open_) - 1} more places' if open_[1:] else ''}, "
                        "and nobody can tell what lies there on the robot.")
    return said


def moved(folder: Path, name: str) -> list[tuple[Path, str, bool]]:
    """What the CMakeLists.txt puts at another place than it has in the source, as (source, place in the share folder, sure).
    It is not sure on a condition, or when some files can be left out."""
    lists = folder / "CMakeLists.txt"
    text = COMMENT.sub("", lists.read_text(errors="replace")) if lists.is_file() else ""
    text = text.replace("${PROJECT_NAME}", name).replace("${CMAKE_CURRENT_SOURCE_DIR}/", "")
    opens, closes = ([one.start() for one in re.finditer(rf"(?i)\b{word}\s*\(", text)] for word in ("(?:if|foreach)", "end(?:if|foreach)"))
    found = []
    for line in INSTALL.finditer(text):
        sources, target, more = line.groups()
        share, _, below = target.strip('"').strip("/").removeprefix("${CMAKE_INSTALL_PREFIX}/").partition(f"share/{name}")
        sure = bisect(opens, line.start()) == bisect(closes, line.start()) and not re.search(r"(?i)\b(PATTERN|REGEX)\b", more)
        renamed = re.search(r"(?i)\bRENAME\s+\"?([^\s\"]+)", more)
        for one in sources.replace('"', "").split():
            source = Path(os.path.normpath(folder / one))
            place = os.path.normpath(f"./{below}/{'' if one.endswith('/') else renamed[1] if renamed else source.name}")
            inside = source.is_relative_to(folder) and not place.startswith("..") and not share and below[:1] in ("", "/")
            if inside and os.path.exists(source) and source != folder / place:
                found.append((source, place, sure))
    return found


def lay(source: Path, target: Path, sure: bool = True) -> list[Path]:
    """Links a file or folder to its place. What is there already stays beside it, as when a build installs both. Gives the
    places where something else lies that does not go together with it, or that it replaces without being sure."""
    for above in reversed(target.relative_to(ROBOT).parents):
        if (ROBOT / above).is_file():
            return [target]
        unfold(ROBOT / above)
    if source.is_dir() and target.is_dir():
        unfold(target)
        return [place for one in source.iterdir() for place in lay(one, target / one.name, sure)]
    if target.is_dir() or source.is_dir() and target.exists():
        return [target]
    other = not sure and target.is_file() and not filecmp.cmp(source, target, shallow=False)
    target.unlink(missing_ok=True)
    target.symlink_to(source)
    return [target] if other else []


def unfold(folder: Path) -> None:
    """Makes a link to a folder a real folder with links in it, so that more can be laid into it."""
    if not folder.is_symlink():
        folder.mkdir(exist_ok=True)
        return
    there = folder.resolve()
    folder.unlink()
    folder.mkdir()
    for one in there.iterdir():
        (folder / one.name).symlink_to(one)


def expand_xacro(path: Path, arguments: dict[str, str]) -> dict:
    import xacro

    document = xacro.process_file(str(path), mappings=dict(arguments))
    write("robot_1.urdf", document.toprettyxml(indent="  "))
    return {"version": version("xacro"), "urdf": "robot_1.urdf", "unsure": list(hive_asked.said)}


def walk_launch(path: Path, arguments: dict[str, str]) -> dict:
    """A file that stops because nobody has a package is read again as if the package is installed: it may only include a launch
    file from there. Not at once, because a file can have its own way without the package."""
    said, variables = dict(hive_asked.said), dict(os.environ)
    while True:
        try:
            return once(path, arguments)
        except Exception as wrong:
            name = lacking(wrong)
            if not name or name in hive_asked.gone:
                raise
            hive_asked.gone.add(name)
            hive_asked.said, hive_asked.models = dict(said), []
            os.environ.clear()
            os.environ.update(variables)  # a launch file writes into them
            for file in OUT.iterdir():
                file.unlink()


def once(path: Path, arguments: dict[str, str]) -> dict:
    from launch import LaunchContext
    from launch.actions import IncludeLaunchDescription
    from launch.launch_description_sources import AnyLaunchDescriptionSource

    top = AnyLaunchDescriptionSource(str(path))
    context = LaunchContext(argv=[f"{name}:={value}" for name, value in arguments.items()])
    walk = Walk(context)
    walk.answer()
    walk.through([IncludeLaunchDescription(top, launch_arguments=list(arguments.items()))])
    read_models_again()
    return {"version": version("launch"), "declared": walk.declared, "nodes": walk.nodes, "processes": walk.processes,
            "not_followed": walk.not_followed, "unsure": walk.unsure + list(hive_asked.said)}


def read_models_again() -> None:
    """A launch file starts xacro as a program of its own. Read here as well, it says what it asks of the computer."""
    import xacro
    from xacro.cli import process_args

    for words in hive_asked.models:
        options, file = process_args(words)
        xacro.process_file(file, **vars(options))


def fingerprint(path: Path, arguments: dict[str, str]) -> dict:
    """The hash of what exactly these arguments give. Two results with one hash start the same robot."""
    first = apart(path, arguments)
    if "why" in first:
        raise RuntimeError(first["why"])
    return {"left_out": 0, "sets": [{"arguments": arguments, "hash": first["hash"]}]}


def compare(path: Path, arguments: dict[str, str]) -> dict:
    """The same for every known choice of the other arguments. One that has no default is always given one of its choices."""
    start, first = working(path, arguments, iter(range(MOST)))
    if "why" in first:
        raise RuntimeError(first["why"])
    sets, left_out = variations(first["declared"], arguments)
    found = [first, *(apart(path, start | one) for one in sets[1:])]
    return {"left_out": left_out, "sets": [{"arguments": start | one, key: result[key]} for one, result in
                                           zip(sets, found, strict=True) for key in ("hash", "why") if key in result]}


def working(path: Path, arguments: dict[str, str], tries) -> tuple[dict[str, str], dict]:
    """The first choices of the arguments without a default with which the file can be read, and what it gives then. When none
    works, the last one that was tried."""
    done = arguments, apart(path, arguments)
    for name, choices in done[1].get("needs", {}).items():
        for choice, _ in zip(choices, tries):  # noqa: B905  the tries end first when there are too many
            done = working(path, arguments | {name: choice}, tries)
            if "why" not in done[1]:
                break
    return done


def variations(declared: list[dict], given: dict[str, str]) -> tuple[list[dict[str, str]], int]:
    """The defaults first, then every known choice of the arguments that were not given, and how many sets are left out.

    A choice is known when the file lists it, or when the default is true or false. All combinations are made as long as
    they are few, otherwise each change by itself.
    """
    others = {}
    for one in declared:
        default = one["default"] if one["value"] is None else one["value"]
        listed = [choice for choice in one["choices"] if choice != default] or OTHER.get(default, [])
        if one["name"] not in given and listed:
            others.setdefault(one["name"], [{}, *({one["name"]: choice} for choice in listed)])
    count = math.prod(map(len, others.values()))
    if count <= MOST:
        sets = [{name: value for one in row for name, value in one.items()} for row in itertools.product(*others.values())]
    else:
        sets = [{}, *(one for choices in others.values() for one in choices[1:])][:MOST]
    return sorted(sets, key=len), count - len(sets)


def apart(path: Path, arguments: dict[str, str]) -> dict:
    """One walk in its own process, so that it leaves nothing behind for the next one."""
    global OUT
    load_ros()
    before = set(Path("/tmp").iterdir())
    folder = Path("/tmp/apart")
    folder.mkdir()
    if (child := os.fork()) == 0:
        try:
            OUT = folder
            done = (expand_xacro if path.suffix == ".xacro" else walk_launch)(path, arguments)
            declared = done.pop("declared") if "declared" in done else xacro_arguments(path)
            texts = {file.name: file.read_text() for file in sorted(folder.iterdir())}
            words = json.dumps([done, texts], sort_keys=True, default=str)
            said = {"hash": sha256(words.encode()).hexdigest(), "declared": declared}
        except BaseException as wrong:
            said = {"why": reason(wrong), "needs": {} if path.suffix == ".xacro" else needed(path, arguments, str(wrong))}
        (folder / "said.json").write_text(json.dumps(said, default=str))
        os._exit(0)
    os.waitpid(child, 0)
    said = folder / "said.json"
    result = json.loads(said.read_text()) if said.is_file() else {"why": "The file ended the program that read it."}
    for left in set(Path("/tmp").iterdir()) - before:  # the next walk gets the same names for its files
        shutil.rmtree(left) if left.is_dir() and not left.is_symlink() else left.unlink()
    return result


def load_ros() -> None:
    """ROS's own programs, so that each walk starts with them and does not load them again. No code of a robot runs here."""
    for name in ("launch.launch_description_sources", "launch_ros.actions", "launch_xml", "launch_yaml", "xacro"):
        importlib.import_module(name)


def needed(path: Path, arguments: dict[str, str], wrong: str) -> dict[str, list[str]]:
    """The argument that a launch file stopped for, because nobody gave it, with the choices that the file lists."""
    from launch import LaunchContext
    from launch.launch_description_sources import AnyLaunchDescriptionSource

    try:
        declared = AnyLaunchDescriptionSource(str(path)).get_launch_description(LaunchContext()).get_launch_arguments()
    except BaseException:  # the file itself is broken, and the reason is said already
        return {}
    return {one.name: [str(choice) for choice in one.choices or []] for one in declared
            if one.default_value is None and one.name not in arguments and re.search(rf"""argument ['"]{re.escape(one.name)}['"]""", wrong)}


def xacro_arguments(path: Path) -> list[dict]:
    from xml.etree import ElementTree

    return [{"name": one.get("name"), "value": None, "default": one.get("default"), "choices": []}
            for one in ElementTree.parse(path).iter("{http://www.ros.org/wiki/xacro}arg")]


class Walk:
    """Goes through a launch description the way `ros2 launch` does, but writes down every program instead of starting it."""

    def __init__(self, context):
        self.context = context
        self.start = dict(context.environment)
        self.declared, self.nodes, self.processes, self.not_followed, self.unsure = [], [], [], [], []
        self.texts = {}  # text of an exported file -> its name

    def answer(self) -> None:
        """A launch file can ask a node that it has just started for one of its settings. No node runs here, but what the file
        gave this node is written down. Nobody can answer another question to a running robot."""
        import subprocess
        from types import SimpleNamespace

        from launch.substitutions import command

        def run(words, **how):
            if Path(words[0]).name != "ros2":
                return subprocess.run(words, **how)
            known = words[1:4] == ["param", "get", "--hide-type"] and len(words) == 6
            texts = {self.given(one, words[5]) for one in self.nodes if known and full_name(one) == f"/{words[4].lstrip('/')}"}
            if len(texts) != 1 or None in texts:
                raise Running(f"It asks the running robot ({' '.join(words)[:120]}), and no robot runs here.")
            return subprocess.CompletedProcess(words, 0, texts.pop(), "")

        hive_asked.BETWEEN.add(run.__code__.co_filename)  # else this would be the one that asks, and not the robot's file
        command.subprocess = SimpleNamespace(run=run, PIPE=subprocess.PIPE, STDOUT=subprocess.STDOUT)

    def given(self, node: dict, name: str) -> str | None:
        """The text that this node has as a setting. None when that is not sure: rcl joins all settings by the section of the
        parameter files that they stand in, and the section that was named last wins. So another place that names the setting can
        win wherever it stands. Of two values from the launch file itself the later one always wins, of three not."""
        words = node["arguments"]
        files = [one["file"] for one in node["settings"] if "name" not in one]
        files += [word for before, word in itertools.pairwise(words) if before == "--params-file"]
        given = [one.get("file") for one in node["settings"] if one.get("name") == name]
        if len(given) > 2 or any(name in word for word in words) or any(self.can_set(file, name) for file in files):
            return None
        return next((text for text, file in self.texts.items() if given and file == given[-1]), None)

    def can_set(self, file: str, name: str) -> bool:
        """Whether a parameter file names this setting, for whatever node. Also true when it cannot be read."""
        import yaml

        try:
            text = next((text for text, known in self.texts.items() if known == file), None) or (CODE / file).read_text()
            return any(key.endswith(f"ros__parameters.{name}") for key, _ in flat(yaml.safe_load(text)))
        except Exception:
            return True

    def through(self, entities) -> None:
        from launch.action import Action
        from launch.actions import DeclareLaunchArgument, EmitEvent, ExecuteLocal, IncludeLaunchDescription, OpaqueCoroutine
        from launch.actions import PopLaunchConfigurations, PushLaunchConfigurations, RegisterEventHandler, SetLaunchConfiguration
        from launch.actions import Shutdown, TimerAction
        from launch_ros.actions import LifecycleTransition, LoadComposableNodes, Node

        for entity in entities or []:
            if isinstance(entity, IncludeLaunchDescription) and (file := self.gone(entity)):
                self.not_followed.append(file)
                self.through([SetLaunchConfiguration(name, value) for name, value in entity.launch_arguments])
                continue
            held = isinstance(entity, (EmitEvent, ExecuteLocal, LifecycleTransition, LoadComposableNodes, OpaqueCoroutine,
                                       RegisterEventHandler, TimerAction))
            if not held:
                self.through(entity.visit(self.context))
                if isinstance(entity, DeclareLaunchArgument):
                    self.declare(entity)
            elif isinstance(entity, Action) and entity.condition is not None and not entity.condition.evaluate(self.context):
                continue
            elif isinstance(entity, Node):
                self.node(entity)
                self.afterwards(entity)
            elif isinstance(entity, ExecuteLocal):
                self.afterwards(entity)
                command = getattr(entity, "cmd", None) or entity.process_description.cmd
                self.processes.append({"command": [self.text(word) for word in command]} | self.environment())
            elif isinstance(entity, LoadComposableNodes):
                self.components(entity._LoadComposableNodes__composable_node_descriptions)
            elif isinstance(entity, TimerAction):
                self.through([PushLaunchConfigurations(), *entity.actions, PopLaunchConfigurations()])
            elif isinstance(entity, RegisterEventHandler):
                self.event_handler(entity.event_handler)
            elif not isinstance(entity, Shutdown):  # that one starts nothing
                self.not_followed.append(type(entity).__name__)

    def gone(self, entity) -> str:
        """The file that this action includes, when it belongs to a package that nobody has."""
        if not hive_asked.gone or entity.condition is not None and not entity.condition.evaluate(self.context):
            return ""
        file = nobody_has(Path(self.text(entity.launch_description_source._LaunchDescriptionSource__location) or "/"))
        return file and f"the launch file {file}"

    def declare(self, entity) -> None:
        name = entity.name
        default = None if entity.default_value is None else self.text(entity.default_value)
        self.declared.append({"name": name, "value": self.context.launch_configurations.get(name), "default": default,
                              "choices": [str(one) for one in entity.choices or []], "says": entity.description})

    def afterwards(self, entity) -> None:
        """What starts when this program ends. A function is not called: it wants to see how the program ended."""
        then = entity._ExecuteLocal__on_exit
        if callable(then):
            self.not_followed.append("what a function for on_exit gives")
        elif then:
            self.through(then if isinstance(then, (list, tuple)) else [then])

    def event_handler(self, handler) -> None:
        from launch.event_handlers import OnShutdown

        if isinstance(handler, OnShutdown):
            return  # what runs when everything ends is not the robot
        words, entities = handler.describe()
        if entities:
            self.through(entities)
        else:
            self.not_followed.append(type(handler).__name__)

    def node(self, node) -> None:
        from launch_ros.utilities import evaluate_parameters

        node._perform_substitutions(self.context)
        namespace, _, name = node.node_name.rpartition("/")
        entry = {"what": "node", "package": self.text(node.node_package), "program": self.text(node.node_executable),
                 "name": None if name == node.UNSPECIFIED_NODE_NAME else name,
                 "namespace": None if node.UNSPECIFIED_NODE_NAMESPACE in namespace else namespace or "/"}
        words, for_ros = node._Node__arguments or [], node._Node__ros_arguments or []
        if for_ros:  # so launch_ros starts the node; the last word ends the words for ROS
            words = [*words, "--ros-args", *for_ros, "--"]
        settings = []
        for_all = self.context.launch_configurations.get("global_params", [])
        for one in for_all:  # SetParameter: launch_ros writes it only on the command line, in front of what is the node's own
            settings += self.parameter(one[0], str(one[1])) if isinstance(one, tuple) else self.parameter_file(one, node.node_name)
        own = (node._Node__expanded_parameter_arguments or [])[sum(not isinstance(one, tuple) for one in for_all):]
        for value, is_file in own:
            settings += self.parameter_file(value, node.node_name) if is_file else self.parameter(*value.split(":=", 1))
        renames = [{"from": old, "to": new} for old, new in node.expanded_remapping_rules or []]
        self.nodes.append(entry | {"arguments": [self.text(word) for word in words], "settings": settings,
                                   "renames": renames} | self.environment())
        self.components(getattr(node, "_ComposableNodeContainer__composable_node_descriptions", None) or [])
        for file in evaluate_parameters(self.context, node._Node__parameters or []):
            if isinstance(file, Path) and not file.is_file():  # launch only warns
                where = nobody_has(file) or f"{self.place(file)}, and that file is not there"
                self.unsure.append(f"{entry['program']} gets its settings from {where}.")

    def components(self, descriptions) -> None:
        from launch_ros.actions.load_composable_nodes import get_composable_node_load_request
        from rclpy.parameter import parameter_value_to_python

        for one in descriptions:
            wanted = get_composable_node_load_request(one, self.context)
            if wanted is None:
                continue
            settings = [self.setting(each.name, parameter_value_to_python(each.value)) for each in wanted.parameters]
            renames = [dict(zip(("from", "to"), rule.split(":=", 1), strict=True)) for rule in wanted.remap_rules]
            self.nodes.append({"what": "component", "package": wanted.package_name, "program": wanted.plugin_name,
                               "name": wanted.node_name or None, "namespace": wanted.node_namespace or None,
                               "arguments": [], "settings": settings, "renames": renames} | self.environment())

    def parameter_file(self, name: str, node: str) -> list[dict]:
        """A file of the code or of ROS keeps its name. One that launch wrote just now is read or handed out."""
        import yaml

        path = Path(name)
        if not path.is_relative_to("/tmp") or path.is_relative_to(ROBOT) or path.is_relative_to(GONE):
            return [{"file": self.place(path)}]
        text = path.read_text()
        loader = type("Loader", (yaml.SafeLoader,), {})  # launch writes a list as !!python/tuple
        loader.add_constructor("tag:yaml.org,2002:python/tuple", yaml.SafeLoader.construct_yaml_seq)
        content = yaml.load(text, loader)
        if path.name.startswith("launch_params_") and list(content) in (["/**"], [node]):  # values given in the launch file
            return [self.setting(key, value) for key, value in flat(next(iter(content.values()))["ros__parameters"])]
        return [{"file": self.export(text, "params", "yaml")}]

    def place(self, path: Path) -> str:
        real = path.resolve()
        return str(real.relative_to(CODE) if real.is_relative_to(CODE) else real)

    def parameter(self, name: str, value: str) -> list[dict]:
        import yaml

        return [self.setting(name, yaml.safe_load(value))]

    def setting(self, name: str, value) -> dict:
        if isinstance(value, str) and "<robot" in value[:5000]:
            return {"name": name, "file": self.export(value, "robot", "urdf")}
        return {"name": name, "value": value}

    def export(self, text: str, kind: str, end: str) -> str:
        if text not in self.texts:
            self.texts[text] = f"{kind}_{1 + sum(name.startswith(kind) for name in self.texts.values())}.{end}"
            write(self.texts[text], text)
        return self.texts[text]

    def environment(self) -> dict:
        now = dict(self.context.environment)
        changed = {key: now.get(key) for key in sorted(now.keys() | self.start.keys()) if now.get(key) != self.start.get(key)}
        return {"environment": changed} if changed else {}

    def text(self, value) -> str | None:
        from launch.utilities import normalize_to_list_of_substitutions, perform_substitutions

        return None if value is None else perform_substitutions(self.context, normalize_to_list_of_substitutions(value))


def full_name(node: dict) -> str:
    """The name that a node answers to. As in rcl, the first rule that fits wins, also one in the old form without --ros-args.
    Launch writes the words of the launch file first, then name= and namespace=, then the remappings. Without a rule the node is
    taken to be called like its program."""
    rules = [*node["arguments"]]
    rules += [f"{rule}:={node[key]}" for rule, key in (("__node", "name"), ("__ns", "namespace")) if node[key]]
    rules += [f"{one['from']}:={one['to']}" for one in node["renames"]]
    found = [rule for rule in (re.fullmatch(r"(?:([^:]+):)?__(node|name|ns):=(.+)", rule) for rule in rules) if rule]
    name = node["program"]
    name = next((rule[3] for rule in found if rule[2] != "ns" and rule[1] in (None, name)), name)
    space = next((rule[3] for rule in found if rule[2] == "ns" and rule[1] in (None, name)), "")
    return f"{space.rstrip('/')}/{name}"


def flat(values: dict, before: str = ""):
    for key, value in values.items():
        if isinstance(value, dict):
            yield from flat(value, f"{before}{key}.")
        else:
            yield before + str(key), value


def write(name: str, text: str) -> None:
    (OUT / name).write_text(text, encoding="utf-8")


class Running(Exception):
    """The launch file wants to know something of the robot while it runs."""


def nobody_has(path: Path) -> str:
    """The file in words, when it belongs to a package that nobody has."""
    if not path.is_relative_to(GONE) or path == GONE:
        return ""
    name, *folders = path.relative_to(GONE).parts
    file = "/".join(folders[2:] if folders[:2] == ["share", name] else folders)
    return f"{file} of the package {name}, which is neither in the code nor in the sandbox"


def first(wrong: BaseException) -> tuple[BaseException, str]:
    """What went wrong in the first place, and its words in one line."""
    while wrong.__cause__ is not None:
        wrong = wrong.__cause__
    words, _, printed = str(wrong).partition("\nCaptured stderr output:")
    if printed := " ".join(TRACE.sub("", printed).split()):
        words = f"{printed} ({words})"  # a long path in the command may not push out what the command said
    return wrong, " ".join(COLOR.sub("", words).split())


def lacking(wrong: BaseException) -> str:
    """The package that nobody has, when that is what went wrong."""
    wrong, words = first(wrong)
    if name := re.search(rf"{GONE}/([\w.+-]+)", words):
        return name[1]
    if type(wrong).__name__ == "PackageNotFoundError" or "PackageNotFoundError'>:" in words:  # a substitution keeps it as text
        name = re.search(r"package '([\w.+-]+)' not found", words) or re.search(r"(?:^|')(\w+)(?:'|$)", words)
        return name[1] if name else words[:80]
    return ""


def reason(wrong: BaseException) -> str:
    """One line for the gap. A missing package and a value that only this robot has are the usual ones, so they get plain words."""
    if package := lacking(wrong):
        return f"The package {package} is neither in the code nor in the sandbox."
    wrong, words = first(wrong)
    if isinstance(wrong, Running):
        return str(wrong)
    if value := MISSING.search(words):
        return (f"It needs a value for {value[2]}, which only this robot has. Hand in its start script, with the line that "
                "starts this file.")
    said = f"{type(wrong).__name__}: {words}"[:200]
    if names := list(hive_asked.missing):
        needed = next((name for name in names if re.fullmatch(rf"(environment variable )?'{name}'( does not exist| is not set)?", words)), "")
        said = (f"It needs the variable {needed}" if needed else
                f"{said}. It asked for the variable{'s' if names[1:] else ''} {', '.join(names[:3])}")
        said += (f" of the robot's computer, and nobody gave {'it' if needed or not names[1:] else 'them'}. Hand in its start script, with a line such as "
                 f"export {needed or names[0]}=... before the line that starts this file.")
    return said


if __name__ == "__main__":
    code = main()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)  # threads that the robot's code left behind may not hold the container open
