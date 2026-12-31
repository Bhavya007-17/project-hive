"""What the launch files make of the code: the names of its topics and the values of its settings once it runs.

Only what the launch files settle. A node behind an unsettled condition, or a program that nobody can name, gives no
answer, and the caller makes a gap of it.
"""

from dataclasses import dataclass, field

PROGRAMS = ("node", "component")  # an include starts nothing by itself


@dataclass(frozen=True)
class Outcome:
    """One possible name or value at run time, with the facts and sources that make it."""

    value: object
    sources: tuple[dict, ...]
    facts: tuple[str, ...] = ()
    hangs_on: tuple[str, ...] = field(default=())


def started(facts: dict) -> list[dict]:
    """The launch nodes that count. Once a picked setup was expanded, only what the sandbox saw starting."""
    expanded = {one["id"] for one in facts["inputs"] if "recipe" in one}
    nodes = [node for node in facts["launch_nodes"] if node["what"] in PROGRAMS]
    return [node for node in nodes if node["source"]["input"] in expanded] or nodes


def nodes_of(facts: dict, fact: dict) -> list[dict] | None:
    """The launch nodes that run the program this fact stands in. None when it is not known which program that is."""
    nodes = [node for node in started(facts) if node.get("package") == fact.get("package")]
    if not nodes:
        return []
    programs = [one for package in facts["packages"] if package["name"] == fact.get("package")
                for one in package["programs"]]
    files = {source.get("file") for source in fact["sources"]}
    own = {one["name"] for one in programs if files & set(one["files"])}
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
    name, sources = full_name(fact["value"], node), list(fact["sources"])
    for rename in node["renames"]:
        if full_name(rename["from"], node) == name:
            name = full_name(rename["to"], node)
            sources.append(rename["source"])
            break
    hangs_on = (*fact.get("hangs_on", ()), *node.get("hangs_on", ()))
    return Outcome(name, tuple(sources), (fact["id"],), hangs_on)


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
