"""Every quote of a facts file has to stand on the lines it names, in the clean copy. Else the entry is no fact.

The check of a quote is the one of hive_models.code_readers.
"""

from pathlib import Path

from hive_models.clean_copy import HIDDEN
from hive_models.code_readers import quote_problem
from lxml import etree

from .. import shapes
from .code import File

INNER = ("depends", "programs", "settings", "renames")
NAMED = ("topic", "service", "action")


def problem(source: dict, folders: dict[str, Path]) -> str:
    """Why this source proves nothing, or "" when it stands there."""
    folder = folders.get(source.get("input", ""))
    if folder is None:
        return "Its input is not in the copy."
    if "quote" not in source:
        return _element_problem(source, folder)
    if wrong := quote_problem(source, folder):
        # A hidden value proves that the field exists. quote_problem says "stands there" before it says "is hidden".
        return "" if wrong.startswith("The value in") and HIDDEN in source["quote"] else wrong
    return ""


def verify(facts: dict, folders: dict[str, Path]) -> dict:
    """The facts file without every entry that a quote does not carry, with a gap for each."""
    gaps, gone = list(facts["gaps"]), set()

    def stands(entry: dict, name: str) -> bool:
        sources = list(entry.get("sources", [])) + ([entry["source"]] if "source" in entry else [])
        sources += [one["source"] for key in INNER for one in entry.get(key, [])]
        wrong = next((found for source in sources if (found := problem(source, folders))), "") or _unshown(entry)
        if wrong:
            if "id" in entry:  # a package has none, and nothing hangs on it
                gone.add(entry["id"])
            gaps.append(_gap(len(gaps), name, wrong))
        return not wrong

    result = {key: [one for one in facts[key] if stands(one, one.get("id") or one.get("name", key))]
              for key in ("packages", "facts", "launch_nodes", "unclear")}
    before = None
    while before != len(gone):  # what hangs on a dropped entry goes too: without it, it would look certain
        before = len(gone)
        for key in ("facts", "launch_nodes", "unclear"):
            for one in result[key]:
                if one.get("id") not in gone and gone.intersection([one.get("of"), *one.get("hangs_on", [])]):
                    gone.add(one.get("id"))
                    gaps.append(_gap(len(gaps), one["id"], "It depends on an entry whose quote does not stand."))
            result[key] = [one for one in result[key] if one.get("id") not in gone]
    return shapes.check("facts", facts | result | {"gaps": gaps})


def _gap(number: int, name: str, text: str) -> dict:
    return {"id": f"quote{number + 1}", "kind": "unreadable_source", "about": name[:200],
            "text": f"{name}: {text}"[:300], "blocks": "nothing", "closed_by": "person"}


def _unshown(entry: dict) -> str:
    """A name of a topic, service or action has to stand in one of the quoted lines of code."""
    quotes = [one.get("quote", "") for one in entry.get("sources", []) if one["kind"] == "code_line"]
    if entry.get("kind") not in NAMED or not quotes or not isinstance(entry.get("value"), str):
        return ""
    if any(entry["value"] in quote or HIDDEN in quote for quote in quotes):
        return ""
    return "The quoted lines do not show this name."


def _element_problem(source: dict, folder: Path) -> str:
    """A source in the body model without lines: the element it names has to be there."""
    path = (folder / source["file"]) if "file" in source else None
    if path is None:
        return ""  # hive.source/v1 lets a body source name only its input; the reviewer sees the ref
    if not path.resolve().is_relative_to(folder.resolve()) or not path.is_file():
        return f"There is no {source['file']}."
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)
    try:
        root = etree.fromstring(File("", "", path.read_bytes()).data, parser)
        found = root.xpath(".//" + source["ref"].removeprefix("robot/"))
    except (etree.XMLSyntaxError, etree.XPathError):
        return "The body file cannot be searched for the element."
    return "" if found else f"There is no {source['ref']} in {source['file']}."
