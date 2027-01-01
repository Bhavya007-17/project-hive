"""One facts file from the findings: the shape `facts` of hive_composer.shapes.

A value that the code does not settle is never filled in: it becomes an entry of `unclear` with a question.
"""

import math
import re
from dataclasses import replace

from hive_models.clean_copy import HIDDEN

from .. import shapes
from . import params, ros_args, safety
from .intake import Intake
from .items import Broadcast, Found, Interface, LaunchNode, Stamp

DIRECTIONS = {"publisher": "publishes", "subscriber": "subscribes", "server": "serves", "client": "calls"}
# The list of fact kinds has no kind for the domain, the discovery range and the peers, so those are settings.
ENVIRONMENT = {"RMW_IMPLEMENTATION": "middleware", "ROS_SECURITY_ENABLE": "security_mode",
               "ROS_SECURITY_STRATEGY": "security_mode"}
NO_PACKAGE = "no_package"  # for a file that stands in no folder with a package.xml
OUTSIDE = re.compile(r"/(?!code/)|~|\{env|HOME\b")  # a path that starts at the disk or at a folder that only the computer knows
# What may stand before the way to a file inside of the code: the place of the launch file itself, by its own __file__ and
# with nothing else in its braces.
HERE = re.compile(r"^(\{(?=[^{}]*(?<![\w.])__file__)(?:os|pathlib|path|dirname|realpath|abspath|Path|resolve|parents?|str|__file__|[\s.()\[\]\d])+\}|/code/)?[./]*/*")
FILE_CHARS = 200_000  # the files of one question; hive_models.code_readers takes 300,000 for one package


def build(found: Found, taken: Intake, robot: str, sizes: dict[tuple[str, str], int] | None = None) -> dict:
    """`sizes` names the length of each file of the clean copy as (input, file); without it a question takes one file."""
    return _Builder(found, taken, sizes or {}).build(robot)


class _Builder:
    def __init__(self, found: Found, taken: Intake, sizes: dict):
        self.found, self.taken, self.sizes = found, taken, sizes
        self.facts, self.unclear, self.nodes, self.gaps = [], [], [], list(taken.gaps) + list(found.gaps)
        self.ids, self.conditions, self.joints = set(), {}, {}
        self.silent: set = set()  # where a call stands that a setting switches off
        self.named: set = set()  # where a name stands that a setting gives, and the words there
        self.publishers: dict = {}  # (input, file, variable): id of the topic entry

    def build(self, robot: str) -> dict:
        self._joints()
        self._links()
        for one in self.found.interfaces:
            ident = self._interface(one)
            if ident and one.holder:
                self.publishers[one.source["input"], one.source["file"], one.holder] = ident
        self._stamps()
        self._sensors()
        self._settings()
        self._environment()
        self._actuators()
        self._launch_args()
        self._messages()
        for node in self.found.launch:
            self._launch(node)
        self._unsettled()
        self.gaps += safety.gaps(self.facts, self.nodes)
        self.gaps = _each_its_own_id(self.gaps)
        inputs = [one.record() | ({"repository": one.repository} if one.repository else {}) for one in self.taken.taken]
        return shapes.check("facts", {"robot": robot, "inputs": inputs, "packages": self._packages(), "facts": self.facts,
                                      "launch_nodes": self.nodes, "unclear": self.unclear, "gaps": self.gaps})

    # Entries.

    def _new_id(self, name: str, kind: str) -> str:
        ident = shapes.fact_id(name, kind, self.ids)
        self.ids.add(ident)
        return ident

    def _fact(self, label: str, kind: str, value, sources: list, package: str = "", **more) -> str:
        ident = self._new_id(label, kind)
        unit = more.pop("unit", None) or shapes.pages.entry("package:fact_kind", kind).get("unit")
        entry = {"id": ident, "kind": kind, "value": value, "status": more.pop("status", "confirmed"), "sources": sources}
        entry |= {"package": package} if package else {}
        entry |= {"unit": unit} if unit else {}
        self.facts.append(entry | {key: given for key, given in more.items() if given not in (None, "", [])})
        return ident

    def _ask(self, label: str, kind: str, type_: str, why: str, question: str, source: dict, package: str, **more) -> str:
        ident = self._new_id(label, kind)
        entry = {"id": ident, "package": package or NO_PACKAGE, "type": type_, "files": self._files(source, package),
                 "question": question, "why": why, "source": source}
        self.unclear.append(entry | {key: given for key, given in more.items() if given not in (None, "", [])})
        return ident

    def _files(self, source: dict, package: str) -> list[str]:
        """The file of the question, then the launch and parameter files of its package while they fit."""
        files = [source["file"]]
        total = self.sizes.get((source["input"], source["file"]), 0)
        extra = sorted({one.source["file"] for one in self.found.launch if one.source["input"] == source["input"]}
                       | {where["file"] for _, _, owner, where, _ in self.found.settings
                          if where["input"] == source["input"] and owner == package})
        for name in extra:
            size = self.sizes.get((source["input"], name))
            if name not in files and size is not None and total + size <= FILE_CHARS:
                files.append(name)
                total += size
        return files

    def _condition(self, text: str, source: dict, package: str) -> str:
        """One unclear entry for each condition, however many things hang on it."""
        key = (package, text)
        if key not in self.conditions:
            self.conditions[key] = self._ask(f"if_{text}", "parameter", "yes_no", "condition",
                                             f"Does the condition `{text}` hold when nobody changes a setting?",
                                             source, package, name=text)
        return self.conditions[key]

    # Interfaces of the code.

    def _stamps(self) -> None:
        """A frame or an encoding belongs to the topic whose publisher sends the message."""
        for one in self.found.stamps:
            topic = self.publishers.get((one.source["input"], one.source["file"], one.holder))
            if not topic or one.value and self._blank(one.value, one.kind, one.source):
                continue
            sent = self._broadcast(one) if one.kind == "frame" else None
            parent = {"parent": sent.parent} if sent else {}  # only then does the robot itself give the frame its place
            if one.value:
                self._fact(f"{topic.rpartition('.')[0]}_{one.kind}", one.kind, one.value,
                           [one.source, *([sent.source] if sent else [])], one.package, of=topic, **parent)
            else:
                self._ask(f"{topic.rpartition('.')[0]}_{one.kind}", one.kind, "text", "variable",
                          f"Which {one.kind} does the code write as `{one.written}` when nobody changes a setting?",
                          one.source, one.package, of=topic, **parent)

    def _broadcast(self, stamp: Stamp) -> Broadcast | None:
        """The call of the same file that broadcasts this frame: by its name, or for a member by the same words.

        Another file may belong to another program, such as a simulator, that runs without this one."""
        member = re.fullmatch(r"(self\.|this->)\w+|\w+_", stamp.written)
        return next((one for one in self.found.broadcasts
                     if (one.source["input"], one.source["file"]) == (stamp.source["input"], stamp.source["file"])
                     and (one.child == stamp.value if stamp.value else member and one.written == stamp.written)), None)

    def _sensors(self) -> None:
        for one in self.found.sensors:
            self._fact(one.name, "sensor", one.name, [one.source], one.package, name=one.type, parent=one.link)
            if not one.encoding:
                continue
            topic = next((fact["id"] for fact in self.facts if fact["kind"] == "topic"
                          and one.topic and fact["value"].strip("/") == one.topic.strip("/")), "")
            if topic:  # an encoding says something about a topic only
                self._fact(f"{one.name}_encoding", "encoding", one.encoding[0], [one.encoding[1]], one.package, of=topic,
                           status="unconfirmed", hint="Only the sensor tag of the body file says it, and that is for a simulator.")
            else:
                self.gaps.append(_gap(f"format{len(self.gaps) + 1}", one.encoding[1],
                                      f"The body file gives the sensor {one.name} the format {one.encoding[0]}, and no "
                                      "topic of the code is that sensor's."))

    def _interface(self, one: Interface) -> str:
        """The id of the entry it made, or ""."""
        condition, said = self._decided(one)
        if condition is None:  # like code in `#if 0`: nothing of it is there
            self.silent.add(_place(one.source))
            return ""
        hangs = [self._condition(condition, one.source, one.package)] if condition else []
        if one.channel == "parameter":
            self._parameter(one, hangs)
            return ""
        if one.named_by:
            one = self._named(one)
        direction = DIRECTIONS[one.direction]
        type_ = one.type if re.fullmatch(shapes.ROS_TYPE, one.type) else ""  # a bare `T` or `Twist` is no type
        if one.name and not type_:
            self.gaps.append(_gap(f"no_type{len(self.gaps) + 1}", one.source,
                                  f"The message type of the {one.channel} {one.name} is not in the code."))
        elif one.name and not re.fullmatch(shapes.ROS_NAME, one.name):
            self.gaps.append(_gap(f"bad_name{len(self.gaps) + 1}", one.source,
                                  f"ROS takes no {one.channel} with the name {one.name!r}, which the code writes here."))
        elif one.name:
            ident = self._fact(one.name, one.channel, one.name, [one.source, *one.also, *said], one.package,
                               message_type=type_, direction=direction, hangs_on=hangs)
            if one.qos:
                self._fact(f"{ident.rpartition('.')[0]}_qos", "qos", one.qos, [one.source], one.package, of=ident,
                           hangs_on=hangs)
            return ident
        else:
            question = (f"Which name does the {one.channel} have that the code writes as `{one.written}`, when nobody "
                        "changes a setting?")
            return self._ask(one.written, one.channel, "text", "variable", question, one.source, one.package,
                      message_type=type_, direction=direction, hangs_on=hangs)
        return ""

    def _named(self, one: Interface) -> Interface:
        """With the name that its setting gives, when everything that is said about the setting agrees."""
        values = self._values(one.named_by, one)
        names = {value if isinstance(value, str) else "" for value, _ in values}
        if len(names) > 1 or not re.fullmatch(shapes.ROS_NAME, min(names)):
            return one
        said = [source for _, source in values]
        self.named.add((_place(one.source), one.written))
        return replace(one, name=min(names), also=(*one.also, *(source for at, source in enumerate(said) if source not in said[:at])))

    def _decided(self, one: Interface) -> tuple[str | None, list]:
        """The condition that is still open, or "", with the lines that settled the others. None: a setting keeps it from running."""
        said, open_ = [], []
        for switch in one.switches:
            values = self._values(switch.setting, one)
            if {type(value) for value, _ in values} != {bool} or len({value for value, _ in values}) > 1:
                open_.append(switch.condition)
            elif values[0][0] != switch.wanted:
                return None, []
            else:
                said += [source for _, source in values if source not in said]
        return ([*open_, one.condition][0], [] if open_ else said)

    def _values(self, setting: str, user: Interface) -> list[tuple]:
        """Everything that is said about a setting of the node that this code belongs to: (value, source), the default first.

        None as the value: it gets one that nobody can read."""
        declared = [one for one in self.found.interfaces if one.channel == "parameter" and one.name == setting
                    and (one.package, one.source["input"]) == (user.package, user.source["input"])]
        users = {user.package, "", *(one.name for one in self.found.packages for name, tag, _ in one.dependencies
                                     if name == user.package and tag not in ("test_depend", "buildtool_depend"))}  # a program there may hold this class
        started = [one for one in self.found.launch if one.what != "include" and one.package in users]
        given = [(one, ros_args.node(one.arguments)) for one in (
            *started, *(one for one in self.found.commands if one.package in (user.package, "")))]
        names = {one.node for one in declared} | {one.name for one in started if one.name} | {
            word for _, line in given for what, word, _ in line.moves if what == "name"}
        known = "" not in names and not any("{" in one for one in names)
        values = [(one.default, place) for one in declared for place in (one.source, *one.also)] or [(None, user.source)]
        for name, value, _, source, node in self.found.settings:
            short = node.rpartition("/")[2]
            if (name == setting or HIDDEN in name) and (not known or "*" in short or short in ("", *names)):
                values.append((None if HIDDEN in f"{name}{value}" else value, source))
        for node, line in given:
            said = [(name, value if name is None or ros_args.UNREAD in value else params.word(value), node.source)
                    for name, value in line.settings]
            for name, value, source in (*node.parameters, *said):
                unread = name is None and self._not_here(value or "")
                if name == setting or unread:
                    values.append((None if unread else value, source))
            if line.unread:
                values.append((None, node.source))
        if {setting, ""} & set(self.found.for_all) or {setting.rpartition(".")[2], HIDDEN} & self.found.lost:
            values.append((None, user.source))
        return values

    def _has_settings(self, path: str) -> bool:
        """Whether settings were read from this file: config/a.yaml, <package>/config/a.yaml or /…/share/<package>/config/a.yaml."""
        path = path.rpartition("/share/")[2]
        first, _, rest = path.partition("/")
        return any(f"/{where['file']}".endswith((f"/{path}", f"/{rest}") if first == package else f"/{path}")
                   for _, _, package, where, _ in self.found.settings)

    def _not_here(self, path: str) -> bool:
        """Whether a launch file or a command gives a parameter file that is none of those that were read. A path from outside
        of the code is one of them only when it ends with the package and the whole way to the file inside of it, and one with an
        unknown folder in front may be any file."""
        outside = "/share/" not in path and OUTSIDE.match(path)
        path = HERE.sub("/", path.rpartition("/share/")[2].replace("//", "/"))
        folders = {(one.input, one.name): one.folder for one in self.found.packages}
        for package, input_id, file in {(package, where["input"], where["file"]) for _, _, package, where, _ in self.found.settings}:
            folder = folders.get((input_id, package), "")
            inside = file.removeprefix(f"{folder}/")
            if path != "/" and any(one.endswith(path) for one in (f"/{package}/{inside}", f"/{input_id}/{file}") if not outside):
                return False
            if outside and "/" in inside and path.endswith((f"/{package}/{inside}", f"/{folder.rpartition('/')[2] or package}/{inside}")):
                return False
        return True

    def _blank(self, name: str, what: str, source: dict) -> bool:
        """A name of nothing but spaces is no name: it is said as a gap, and no entry is made of it."""
        if str(name).strip():
            return False
        self.gaps.append(_gap(f"blank_name{len(self.gaps) + 1}", source, f"The name of the {what} here is empty."))
        return True

    def _parameter(self, one: Interface, hangs: list) -> None:
        if one.name and self._blank(one.name, "setting", one.source):
            return
        if not one.name:
            self._ask(one.written, "parameter", "text", "built_name",
                      f"Which name does the parameter have that the code writes as `{one.written}`?", one.source,
                      one.package, name=one.written, hangs_on=hangs)
        elif _allowed(one.default):
            self._fact(one.name, "parameter", one.default, [one.source, *one.also], one.package, name=one.name, node=one.node,
                       hangs_on=hangs)
        else:
            self._ask(one.name, "parameter", "text", "no_value",
                      f"Which value does the setting {one.name} have when nobody changes it?", one.source, one.package,
                      name=one.name, hangs_on=hangs)

    # Parameter files, body and launch files.

    def _settings(self) -> None:
        for name, value, package, source, node in self.found.settings:
            if _allowed(value) and HIDDEN not in f"{name}{value}" and not self._blank(name, "setting", source):
                short = node.rpartition("/")[2]
                self._fact(name, "parameter", value, [source], package, name=name, node=short,
                           node_path=node if node.strip("/") != short else "", hint=self.found.hints.get(name))

    def _environment(self) -> None:
        for name, value, package, source in self.found.environment:
            self._fact(name, ENVIRONMENT.get(name, "parameter"), int(value) if value.isdigit() else value, [source], package,
                       name=name)

    def _messages(self) -> None:
        for value, source in self.found.firmware:
            self._fact("px4.firmware_version", "firmware_version", value, [source])
        for one in self.found.messages:
            hangs = [self._condition(one.condition, one.source, one.package)] if one.condition else []
            self._fact(one.name, "mavlink_message", one.name, [one.source], one.package, direction=one.direction,
                       name=one.command, hangs_on=hangs)

    def _links(self) -> None:
        for name, source in self.found.links:
            if self._blank(name, "link", source):
                continue
            self._fact(name, "link", name, [source], self._package_of(source),
                       hangs_on=self._placeholder(name, source, "link") + self._guarded("link", name, source))

    def _joints(self) -> None:
        for joint in self.found.joints:
            if self._blank(joint.name, "joint", joint.source):
                continue
            package = self._package_of(joint.source)
            hangs = self._placeholder(joint.name, joint.source, "joint") + self._guarded("joint", joint.name, joint.source)
            ident = self._fact(joint.name, "joint", joint.name, [joint.source], package, joint_type=joint.type,
                               parent=joint.parent, child=joint.child, axis=list(joint.axis), hangs_on=hangs)
            self.joints.setdefault((joint.source["input"], joint.source["file"], joint.name), ident)
            if joint.limit_source:
                self._limits(joint, ident, package, hangs)

    def _limits(self, joint, ident: str, package: str, hangs: list) -> None:
        sliding = joint.type == "prismatic"
        limits = {key: _number(value) for key, value in joint.limits.items()}
        limits = {key: None if key in ("velocity", "effort") and value is not None and value < 0 else value
                  for key, value in limits.items()}
        if None not in (limits.get("lower"), limits.get("upper")) and limits["lower"] > limits["upper"]:
            limits |= {"lower": None, "upper": None}
        where = [joint.limit_source]
        for key, kind in (("velocity", "velocity_limit"), ("effort", "effort_limit")):
            if limits.get(key) is not None:
                self._fact(joint.name, kind, limits[key], where, package, of=ident, hangs_on=hangs,
                           unit=shapes.SLIDING[kind] if sliding else None)
        if joint.type in ("revolute", "prismatic") and None not in (limits.get("lower"), limits.get("upper")):
            self._fact(joint.name, "position_limit", [limits["lower"], limits["upper"]], where, package, of=ident,
                       hangs_on=hangs, unit="m" if sliding else None)
        if unread := sorted(key for key, value in limits.items() if value is None):
            self.gaps.append(_gap(f"no_number{len(self.gaps) + 1}", joint.limit_source,
                                  f"The limits {', '.join(unread)} of the joint {joint.name} are no plain numbers."))

    def _guarded(self, what: str, name: str, source: dict) -> list:
        text = self.found.guarded.get((source["input"], source["file"], what, name))
        return [self._condition(text, source, self._package_of(source))] if text else []

    def _placeholder(self, name: str, source: dict, kind: str) -> list:
        if "${" not in name and "$(" not in name:
            return []
        return [self._ask(f"name_{name}", kind if kind == "joint" else "link", "text", "prefix",
                          f"Which full name has the {kind} written as `{name}` on the real robot?", source,
                          self._package_of(source), name=name, joint_type="unknown" if kind == "joint" else None)]

    def _actuators(self) -> None:
        for one in self.found.actuators:
            of = next((ident for (input_id, _, name), ident in self.joints.items()
                       if input_id == one.source["input"] and name == one.joint), None)
            if of:
                self._fact(one.joint, "actuator", one.joint, [one.source], one.package, of=of,
                           commands=list(one.commands), states=list(one.states), hardware=list(one.hardware))
            else:
                self.gaps.append(_gap(f"no_joint{len(self.gaps) + 1}", one.source,
                                      f"ros2_control commands the joint {one.joint}, which no body file has."))

    def _launch_args(self) -> None:
        for name, default, package, source in self.found.launch_args:
            if default is None or HIDDEN in str(default):
                self._ask(f"arg_{name}", "parameter", "text", "launch_argument",
                          f"Which value does the launch argument {name} have when nobody changes it?", source, package,
                          name=name)

    def _without_hidden(self, node: LaunchNode) -> LaunchNode:
        """A word in which the secret filter hid something stands in braces, as every word that nobody can read."""
        def shown(word: str) -> str:
            return word.replace(HIDDEN, "{hidden}")

        read = replace(node, package="" if HIDDEN in node.package else node.package,
                       executable="" if HIDDEN in node.executable else node.executable, name=shown(node.name),
                       namespace=shown(node.namespace), file=shown(node.file), arguments=tuple(map(shown, node.arguments)),
                       remaps=tuple((shown(old), shown(new), *rest) for old, new, *rest in node.remaps),
                       parameters=tuple((name and shown(str(name)), None if HIDDEN in str(value) else value, where)
                                        for name, value, where in node.parameters))
        if read != node:
            self.gaps.append(_gap(f"hidden{len(self.gaps) + 1}", node.source,
                                  "The secret filter hid a word of what is started here, so that word counts as not read."))
        return read

    def _with_arguments(self, node: LaunchNode) -> LaunchNode:
        """A node with the names and settings that its command line gives it, beside those of the launch file."""
        given = ros_args.node(node.arguments)
        unread = [*given.unread, *ros_args.controllers(node.arguments).unread]
        moved, open_ = ros_args.moved(given.moves, node.name, "")
        where = node.source
        remaps = [(old, new, where, only) for old, new, only in given.renames]
        if given.unread or open_:  # after a name that nobody can read, any name may be another one
            remaps.insert(0, ("{ros_arguments}", "{ros_arguments}", where))  # ROS takes the first rule that fits
        if unread:
            self.gaps.append(_gap(f"ros_args{len(self.gaps) + 1}", where,
                                  f"The arguments of a node hold words that cannot be read: {' '.join(unread)}"))
        if ros_args.controllers(node.arguments).settings:
            self.gaps.append(_gap(f"ros_args{len(self.gaps) + 1}", where,
                                  "A spawner gives its controllers settings on its command line, and they are not read."))
        for file in ros_args.controller_files(node.arguments) if node.package == "controller_manager" else ():
            if ros_args.UNREAD not in file and not self._has_settings(file):
                self.gaps.append(_gap(f"ros_args{len(self.gaps) + 1}", where,
                                      f"A spawner gives its controllers the settings in {file}, and none were read from a file of that name."))
        parameters = [(name, value if name is None else None if ros_args.UNREAD in value else params.word(value), where)
                      for name, value in given.settings]
        # the command line stands before the renames of the launch file, and its settings before those that count more
        return replace(node, remaps=(*remaps, *node.remaps), parameters=(*parameters, *node.parameters),
                       namespace=moved.get("namespace", node.namespace), name=moved.get("name", node.name))

    def _launch(self, node: LaunchNode) -> None:
        node = self._with_arguments(self._without_hidden(node))
        hangs, settings = [], []
        if node.condition:
            hangs.append(self._condition(node.condition, node.source, self._package_of(node.source)))
        if node.unstarted:
            hangs.append(self._ask(f"started_{node.name or node.executable or node.what}", "parameter", "yes_no", "other",
                                   "Is this started once, as it is read here? The launch file does not visibly show it.",
                                   node.source, self._package_of(node.source), name=node.name or node.executable))
        for name, value, source in node.parameters:
            if name is None:  # a parameter file
                settings.append(({"file": value} if value else {}) | {"source": source})
            elif self._blank(name, "setting", source):
                continue
            elif _allowed(value):
                settings.append({"name": str(name), "value": value, "source": source})
            else:
                settings.append({"name": str(name), "source": source})  # the node starts anyway: it hangs on nothing
                self._ask(str(name), "parameter", "text", "launch_argument",
                          f"Which value does the launch file give the setting {name} when nobody changes an argument?",
                          source, self._package_of(source), name=str(name))
        if node.group:
            package = self._package_of(node.source)
            if (package, node.group) not in self.conditions:
                self.conditions[package, node.group] = self._ask(
                    f"group_{node.group}", "parameter", "text", "other",
                    f"Which namespace or rename does the launch group `{node.group}` give what stands in it?",
                    node.source, package, name=node.group)
            hangs.append(self.conditions[package, node.group])
        if node.what != "include" and (not node.package or not node.executable):
            hangs.append(self._ask(f"node_{node.name or node.executable or 'unnamed'}", "parameter", "text", "built_name",
                                   "Which program does this launch entry start?", node.source,
                                   self._package_of(node.source), name="program"))
        ending = node.file.rsplit("/", 1)[-1].split(".")[0]
        label = ".".join(shapes.fact_id(word, "x").removesuffix(".x") for word in (
            node.launch_file.rsplit("/", 1)[-1].split(".")[0],
            ("" if "{" in node.name else node.name) or node.executable or ending or "node"))
        ident, number = label, 1
        while ident in self.ids:
            number += 1
            ident = f"{label}_{number}"
        self.ids.add(ident)
        entry = {"id": ident, "what": node.what, "source": node.source, "settings": settings,
                 "renames": [{"from": old, "to": new, "source": where} | ({"node": only[0]} if any(only) else {})
                             for old, new, where, *only in node.remaps
                             if not (self._blank(old, "renaming", where) or self._blank(new, "renaming", where))]}
        words = {"package": node.package, "program": node.executable, "name": node.name, "namespace": node.namespace,
                 "file": node.file,
                 "arguments": [one for one in node.arguments if not self._blank(one, "argument", node.source)]}
        entry |= {key: value for key, value in words.items() if value}
        self.nodes.append(entry | ({"hangs_on": hangs} if hangs else {}))

    def _unsettled(self) -> None:
        """Everything that a parser could not settle and that no entry above stands for."""
        asked = {_place(one["source"]) for one in self.unclear if "lines" in one["source"]}
        for one in self.found.unclear:
            if _place(one.source) not in asked | self.silent and (_place(one.source), one.what) not in self.named:
                self._ask(one.what, "parameter", "text", "other", f"What is `{one.what}`? {one.why}", one.source,
                          one.package, name=one.what)

    def _packages(self) -> list:
        listed = []
        for one in self.found.packages:
            programs = [{"name": name, "files": list(files), "source": source}
                        for owner, name, files, source in self.found.programs
                        if owner == one.name and source["input"] == one.input]
            entry = {"name": one.name, "version": one.version or "unknown", "source": one.source, "programs": programs,
                     "depends": [{"name": name, "tag": tag, "source": source} for name, tag, source in one.dependencies]}
            listed.append(entry | ({"license": one.license} if one.license else {}))
        return listed

    def _package_of(self, source: dict) -> str:
        folders = {(one.input, one.folder): one.name for one in self.found.packages}
        parts = source["file"].split("/")[:-1]
        for end in range(len(parts), -1, -1):
            if name := folders.get((source["input"], "/".join(parts[:end]))):
                return name
        return ""


def _place(source: dict) -> tuple[str, str, str]:
    return source["input"], source["file"], str(source.get("lines"))


def _each_its_own_id(gaps: list) -> list:
    """Many ids are made of a line or of a count, and two files can give the same. A page with one id twice is refused."""
    seen, result = set(), []
    for gap in gaps:
        ident, number = gap["id"], 1
        while ident in seen:
            number += 1
            ident = f"{gap['id']}_{number}"
        seen.add(ident)
        result.append(gap | {"id": ident})
    return result


def _allowed(value) -> bool:
    """What the facts file takes as a value: a number, a word, yes or no, or a list of words, numbers and number lists."""
    if isinstance(value, (bool, str)):
        return True
    if isinstance(value, (int, float)):
        return _is_number(value)
    if isinstance(value, list):
        return all(isinstance(one, str) or _is_number(one) or isinstance(one, list) and all(map(_is_number, one))
                   for one in value)
    return False


def _is_number(value) -> bool:
    """A finite float, or an integer that fits the 64 bits ROS gives it. A larger one is no number here."""
    if isinstance(value, float):
        return math.isfinite(value)
    return isinstance(value, int) and not isinstance(value, bool) and -2**63 <= value < 2**63


def _number(text: str) -> float | None:
    if not re.fullmatch(r"\s*-?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?\s*", text):
        return None
    value = float(text)
    return value if math.isfinite(value) else None


def _gap(ident: str, source: dict, text: str) -> dict:
    return {"id": ident, "kind": "unreadable_source", "about": source["file"], "text": text[:300], "blocks": "nothing",
            "closed_by": "person", "source": source}
