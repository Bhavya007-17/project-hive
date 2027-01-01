"""What the launch files make of the code: the names of its topics and the values of its settings once it runs.

Only what the launch files settle. A node behind an unsettled condition, or a program that nobody can name, gives no
answer, and the caller makes a gap of it.
"""

import re
from dataclasses import dataclass, field

from ..read import ros_args

PROGRAMS = ("node", "component")  # an include starts nothing by itself
SETUP = "setup"  # what a node hangs on while nobody has picked one of several launch files
UNREAD = "{"  # a word of a launch file that nobody can read stands there as {word}
USUAL = "controller_manager"  # the manager, when nobody gives it another name
NOT_ACTIVE = {"--inactive", "--load-only", "--stopped"}  # options of the spawner of controller_manager
ALONE = {"--activate-as-group", "--switch-asap", "--no-switch-asap", "-u", "--unload-on-kill",
         "--unload-on-configure-failure", "--no-unload-on-configure-failure"}  # its options without a value

# The settings of a controller that name the joints it moves.
JOINT_NAMES = re.compile(r"(.*[._])?(joints?|joint_names?|wheels?_names?|(left|right)_wheel_names|.*_joint_names?)")


@dataclass(frozen=True)
class Outcome:
    """One possible name or value at run time, with the facts and sources that make it."""

    value: object
    sources: tuple[dict, ...]
    facts: tuple[str, ...] = ()
    hangs_on: tuple[str, ...] = field(default=())


def started(facts: dict) -> list[dict]:
    """The launch nodes that count. Of a picked setup every launch file starts, one that the sandbox walked and one that it
    could not walk.

    Without a pick, several launch files that nobody includes are several setups, and each node hangs on the choice.
    A node in an included file hangs on what the include hangs on."""
    nodes = [node for node in facts["launch_nodes"] if node["what"] in PROGRAMS]
    ways = _ways(facts)
    settled = "picked" in facts or len(_tops(ways)) == 1
    needs = _conditions(ways) if settled else dict.fromkeys(ways, [SETUP])
    return [_hanging(node, needs[_place(node["source"])]) for node in nodes]


def _hanging(node: dict, needs: list[str]) -> dict:
    return node | {"hangs_on": list(dict.fromkeys([*node.get("hangs_on", []), *needs]))} if needs else node


def setups(facts: dict) -> list[str]:
    """The launch files that no other launch file includes. Files that only include each other can each be the start."""
    return sorted({file for _, file in _tops(_ways(facts))})


def _tops(ways: dict) -> list[tuple[str, str]]:
    tops = [place for place, includes in ways.items() if not includes]
    reached = _spread(ways, set(tops), lambda hangs_on: True)
    return tops + [place for place in ways if place not in reached]


def _spread(ways: dict, reached: set, counts) -> set:
    """These files and all that they lead to, over the includes that count."""
    while more := {place for place, includes in ways.items() if place not in reached
                   and any(home in reached and counts(hangs_on) for home, hangs_on in includes)}:
        reached = reached | more
    return reached


def _ways(facts: dict) -> dict[tuple[str, str], list[tuple]]:
    """For each launch file the includes that lead to it, each as (the file it stands in, what it hangs on)."""
    ways = {_place(node["source"]): [] for node in facts["launch_nodes"]}
    includes = [node for node in facts["launch_nodes"] if node["what"] == "include"]
    files = _files(facts) if includes else set()
    for node in includes:
        for place in _meant(facts, node, ways, files):
            ways[place].append((_place(node["source"]), node.get("hangs_on", [])))
    return ways


def _conditions(ways: dict) -> dict[tuple[str, str], list[str]]:
    """What the start of each launch file hangs on. Nothing, when one way of sure includes leads to it."""
    sure = _spread(ways, {place for place, includes in ways.items() if not includes}, lambda hangs_on: not hangs_on)
    needs, before = {place: set() for place in ways}, None
    while needs != before:  # the sets only grow, so this ends in a circle of includes too
        before = needs
        needs = {place: set() if place in sure else set().union(*(before[home] | set(hangs_on) for home, hangs_on in includes))
                 for place, includes in ways.items()}
    return {place: sorted(one) for place, one in needs.items()}


def nodes_of(facts: dict, fact: dict) -> list[dict] | None:
    """The launch nodes that run the program this fact stands in. None when it is not known which program that is."""
    nodes = [node for node in started(facts) if node.get("package") == fact.get("package")]
    if not nodes:
        return []
    own = programs_of(facts, fact)
    if not own:
        return None
    return [node for node in nodes if node.get("program") in own]


def names_of(facts: dict, fact: dict) -> list[Outcome] | None:
    """Every name that a topic, service or action has at run time, renames and namespace applied. None: not known."""
    nodes = nodes_of(facts, fact)
    if nodes is None:
        return None
    if not nodes:
        return [Outcome(fact["value"], tuple(fact["sources"]), (fact["id"],), tuple(fact.get("hangs_on", ())))]
    return [_named(node, fact) for node in nodes]


def _named(node: dict, fact: dict) -> Outcome:
    name, renames = renamed(fact["value"], node)
    hangs_on = (*fact.get("hangs_on", ()), *node.get("hangs_on", ()))
    return Outcome(name, (*fact["sources"], *renames), (fact["id"],), hangs_on)


def renamed(name: str, node: dict) -> tuple[str, list[dict]]:
    """The full name of a topic of this node, and the source of the rename that made it.

    After a rename that nobody can read, any name may be a different one: it comes back in braces. So it does when the
    rename is for one node only and nobody knows whether this is the one."""
    full, own = full_name(name, node), node.get("name", UNREAD)
    for rename in node["renames"]:
        only = rename.get("node", own)
        if only != own and UNREAD not in only + own:
            continue  # it is for another node of the same program
        if UNREAD in rename["from"]:
            return f"{{{full}}}", [rename["source"]]
        if full_name(rename["from"], node) == full:
            return full_name(rename["to"], node) if only == own else f"{{{full}}}", [rename["source"]]
    return full, []


def sure_name(facts: dict, fact: dict) -> str | None:
    """The one name that it has wherever it runs. None: no program that surely starts has it, or it is not settled."""
    return one_name(names_of(facts, fact)) if nodes_of(facts, fact) else None


def one_name(names: list[Outcome] | None) -> str | None:
    found = {one.value for one in names or []}
    sure = len(found) == 1 and UNREAD not in min(found) and not min(found).startswith("~")
    return min(found) if sure and not all(one.hangs_on for one in names) else None


def set_for(facts: dict, parameter: dict, node: dict) -> bool:
    """Whether this parameter is one of the program that the launch node runs, and not of another one in its package.

    It stands in the code of that program, or in a parameter file that a launch file gives to it."""
    if parameter["sources"][0]["kind"] == "code_line":
        return node.get("package") == parameter.get("package") and node.get("program") in programs_of(facts, parameter)
    own = _own_name(node, _declared(facts, parameter["name"], node))
    return any(_gives(facts, node, setting, parameter, own) for setting in node["settings"])


def holders(facts: dict, name: str, like: dict) -> set[str]:
    """The launch nodes whose program takes, or sends, what has this name at run time, just as `like` does.

    A place in a program that nobody can name stands for itself: that program may run too."""
    found = set()
    for fact in facts["facts"]:
        if fact["kind"] != like["kind"] or fact.get("direction") != like.get("direction"):
            continue
        nodes = nodes_of(facts, fact)
        if nodes is None and name.endswith("/" + fact["value"].strip("~/")):
            found.add(fact["id"])
        found |= {node["id"] for node in nodes or [] if renamed(fact["value"], node)[0] == name}
    return found


def programs_of(facts: dict, fact: dict) -> set[str]:
    """The programs of its package that are made from the file in which this fact stands."""
    files = {source.get("file") for source in fact["sources"]}
    return {one["name"] for package in facts["packages"] if package["name"] == fact.get("package")
            for one in package["programs"] if files & set(one["files"])}


def loading(facts: dict, source: dict, maybe: bool = False) -> list[dict]:
    """The launch nodes that load the parameter file of this source, as a setting or as the file that a spawner is given
    for its controllers. With `maybe`, also those that nobody knows to start."""
    return [node for node in started(facts) if (maybe or "hangs_on" not in node)
            and any(_loads(facts, given, source) for given in (*node["settings"], *_handed_on(node)))]


def _handed_on(node: dict) -> list[dict]:
    """The parameter files that a spawner is given for its controllers. Any other program only gets a word."""
    return [node | {"file": word} for word in ros_args.controller_files(node.get("arguments", []))] if _is_spawner(node) else []


def _is_spawner(node: dict) -> bool:
    return node.get("package") == "controller_manager" and node.get("program", "").startswith("spawner")


def controller_of(entry: dict) -> str:
    """The controller whose type this parameter is: <controller>.type of the manager, or type in its own section."""
    return entry["node"] if entry["name"] == "type" else entry["name"].removesuffix(".type")


def hands_type_on(facts: dict, entry: dict) -> bool:
    """Whether the manager learns the type of this controller from the file that is loaded. It never looks into the section
    of a controller: the spawner of that controller does, when it is given the file (spawner.py, jazzy)."""
    return entry["name"] != "type" or bool(_handing_on(facts, entry))


def own_types(facts: dict, controller: str) -> list[dict]:
    """The types that the spawner of this controller finds in its own sections or in the one for all nodes. It writes them
    over the one of the manager."""
    def for_all(entry) -> bool:
        return entry.get("node") == "**" and any(_is_spawner(node) and _spawns(node.get("arguments", []), controller) is not False
                                           for node in loading(facts, entry["sources"][0]))
    return [one for one in facts["facts"] if one["kind"] == "parameter" and one["name"] == "type"
            and (for_all(one) or one.get("node") == controller and _handing_on(facts, one))]


def unread_files(facts: dict, controller: str) -> list[str]:
    """The files that a spawner is given for this controller and that nobody read. One may give it another type."""
    return [given["file"] for node in started(facts) if _spawns(node.get("arguments", []), controller) is not False
            for given in _handed_on(node) if not _is_known(facts, given)]


def _handing_on(facts: dict, entry: dict) -> list[dict]:
    """The spawners that find this type in the section of their controller, each in the namespace that it works in.

    The key has to name that namespace (spawner.py and controller_manager_services.py, jazzy), and the controller itself has
    to find its settings under the same key."""
    found = []
    for node in loading(facts, entry["sources"][0]):
        words = node.get("arguments", [])
        if _is_spawner(node) and _spawns(words, entry["node"]) is not False:
            node = _placed(node)
            if all(_finds(entry, space) for space in (node["namespace"], _manager_of(node).rpartition("/")[0])):
                found.append(node)
    return found


def _finds(entry: dict, space: str) -> bool:
    name, space = entry["node"], space.strip("/")
    key = entry.get("node_path") or name
    return key in ((f"/{space}/{name}", f"/**/{name}", f"/**/{space}/{name}") if space else (name, f"/{name}", f"/**/{name}"))


def _placed(spawner: dict) -> dict:
    """The spawner in the namespace that it works in."""
    return spawner | {"namespace": ros_args.namespace(spawner.get("arguments", [])) or spawner.get("namespace", "")}


def _manager_of(spawner: dict) -> str:
    """The full name of the manager that a spawner asks."""
    return full_name(ros_args.manager(spawner.get("arguments", [])) or USUAL, spawner)


def managers(facts: dict, entry: dict) -> list[dict]:
    """The nodes in whose namespace this controller runs: the manager. When no launch file starts one, its spawner, as long
    as that does not speak of a manager somewhere else."""
    nodes = loading(facts, entry["sources"][0])
    found = [node for node in nodes if not _is_spawner(node)]
    spawners = [_placed(node) for node in nodes if _is_spawner(node)]
    if entry["name"] == "type":
        spawners = _handing_on(facts, entry)
        found = [node for node in started(facts) if node.get("package") == "controller_manager"
                 and node.get("program") == "ros2_control_node" and "hangs_on" not in node] or found
        asked = {_manager_of(node) for node in spawners}
        found, there = [node for node in found if full_name(node.get("name", USUAL), node) in asked], bool(found)
        if there:
            return found
    return found or [node for node in spawners if _manager_of(node) == full_name(USUAL, node)]


def joints_named(facts: dict, controller: str) -> list[str]:
    """The joints that the settings of this controller name, in their order, out of the files that are loaded."""
    named = [one for one in facts["facts"] if one["kind"] == "parameter" and one.get("node") == controller
             and JOINT_NAMES.fullmatch(one["name"])]
    files = {_place(one["sources"][0]): one["sources"][0] for one in named}
    loaded = {place for place, source in files.items() if loading(facts, source)}  # each once: this looks at all facts
    found = [word for one in named if _place(one["sources"][0]) in loaded
             for word in (one["value"] if isinstance(one["value"], list) else [one["value"]]) if isinstance(word, str)]
    return list(dict.fromkeys(found))


def joints_of(facts: dict, match: dict) -> list[str]:
    """The joints that a match moves. None are known when it is no controller of ros2_control."""
    entries = [one for one in facts["facts"] if one["id"] in match["interface"] and one["kind"] == "parameter"]
    return list(dict.fromkeys(joint for one in entries for joint in joints_named(facts, controller_of(one))))


def spawned(facts: dict, controller: str, maybe: bool = False, asked: list[dict] | None = None) -> bool | None:
    """Whether a launch file starts and activates this controller. None: an argument that nobody can read leaves it open.
    With `maybe`, a spawner that nobody knows to start counts too. `asked` are the `managers` of this controller: a spawner
    that asks another one starts nothing there."""
    names = None if asked is None else {full_name(USUAL if _is_spawner(node) else node.get("name", USUAL), node) for node in asked}
    answers = []
    for node in started(facts):
        if _is_spawner(node) and (maybe or "hangs_on" not in node):
            answer, manager = _spawns(node.get("arguments", []), controller), _manager_of(_placed(node))
            if names is not None and manager not in names:
                answer = None if answer and UNREAD in manager else False
            answers.append(answer)
    return True if True in answers else None if None in answers else False


def controller_node(facts: dict, controller: str, manager: dict) -> dict:
    """The controller as a node: in the namespace of its manager, with the names that the command line of the manager and
    the --controller-ros-args of its spawner give it.

    As determine_controller_node_options of ros2_control (jazzy) does: the manager's rules stand before the spawner's, and
    a __ns or __node of the manager's command line is not handed on. A rule for one node means the new name (`renamed`)."""
    renames, moves, unread = [], [], []
    for node in started(facts):
        arguments = node.get("arguments", [])
        if node.get("package") == "controller_manager" and controller in arguments:
            given = ros_args.controllers(arguments)
            unread += [node["source"]] if given.unread else []
            moves += given.moves
            renames += [{"from": old, "to": new, "source": node["source"]} | ({"node": only} if only else {})
                        for old, new, only in given.renames]
    changed, open_ = ros_args.moved(moves, controller, controller)
    unread += [manager["source"]] if open_ else []
    unread = [{"from": UNREAD, "to": UNREAD, "source": source} for source in unread]
    return manager | {"name": controller, "renames": [*unread, *manager["renames"], *renames]} | changed


def _spawns(arguments: list[str], controller: str) -> bool | None:
    names, value_next = [], False
    for before, word in zip(("", *arguments), arguments):
        if before == ros_args.CONTROLLERS:
            value_next = False
        elif word.startswith("-"):
            value_next = "=" not in word and word not in NOT_ACTIVE | ALONE
        elif value_next:
            value_next = False
        else:
            names.append(word)
    if NOT_ACTIVE & set(arguments):
        return False
    if any(UNREAD in word for word in names):
        return None
    return controller in names


def full_name(name: str, node: dict) -> str:
    """ROS names: "/x" stays, "x" stands in the namespace, "~/x" under the node. An unknown node name stays "~"."""
    space = "/" + node.get("namespace", "").strip("/")
    space = space if space == "/" else space + "/"
    if name.startswith("~"):
        own = node.get("name")
        return f"{space}{own}{name[1:]}" if own else name
    return name if name.startswith("/") else space + name


def values_of(facts: dict, entries: list[dict]) -> list[Outcome] | None:
    """Every value that one setting has at run time. `entries` are its facts: the default in the code, parameter files.

    A launch file gives a node its settings in order, and the last one counts; the default counts when none sets it.
    None: the facts do not settle it, for example when only a file that no launch file names sets it.
    """
    defaults = [one for one in entries if one["sources"][0]["kind"] == "code_line"]
    written = [one for one in entries if one["sources"][0]["kind"] != "code_line"]
    held = {one["id"]: nodes_of(facts, one) for one in defaults}
    if None in held.values():
        return None
    nodes = [node for some in held.values() for node in some] if defaults else _named_in(facts, written)
    if not nodes:
        return [_outcome(one) for one in entries] if len(entries) == 1 else None
    found = [_value_at(facts, node, [one for one in defaults if node in held[one["id"]]], written)
             for at, node in enumerate(nodes) if node not in nodes[:at]]
    unused = {(one["id"],) for one in defaults} if written else set()  # a file sets it, but nobody loads that file
    return None if None in found or any(one.facts in unused for one in found) else found


def left_open(facts: dict, entries: list[dict]) -> bool:
    """Whether a program that has this setting gets it, last of all, from something that nobody can read in the code."""
    named = entries[0]["name"]
    in_code = [one for one in entries if one["sources"][0]["kind"] == "code_line"]
    packages, loading = {one.get("package") for one in in_code or entries}, [] if in_code else _named_in(facts, entries)
    for node in started(facts):
        declared = [one for one in _declared(facts, named, node) if one in entries]
        runs, own, open_now = bool(declared), _own_name(node, declared), False
        for setting in node["settings"]:
            if setting.get("name") == named and (node.get("package") in packages or node in loading):
                open_now = "value" not in setting
            elif given := [sure for one in entries if (sure := _gives(facts, node, setting, one, own)) is not False]:
                runs, open_now = True, None in given
            elif "name" not in setting and not _is_known(facts, setting):
                open_now = True
        if open_now and (runs or any(setting.get("name") == named for setting in node["settings"])):
            return True
    return False


def _named_in(facts: dict, written: list[dict]) -> list[dict]:
    files = {_place(one["sources"][0]): one["sources"][0] for one in written}.values()
    return [node for node in started(facts)
            if any(_loads(facts, setting, source) for setting in node["settings"] for source in files)]


def _value_at(facts: dict, node: dict, defaults: list[dict], written: list[dict]) -> Outcome | None:
    """`defaults` are those of the program that this node runs. None: nobody can tell which value counts in the end."""
    name, own = (defaults or written)[0]["name"], _own_name(node, defaults)
    counts = _outcome(defaults[0]) if defaults and all(one["value"] == defaults[0]["value"] for one in defaults) else None
    for setting in node["settings"]:
        if setting.get("name") == name:
            counts = Outcome(setting["value"], (setting["source"],)) if "value" in setting else None
        elif given := [(one, sure) for one in written if (sure := _gives(facts, node, setting, one, own)) is not False]:
            settled = own or all(one["value"] == given[0][0]["value"] for one, _ in given)  # else: whose section is it?
            counts = _outcome(given[-1][0]) if settled and all(sure for _, sure in given) else None
        elif "name" not in setting and not _is_known(facts, setting):
            counts = None
    hangs_on = tuple(node.get("hangs_on", ()))
    return counts and Outcome(counts.value, counts.sources, counts.facts, counts.hangs_on + hangs_on)


def _declared(facts: dict, name: str, node: dict) -> list[dict]:
    """The places in the code of this node's program that declare the setting of this name."""
    return [one for one in facts["facts"] if one["kind"] == "parameter" and one["name"] == name
            and one["sources"][0]["kind"] == "code_line" and one.get("package") == node.get("package")
            and node.get("program") in programs_of(facts, one)]


def _own_name(node: dict, declared: list[dict]) -> str:
    """The name from the launch file, or else the one that the code gives the node that has the setting. UNREAD: the code
    does not show it. "": there is no such code to read."""
    in_code = {one.get("node", UNREAD) for one in declared}
    return node.get("name") or ("" if not in_code else in_code.pop() if len(in_code) == 1 else UNREAD)


def _gives(facts: dict, node: dict, setting: dict, entry: dict, own: str) -> bool | None:
    """Whether this setting of the node is the parameter file in which the entry stands, and the entry is meant for it.
    None: it is that file, and nobody can tell for which node the entry is."""
    if entry["sources"][0]["kind"] == "code_line" or not _loads(facts, setting, entry["sources"][0]):
        return False
    return _meant_for(entry, node, own)


def _meant_for(entry: dict, node: dict, own: str) -> bool | None:
    """Whether ROS gives this entry of a parameter file to the node. None: nobody can tell.

    The key has to fit the full name of the node: is_node_name_matched in rclcpp/src/rclcpp/parameter_map.cpp, branch jazzy.
    A node without a name and without code here is taken for the one that the key names."""
    key = entry.get("node_path") or entry.get("node", "/**")
    path, _, short = key.strip("/").rpartition("/")
    name, space = own or short.replace("*", "x"), node.get("namespace", "").strip("/")
    if UNREAD not in name + space:
        fits = re.escape("/" + key.strip("/")).replace(r"/\*\*", r"(/\w+)*").replace(r"/\*", r"/\w+")
        return re.fullmatch(fits, "/".join(["", *filter(None, [space, name])])) is not None
    if "*" not in short and UNREAD not in name and name != short:
        return False
    return True if short == "**" and not path or path == "**" and short == name else None


def _loads(facts: dict, entry: dict, source: dict) -> bool:
    """Whether a setting or an include of a launch file means the file of this source."""
    return bool(_meant(facts, entry, [_place(source)]))


def _meant(facts: dict, entry: dict, places, files: set | None = None) -> list[tuple[str, str]]:
    """Those of the places that a setting or an include means. `files` are `_files`, for a caller that asks often.

    Of several files that fit, it is the one in the package of the launch file."""
    fits = _could_be(facts, entry)
    fitting = list(filter(fits, places))
    if not fitting:
        return []
    named = {file for _, file in filter(fits, files or _files(facts))}
    home = _home(facts, entry["source"].get("file", ""))
    own = {file for file in named if file.startswith(home)}
    return [place for place in fitting
            if not named - {place[1]} or place[1].startswith(home) and not own - {place[1]}]


def _could_be(facts: dict, entry: dict):
    """Fits the places that the file of this setting or include may mean. In the plain code it says config/x.yaml,
    <package>/config/x.yaml, or /…/share/<package>/config/x.yaml.

    The sandbox says exactly which file it is: <input>/<file>, or only the name of a file that launch wrote just then."""
    named, own = entry.get("file", ""), entry["source"].get("input", "")
    if own in expanded(facts) and not (named.startswith("/") and "/share/" in named):
        exact = named.removeprefix("/code/")
        return lambda place: bool(place[1]) and (exact == "/".join(place) or (own, exact) == place)
    words = named.rpartition("/share/")[2].lstrip("./")
    package, _, rest = words.partition("/")
    folders = [_folder(one) for one in facts["packages"] if one["name"] == package]
    if folders and rest:
        return lambda place: place[1] in [folder + rest for folder in folders]
    return lambda place: bool(words) and ("/" + place[1]).endswith("/" + words)


def _is_known(facts: dict, setting: dict) -> bool:
    """Whether the setting is a parameter file that stands in the facts, so that what it sets can be seen."""
    return any(_loads(facts, setting, {"input": place[0], "file": place[1]})
               for place in filter(_could_be(facts, setting), _files(facts)))


def _files(facts: dict) -> set[tuple[str, str]]:
    return {_place(source) for one in facts["facts"] for source in one["sources"] if "file" in source} | {
        _place(one["source"]) for one in (*facts["launch_nodes"], *facts["unclear"]) if "file" in one["source"]}


def _place(source: dict) -> tuple[str, str]:
    return source.get("input", ""), source.get("file", "")


def expanded(facts: dict) -> set[str]:
    """The inputs that the sandbox made."""
    return {one["id"] for one in facts["inputs"] if "recipe" in one}


def _folder(package: dict) -> str:
    return package["source"].get("file", "").rpartition("package.xml")[0]


def _home(facts: dict, file: str) -> str:
    """The folder of the package in which this file stands."""
    return max((folder for folder in map(_folder, facts["packages"]) if file.startswith(folder)), key=len, default="")


def _outcome(entry: dict) -> Outcome:
    return Outcome(entry["value"], tuple(entry["sources"]), (entry["id"],), tuple(entry.get("hangs_on", ())))
