"""What `--ros-args` on a command line gives a node, and what a spawner hands on to its controllers."""

import shlex
from dataclasses import dataclass, field

UNREAD = "{"  # a word of a launch file that nobody can read stands there as {word}
CONTROLLERS = "--controller-ros-args"
FILES = ("-p", "--param-file")  # of a spawner
MANAGER = ("-c", "--controller-manager")  # of a spawner
NAMESPACE = ("-n", "--namespace")  # of a spawner
WITH_VALUE = {"--log-level", "--log-config-file", "-e", "--enclave"}  # they change no name and no setting


@dataclass
class Given:
    renames: list = field(default_factory=list)  # (from, to, the only node that it is for, or "")
    settings: list = field(default_factory=list)  # (name, value as written), or (None, parameter file)
    moves: list = field(default_factory=list)  # ("namespace" or "name", new word, the only node that it is for, or "")
    unread: list = field(default_factory=list)  # words that may rename something and cannot be read


def node(words) -> Given:
    """What the words after `--ros-args` say, up to `--`."""
    found, rest, inside = Given(), iter(words), False
    for word in rest:
        if word == CONTROLLERS:
            next(rest, None)  # for the controllers, not for the spawner
        elif word == "--ros-args":
            inside = True
        elif word == "--":
            inside = False
        elif not inside:
            continue
        elif word in ("-r", "--remap"):
            _rename(found, next(rest, ""))
        elif word in ("-p", "--param"):
            name, sign, value = next(rest, "").partition(":=")
            only, _, name = name.rpartition(":")  # "node:name:=value" holds only for the node of that name, which may be another one
            found.settings.append((name, f"{UNREAD}{value}}}" if only else value)) if sign else found.unread.append(word)
        elif word == "--params-file":
            found.settings.append((None, next(rest, "")))
        elif word in WITH_VALUE:
            next(rest, None)
        elif UNREAD in word:
            found.unread.append(word)
    return found


def controllers(words) -> Given:
    """What a spawner hands to each controller that it starts, from all its --controller-ros-args."""
    given, rest = [], iter(words)
    for word in rest:
        if word == CONTROLLERS or word.startswith(CONTROLLERS + "="):
            value = word.partition("=")[2] if "=" in word else next(rest, "")
            try:
                inner = shlex.split(value) if UNREAD not in value else [value]
            except ValueError:
                inner = [f"{{{value}}}"]
            given += ["--ros-args", *(one for one in inner if one != "--ros-args"), "--"]
    return node(given)


def controller_files(words) -> list[str]:
    """The parameter files that a spawner is given for its controllers."""
    return _values(words, FILES)


def manager(words) -> str:
    """The manager that a spawner asks, or nothing when it takes the usual one."""
    return (_values(words, MANAGER) or [""])[-1]


def namespace(words) -> str:
    """The namespace that a spawner is told to be in, or nothing when it stays in that of its launch node."""
    return (_values(words, NAMESPACE) or [""])[-1]


def _values(words, options) -> list[str]:
    return [word if before in options else word.partition("=")[2] for before, word in zip(("", *words), words)
            if before in options or word.startswith("--") and word.partition("=")[0] in options and "=" in word]


def moved(moves, name: str, in_code: str) -> tuple[dict, bool]:
    """(the new namespace and name of the node called `name`, whether a rule may hold for it and nobody knows).

    As rcl/src/rcl/node.c:209-229 does: first the name, by the rules for the name that stands `in_code`, then the namespace,
    by the rules for the new name. The first rule that fits holds."""
    changed, open_ = {}, False
    for kind in ("name", "namespace"):
        now = in_code if kind == "name" else changed.get("name", name)
        for only, word in [(only, word) for what, word, only in moves if what == kind]:
            if only and (not now or UNREAD in only + now):
                open_ = True
            elif not only or only == now:
                changed[kind] = word
                break
    return changed, open_


def _rename(found: Given, rule: str) -> None:
    old, sign, new = rule.partition(":=")
    for scheme in ("rostopic://", "rosservice://"):
        old = old.replace(scheme, "")
    only, _, old = old.rpartition(":")  # "node:from:=to" holds only for the node of that name
    if not sign or not old or not new or UNREAD in old:
        found.unread.append(rule or "-r")
    elif old == "__ns":
        found.moves.append(("namespace", new, only))
    elif old in ("__node", "__name"):
        found.moves.append(("name", new, only))
    else:
        found.renames.append((old, new, only))
