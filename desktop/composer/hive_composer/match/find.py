"""Finds the brick for each role of a robot: exact first, then by structure. The level comes from level.py.

A role is looked at when a brick was found for it or when a module for this body needs it. When two different places
of the code fit one role, the one that leads to the other counts, or the one that a person named as the command
entry; otherwise nothing binds, and the gap names both. A program that reads one place and gives the same role at
another one, as a filter of a scan does, stands for the place that it reads.
"""

from dataclasses import dataclass, field
from functools import partial

from .. import level, shapes
from ..describe import disagree, startup
from ..library import recognize
from . import checks, graph

INTERFACES = ("topic", "service", "action", "mavlink_message", "command_input")
OWN_FIRMWARE = {"px4": "PX4"}  # the word of hive.intake/v1 and the name in the bricks
NO_EXPORT = "{} itself has to say it, in an export of its parameters, and no export that was given does."


@dataclass
class Place:
    """One place of the code where a brick fits: a name at run time, with everything that shows it."""

    brick: dict
    name: str
    interface: list
    evidence: list
    held: dict  # for each program at this place, the values that it has: what the brick reads, and the facts for it
    not_exact: str | None  # why this is no L4; None for a released package that is used as released
    wrong: str | None  # the first check that fails
    passed: int  # how many checks hold
    starts: bool  # surely or possibly. What nothing starts is shown only when there is no other
    takes: str | None = None  # the name at run time of what a filter reads
    reads: dict = field(default_factory=dict)  # the values that count


def match(facts: dict, library, body: str, intake: dict | None = None, ros_distro: str | None = None) -> dict:
    """The matches of one robot, checked. `intake` is its hive.intake/v1: the command entry and the firmware.

    `ros_distro` is what a person says the robot runs. Without it nobody knows which released packages it has."""
    shapes.check("facts", facts)
    intake = intake or {}
    bricks = [one for one in library.bricks.values() if body in one["bodies"]]
    started = facts | {"launch_nodes": startup.started(facts)}  # for the recognizers: a node that may not start is no match
    seen = recognize.prepared(bricks, started)
    needed = {role for module in library.modules.values() if body in module["bodies"] for need in module["roles"]
              for role in shapes.roles_of(need)}
    stated = intake.get("firmware", {})
    firmware = {OWN_FIRMWARE[stated["autopilot"]]: stated["version"]} if stated.get("autopilot") in OWN_FIRMWARE else {}
    places: dict[str, list[Place]] = {}
    for hit in recognize.run(bricks, seen):
        brick = library.bricks[hit.brick]
        entry = next(one for _, one in recognize.matches(brick["recognizer"]["interface"], seen, hit.bindings)
                     if one["id"] in (hit.interface or (hit.node,)))
        places.setdefault(brick["role"], []).append(_place(facts, brick, hit, entry, firmware, ros_distro))
    paths, unpicked = graph.build(facts), checks.unpicked(facts)
    matches = []
    for role in sorted(needed | set(places)):
        tried = [one for one in bricks if one["role"] == role]
        part = library.roles[role]["part"]
        here = _joined(facts, places.get(role, []))
        _without_open_filters(here, _filters(tried, seen))
        reasons = {one["id"]: why for one in tried if (why := _lacks(one, seen, firmware))} if not here else {}
        tried.sort(key=lambda one: one["id"] not in reasons)  # the first one is what a person reads
        choice = _choose(here, tried, paths, intake.get("command_entry"), unpicked, reasons)
        matches.append(level.decide({"role": role, "part": part, **choice}))
    used = {ident for one in matches for ident in one["interface"]}
    unmatched = [{"fact": one["id"], "why": shapes.NO_BRICK} for one in facts["facts"]
                 if one["kind"] in INTERFACES and one["id"] not in used]
    return shapes.check_against({"robot": facts["robot"], "facts_hash": shapes.content_hash(facts),
                                 "library_hash": library.hash, "drafts": library.drafts, "matches": matches,
                                 "unmatched": unmatched}, facts)


def _lacks(brick: dict, seen: dict, firmware: dict) -> str | None:
    """What alone is missing to a brick without a hit: the arm, or the export of the firmware that a person named."""
    package = brick.get("release", {}).get("package")
    if package in firmware and "export" in brick["recognizer"]["interface"]:
        return NO_EXPORT.format(package)
    return recognize.no_arm(brick, seen)


def _place(facts: dict, brick: dict, hit, entry: dict, firmware: dict, ros_distro: str | None) -> Place:
    """What the checks say about one hit of a recognizer."""
    release, clause = brick.get("release"), brick["recognizer"]["interface"]
    not_exact = checks.identity(facts, release, firmware, ros_distro) if release else "It is no released package."
    problems = [checks.own_version(facts, release, firmware, ros_distro) if release and not_exact else None]
    starts = True  # firmware, and what stands in a launch file
    if clause["in"] == "launch_nodes":
        name, more, holders = _driver(facts, brick, hit, entry)
    elif str(clause.get("name", "")).endswith(".type"):
        name, more, holders = _controller(facts, brick, hit, entry)
        starts = bool(startup.loading(facts, entry["sources"][0], maybe=True)) and (
            startup.spawned(facts, startup.controller_of(entry), maybe=True) is not False)
    elif "endpoint" in brick:
        name, more, holders = hit.endpoint["name"], [], {brick["id"]: lambda _: True}  # firmware: nothing renames it
    else:
        program = recognize.fill(clause.get("program", ""), hit.bindings)
        name, more, holders = _own_code(facts, brick, entry, program)
        starts = not _runs(facts, entry, program) and startup.nodes_of(facts, entry) != []  # None: nobody knows which program it is
    problems += [*more, None if name else "Its name at run time is not settled."]
    passed = sum(not one for one in problems)
    values = {one["id"]: one for one in facts["facts"]}
    held = {who: {key: kept for key, ids in hit.reads.items() if (kept := [one for one in ids if has(values[one])])}
            for who, has in holders.items()}
    shown = name or (hit.endpoint["name"] if hit.endpoint else entry["value"])
    takes = startup.one_name([_named(brick["endpoint"]["takes"], entry)]) if "takes" in brick.get("endpoint", {}) else None
    return Place(brick, shown, list(hit.interface), _once(hit.sources), held, not_exact, next(filter(None, problems), None), passed,
                 starts, takes)


def _filters(bricks: list[dict], seen: dict) -> dict[str, str]:
    """The launch nodes that give a role out of the same role, with their program. One that may not start counts too."""
    return {node["id"]: f"{node['package']}/{node['program']}" for brick in bricks if "takes" in brick.get("endpoint", {})
            for _, node in recognize.matches(brick["recognizer"]["interface"], seen, {}, doubtful=True)}


def _without_open_filters(places: list[Place], filters: dict[str, str]) -> None:
    """A filter counts only when it reads a place that fits. While one of them is open, nobody knows whether its output
    is the one to read or what goes into it, so no place of the role counts."""
    shown = set()
    for one in places:
        if "takes" in one.brick.get("endpoint", {}) and not one.wrong:
            names = {other.name for other in places if not other.wrong} - {one.name}
            if one.takes in names:
                shown |= set(one.held)
            else:
                where = f"what fits this role is at {_listed(names)}" if names else "nothing that fits this role is there"
                one.wrong = f"It reads {one.takes or 'a topic whose name is not settled'}, and {where}."
    for program in sorted({program for ident, program in filters.items() if ident not in shown}):
        for one in places:
            one.wrong = one.wrong or f"{program} runs or may run, and nothing shows that it reads {one.name}. So nobody knows what counts."


# For each kind of place: its name at run time, what each check says, and for each program that is there, which
# parameters are its own. A value of another program, or of a file that nobody loads, says nothing about it.

def _driver(facts: dict, brick: dict, hit, node: dict) -> tuple:
    """A program of a released package that a launch file starts."""
    name = startup.one_name([_named(hit.endpoint["name"], node)])
    return name, [checks.depends(facts, None, brick["release"]["package"])], {
        node["id"]: lambda value: checks.loaded(facts, value)}


def _controller(facts: dict, brick: dict, hit, entry: dict) -> tuple:
    """A controller of ros2_control. Its topics hang on the node that loads its parameter file."""
    own, managers = startup.controller_of(entry), startup.managers(facts, entry)
    name = startup.one_name([_under(hit.endpoint["name"], own, startup.controller_node(facts, own, node)) for node in managers])
    problems = [checks.is_loaded(facts, entry), checks.is_typed(facts, entry), checks.is_active(facts, own, managers),
                checks.depends(facts, None, brick["release"]["package"]), checks.joints(facts, own),
                checks.motors(facts, own)]
    return name, problems, {own: lambda value: checks.loaded(facts, value)}


def _own_code(facts: dict, brick: dict, entry: dict, program: str = "") -> tuple:
    """A topic, service or action in the robot's own code. `program` is the one, of those made of this file, that has the
    rest of what the brick asks for, as package/program."""
    used = entry.get("message_type", "").partition("/")[0]
    problems = [checks.program(facts, entry), _runs(facts, entry, program), checks.depends(facts, entry.get("package"), used),
                disagree.frame(facts, entry), checks.picture(facts, entry, brick["role"])]
    return startup.sure_name(facts, entry), problems, {
        node["id"]: partial(startup.set_for, facts, node=node) for node in startup.nodes_of(facts, entry) or []}


def _runs(facts: dict, entry: dict, program: str) -> str | None:
    nodes = startup.nodes_of(facts, entry)
    if not program or not nodes or any(f"{node['package']}/{node['program']}" == program for node in nodes):
        return None
    return f"No launch file starts {program}, the program that has all of this brick."


def _under(name: str, own: str, controller: dict) -> startup.Outcome:
    """The topic of a controller, under the name that it has: a rename of the controller itself moves its private topics."""
    if name.lstrip("/").startswith(own + "/"):
        name = controller["name"] + name.lstrip("/")[len(own):]
    return _named(name, controller)


def _named(name: str, node: dict) -> startup.Outcome:
    full, _ = startup.renamed(name.lstrip("/"), node)
    return startup.Outcome(full, (), (), tuple(node.get("hangs_on", ())))


def _joined(facts: dict, places: list[Place]) -> list[Place]:
    """The same brick at the same name is one place, for example a topic that two branches of the code make.

    Of several programs that take one command only some may turn the motors, and nothing says which. So a value of the
    robot's own code counts only when each of them has it."""
    joined: dict[tuple, Place] = {}
    for one in places:
        key = (one.brick["id"], one.name, one.wrong)
        if key not in joined:
            joined[key] = one
            continue
        first = joined[key]
        first.interface = _once(first.interface + one.interface)
        first.evidence = _once(first.evidence + one.evidence)
        first.starts |= one.starts
        for who, reads in one.held.items():
            here = first.held.setdefault(who, {})
            first.held[who] = {key: here.get(key, []) + reads.get(key, []) for key in sorted({*here, *reads})}
    entries = {one["id"]: one for one in facts["facts"]}
    for one in joined.values():
        everyone = set(one.held)
        if "endpoint" not in one.brick and not one.wrong:
            everyone |= startup.holders(facts, one.name, entries[one.interface[0]])
        one.reads = {key: sorted({ident for reads in one.held.values() for ident in reads[key]})
                     for key in sorted({key for reads in one.held.values() for key in reads})
                     if all(one.held.get(who, {}).get(key) for who in everyone)}
    return list(joined.values())


def _choose(places: list[Place], bricks: list[dict], paths, command_entry: str | None, unpicked: str, reasons: dict) -> dict:
    """The place that counts for a role, and a line for every brick that was tried. `reasons` has those of the bricks to
    which one thing alone is missing."""
    good = [one for one in places if not one.wrong]
    read = {one.takes for one in good if one.takes}
    names, chosen, reason = {one.name for one in good} - read, None, f" It is made out of {_listed(read)}." if read else ""
    if len(names) == 1:
        chosen = min(names)
    elif command_entry in names:
        chosen, reason = command_entry, " The intake names it as the command entry."
    elif names and (chosen := graph.entry_of(paths, names)):
        reason = f" It leads to {_listed(names - {chosen})}."
    fitting = _best_first(one for one in good if one.name == chosen)
    best = fitting[0] if fitting else None
    several = f"Several places fit, and nothing says which one counts: {_listed(names)}."
    tried = []
    for brick in bricks:
        own = sorted((one for one in places if one.brick is brick), key=lambda one: (not one.starts, -one.passed))
        if not own:
            why = reasons.get(brick["id"], "No code that surely starts fits it.")
            tried.append(_try("structure", brick, False, f"{why}{unpicked}"))
            continue
        here = next((one for one in fitting if one.brick is brick), None)
        shown = here or own[0]
        if "release" in brick:
            fits = bool(here) and not here.not_exact
            tried.append(_try("exact", brick, fits, f"The robot uses the released package at {here.name}.{reason}" if fits
                              else shown.not_exact or shown.wrong or several))
        if here and here.not_exact:
            tried.append(_try("structure", brick, True, f"Type, role and context fit at {here.name}, and every check "
                              f"passes.{reason}"))
        elif not here:
            why = own[0].wrong or (several if not chosen else f"{chosen} counts instead of {own[0].name}.{reason}")
            tried.append(_try("structure", brick, False, why))
    seen = best or min(places, key=lambda one: (one.wrong is not None, not one.starts, -one.passed, one.brick["id"]), default=None)
    result = {"brick": seen.brick["id"] if seen else None, "interface": seen.interface if seen else [],
              "evidence": seen.evidence if seen else [], "tried": tried, "reads": best.reads if best else {}}
    behind = [_best_first(one for one in good if one.name == name)[0]
              for name in sorted(names - {chosen}) if chosen and graph.leads(paths, chosen, name)]
    if limits := [{"brick": one.brick["id"], "interface": one.interface, "reads": kept} for one in behind
                  if (kept := {key: ids for key, ids in one.reads.items() if shapes.is_limit(key)})]:
        result["behind"] = limits
    if best and not best.not_exact:
        release = best.brick["release"]["package"]
        result["release"] = {"package": release, "version": checks.released.version_of(release),
                             "ros_distro": checks.released.listed()["ros_distro"]}
    if seen and "endpoint" in seen.brick:
        kind = {key: seen.brick["endpoint"][key] for key in ("kind", "message_type", "direction") if key in seen.brick["endpoint"]}
        result["endpoint"] = kind | {"name": seen.name}
    return result


def _best_first(places) -> list[Place]:
    """The released package first, then the brick that asks for more."""
    return sorted(places, key=lambda one: (one.not_exact is not None, -len(one.brick["recognizer"]["context"]), one.brick["id"]))


def _try(how: str, brick: dict, fits: bool, why: str) -> dict:
    return {"how": how, "brick": brick["id"], "fits": fits, "why": why[:300]}


def _listed(names) -> str:
    return ", ".join(sorted(names))


def _once(things: list) -> list:
    kept = []
    for one in things:
        if one not in kept:
            kept.append(one)
    return kept
