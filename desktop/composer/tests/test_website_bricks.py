"""The page "Bricks" on the website shows the library as it is now. A person checks the bricks there."""

import importlib.util
import json
from pathlib import Path

from hive_composer import library

SITE = Path(__file__).parents[3] / "site"


def generator():
    spec = importlib.util.spec_from_file_location("website_bricks", SITE / "tools" / "bricks.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_page_is_up_to_date():
    written = (SITE / "data" / "bricks.json").read_text(encoding="utf-8")
    assert written == generator().text(), "run: uv run python site/tools/bricks.py"


def test_every_brick_and_skill_is_on_the_page_once():
    everything = library.load(drafts=True)
    page = json.loads((SITE / "data" / "bricks.json").read_text(encoding="utf-8"))
    shown = [item["id"] for group in page["groups"] for item in group["items"]]
    assert sorted(shown) == sorted([*everything.bricks, *everything.modules])


def test_every_plain_text_belongs_to_a_brick_or_a_skill():
    everything, tool = library.load(drafts=True), generator()
    assert {*tool.WORDS, *tool.NUMBERS} <= {*everything.bricks, *everything.modules}
