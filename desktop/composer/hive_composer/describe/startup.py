"""What the launch files make of the code: the names of its topics and the values of its settings once it runs.

Only what the launch files settle. A node behind an unsettled condition, or a program that nobody can name, gives no
answer, and the caller makes a gap of it.
"""

from dataclasses import dataclass, field

PROGRAMS = ("node", "component")  # an include starts nothing by itself
SETUP = "setup"  # what a node hangs on while nobody has picked one of several launch files
UNREAD = "{"  # a word of a launch file that nobody can read stands there as {word}
NOT_ACTIVE = {"--inactive", "--load-only", "--stopped"}  # options of the spawner of controller_manager
ALONE = {"--activate-as-group", "--switch-asap", "--no-switch-asap", "-u", "--unload-on-kill",
         "--unload-on-configure-failure", "--no-unload-on-configure-failure"}  # its options without a value


@dataclass(frozen=True)
class Outcome:
    """One possible name or value at run time, with the facts and sources that make it."""

    value: object
    sources: tuple[dict, ...]
    facts: tuple[str, ...] = ()
    hangs_on: tuple[str, ...] = field(default=())


def started(facts: dict) -> list[dict]:
    """The launch nodes that count. Once a picked setup was expanded, only what the sandbox saw starting.

    Without that, several launch files that nobody includes are several setups, and each node hangs on the choice."""
    expanded = {one["id"] for one in facts["inputs"] if "recipe" in one}
    nodes = [node for node in facts["launch_nodes"] if node["what"] in PROGRAMS]
    if seen := [node for node in nodes if node["source"]["input"] in expanded]:
        return seen
    if len(setups(facts)) < 2:
        return nodes
    return [node | {"hangs_on": list(dict.fromkeys([*node.get("hangs_on", []), SETUP]))} for node in nodes]


def setups(facts: dict) -> list[str]:
    """The launch files that no other launch file includes."""
    files = {node["source"]["file"] for node in facts["launch_nodes"]}
    named = [node.get("file") for node in facts["launch_nodes"] if node["what"] == "include"]
    return sorted(file for file in files if not any(_same_file(name, file) for name in named))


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

    After a rename that nobody can read, any name may be a different one: it comes back in braces."""
    full = full_name(name, node)
    for rename in node["renames"]:
        if UNREAD in rename["from"]:
            return f"{{{full}}}", [rename["source"]]
        if full_name(rename["from"], node) == full:
            return full_name(rename["to"], node), [rename["source"]]
    return full, []


def sure_name(facts: dict, fact: dict) -> str | None:
    """The one name that it has wherever it runs. None: no program that surely starts has it, or it is not settled."""
    return one_name(names_of(facts, fact)) if nodes_of(facts, fact) else None


def one_name(names: list[Outcome] | None) -> str | None:
    found = {one.value for one in names or []}
    sure = len(found) == 1 and UNREAD not in min(found) and not min(found).startswith("~")
    return min(found) if sure and not all(one.hangs_on for one in names) else None


def set_for(facts: dict, parameter: dict, interface: dict) -> bool:
    """Whether this parameter is one of the program that holds the interface, and not of another one in its package.

    It stands in the code of that program, or in a parameter file that a launch file gives to it."""
    if parameter["sources"][0]["kind"] == "code_line":
        return bool(programs_of(facts, parameter) & programs_of(facts, interface))
    file = parameter["sources"][0].get("file", "")
    return any(_same_file(setting.get("file"), file) and _meant_for(parameter, node)
               for node in nodes_of(facts, interface) or [] for setting in node["settings"])


def programs_of(facts: dict, fact: dict) -> set[str]:
    """The programs of its package that are made from the file in which this fact stands."""
    files = {source.get("file") for source in fact["sources"]}
    return {one["name"] for package in facts["packages"] if package["name"] == fact.get("package")
            for one in package["programs"] if files & set(one["files"])}


def loading(facts: dict, file: str) -> list[dict]:
    """The launch nodes that load this parameter file, as a setting or as an argument of the spawner."""
    return [node for node in started(facts) if "hangs_on" not in node
            and (any(_same_file(setting.get("file"), file) for setting in node["settings"])
                 or any(_same_file(word, file) for word in node.get("arguments", []) if "/" in word))]


def spawned(facts: dict, controller: str) -> bool | None:
    """Whether a launch file starts and activates this controller. None: an argument that nobody can read leaves it open."""
    answers = [_spawns(node.get("arguments", []), controller) for node in started(facts)
               if node.get("package") == "controller_manager" and node.get("program", "").startswith("spawner")
               and "hangs_on" not in node]
    return True if True in answers else None if None in answers else False


def _spawns(arguments: list[str], controller: str) -> bool | None:
    names, value_next = [], False
    for word in arguments:
        if word.startswith("-"):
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
    nodes = nodes_of(facts, defaults[0]) if defaults else _named_in(facts, written)
    if nodes is None or len(defaults) > 1:
        return None
    if not nodes:
        return [_outcome(one) for one in entries] if len(entries) == 1 else None
    found = [_value_at(node, defaults, written) for node in nodes]
    unused = {(one["id"],) for one in defaults} if written else set()  # a file sets it, but nobody loads that file
    return None if None in found or any(one.facts in unused for one in found) else found


def left_open(facts: dict, name: str, package: str | None) -> bool:
    """Whether a launch file sets this name to something that nobody can read in the code."""
    return any(setting.get("name") == name and "value" not in setting for node in started(facts)
               if node.get("package") == package for setting in node["settings"])


def _named_in(facts: dict, written: list[dict]) -> list[dict]:
    files = [one["sources"][0].get("file", "") for one in written]
    return [node for node in started(facts)
            if any(_same_file(setting.get("file"), file) for setting in node["settings"] for file in files)]


def _value_at(node: dict, defaults: list[dict], written: list[dict]) -> Outcome | None:
    name = (defaults or written)[0]["name"]
    counts = _outcome(defaults[0]) if defaults else None
    for setting in node["settings"]:
        if setting.get("name") == name:
            if "value" not in setting:
                return None
            counts = Outcome(setting["value"], (setting["source"],))
        for one in written:
            if _same_file(setting.get("file"), one["sources"][0].get("file", "")) and _meant_for(one, node):
                counts = _outcome(one)
        if "name" not in setting and "file" not in setting:
            return None
    hangs_on = tuple(node.get("hangs_on", ()))
    return counts and Outcome(counts.value, counts.sources, counts.facts, counts.hangs_on + hangs_on)


def _meant_for(entry: dict, node: dict) -> bool:
    own = entry.get("node", "/**").strip("/")
    return own == "**" or "name" not in node or own == node["name"]


def _same_file(named: str | None, file: str) -> bool:
    """A launch file names config/x.yaml, an expanded one /…/share/<package>/config/x.yaml; both mean that file."""
    return bool(named) and ("/" + file).endswith("/" + named.rpartition("/share/")[2].lstrip("./"))


def _outcome(entry: dict) -> Outcome:
    return Outcome(entry["value"], tuple(entry["sources"]), (entry["id"],), tuple(entry.get("hangs_on", ())))
