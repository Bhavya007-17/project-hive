"""Which program passes what on to which: the robot's own programs and topics under their names at run time."""

import networkx as nx

from ..describe import startup


def build(facts: dict) -> nx.DiGraph:
    """Edges run the way a message runs: topic to the program that subscribes, program to the topic it publishes.

    Only sure names of programs that start. A missing edge says nothing."""
    graph = nx.DiGraph()
    for fact in facts["facts"]:
        if fact["kind"] != "topic" or not (name := startup.sure_name(facts, fact)):
            continue
        for node in startup.nodes_of(facts, fact) or []:
            ends = (name, ("program", node["id"]))
            graph.add_edge(*(ends if fact["direction"] == "subscribes" else reversed(ends)))
    return graph


def entry_of(graph: nx.DiGraph, names: set[str]) -> str | None:
    """The one of these topics from which messages reach all the others. None when there is no such one."""
    first = [name for name in names if all(name == other or leads(graph, name, other) for other in names)]
    return first[0] if len(first) == 1 else None


def leads(graph: nx.DiGraph, name: str, other: str) -> bool:
    """Whether what is sent to the first topic reaches the other one, through programs of the robot."""
    return name in graph and other in graph and nx.has_path(graph, name, other)
