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
        wrong = next((found for source in sources if (found := problem(source, folders))), "")
        if wrong:
            gone.add(entry.get("id"))
            gaps.append({"id": f"quote{len(gaps) + 1}", "kind": "unreadable_source", "about": name[:200],
                         "text": f"{name}: {wrong}"[:300], "blocks": "nothing", "closed_by": "person"})
        return not wrong

    result = {key: [one for one in facts[key] if stands(one, one.get("id") or one.get("name", key))]
              for key in ("packages", "facts", "launch_nodes", "unclear")}
    for key in ("facts", "launch_nodes"):
        result[key] = [_without(one, gone) for one in result[key] if one.get("of") not in gone]
    return shapes.check("facts", facts | result | {"gaps": gaps})


def _without(entry: dict, gone: set) -> dict:
    """An entry that hung on a dropped one now hangs on less; a fact of it stays unconfirmed by nobody."""
    if "hangs_on" not in entry:
        return entry
    left = [one for one in entry["hangs_on"] if one not in gone]
    rest = {key: value for key, value in entry.items() if key != "hangs_on"}
    return rest | ({"hangs_on": left} if left else {})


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
