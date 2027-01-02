"""The files that a file of code includes or imports stand in the question, and one that does not fit counts as not seen."""

import json
import re

import pytest

from hive_composer import shapes
from hive_composer.read import programs
from hive_models.pretend_campus import GLM, Reply

from . import test_read_fill_gaps
from .test_read_fill_gaps import CODE, TINY, answers, read_with, run

NODE = f"tiny_base/{CODE[0]}"
JOINED = 'topic_ = prefix_ + "/odom";'
CHANGES = ((CODE[0], "#include <rclcpp", '#include "tiny_base/names.hpp"\n#include <rclcpp'),
           (CODE[0], 'odom_topic_ = declare_parameter<std::string>("odom_topic");', JOINED), (CODE[0], "(odom_topic_, 10)", "(topic_, 10)"))
LIMIT = 300_000


def tiny(tmp_path, monkeypatch, files, *changes):
    """The tiny robot with more files: name in the package, and what stands in it."""
    source = tmp_path / "tiny"
    for file in TINY.rglob("*"):
        if file.is_file():
            (source / file.relative_to(TINY)).parent.mkdir(parents=True, exist_ok=True)
            (source / file.relative_to(TINY)).write_bytes(file.read_bytes())
    for name, text in files.items():
        (source / "tiny_base" / name).parent.mkdir(parents=True, exist_ok=True)
        (source / "tiny_base" / name).write_text(text, "utf-8")
    monkeypatch.setattr(test_read_fill_gaps, "TINY", source)
    return read_with(tmp_path, monkeypatch, *changes)


def quoted(read, words):
    lines = (read.cleaned.folders["code1"] / NODE).read_text("utf-8").split("\n")
    line = next(number for number, one in enumerate(lines, 1) if words in one)
    return {"file": NODE, "lines": [line, line], "quote": words}


def values(filled):
    return [one["value"] for one in filled.facts["facts"] if one["id"] == "topic.topic"]


async def test_both_models_see_the_header_that_gives_a_variable_its_first_value(tmp_path, monkeypatch):
    read = tiny(tmp_path, monkeypatch, {"include/tiny_base/names.hpp": 'struct Names {\n  std::string prefix_ = "/left";\n};\n'}, *CHANGES)
    seen = {}

    def answer(body, usual=answers("/odom", source=quoted(read, JOINED), ident="topic.topic")):
        text = body["messages"][-1]["content"]
        if body["model"] != GLM or "`topic_`" in text.rpartition("QUESTION")[2]:
            seen.setdefault(body["model"], []).append('std::string prefix_ = "/left";' in text)
        return usual(body)

    await run(read, tmp_path, answer)
    assert len(seen) == 2 and all(all(one) for one in seen.values())


@pytest.mark.parametrize("line, facts", [('std::string prefix_ = "/left";', []), ("std::string prefix_;", ["/odom"]), ("int count_ = 3;", ["/odom"])])
async def test_a_header_that_does_not_fit_may_give_the_value(tmp_path, monkeypatch, line, facts):
    """The models did not see it, so they cannot know that the prefix is not empty."""
    header = f"struct Names {{\n  {line}\n}};\n" + "// nothing\n" * 20_000
    read = tiny(tmp_path, monkeypatch, {"include/tiny_base/names.hpp": header}, *CHANGES)
    filled = await run(read, tmp_path, answers("/odom", source=quoted(read, JOINED), ident="topic.topic"))
    assert values(filled) == facts
    gaps = [one["text"] for one in filled.facts["gaps"] if one.get("about") == "topic.topic" and "names.hpp" in one["text"]]
    assert len(gaps) == (not facts) and shapes.check("facts", filled.facts)


async def test_the_numbers_in_front_of_the_lines_count_for_the_size_of_a_question(tmp_path, monkeypatch):
    """A file with many short lines fits without the numbers and not with them. That is a gap and does not stop the run."""
    read = read_with(tmp_path, monkeypatch, (CODE[0], "class TinyBase", ";\n" * 100_000 + "class TinyBase"))
    assert (read.cleaned.folders["code1"] / NODE).stat().st_size < LIMIT
    filled = await run(read, tmp_path, lambda body: Reply(json.dumps(
        {"why": "", "found": False, "value": None} if body["model"] == GLM else {"orders_in_the_code": [], "answers": {
            name: {"found": False, "sources": [], "value": None} for name in re.findall(
                r"^([a-z0-9_.]+): ", body["messages"][-1]["content"].rpartition("QUESTIONS:\n")[2], re.MULTILINE)}})))
    assert shapes.check("facts", filled.facts)


def test_the_included_files_are_found_however_far_and_the_nearest_first(tmp_path):
    for name, text in {
            "base/src/node.cpp": '#include "base/node.hpp"\n#include <rclcpp/rclcpp.hpp>\n#include "near.h"',
            "base/src/near.h": '#include "../include/base/far.hpp"',
            "base/include/base/node.hpp": '#include "base/far.hpp"\n#include "common/names.hpp"',
            "base/include/base/far.hpp": '#include "base/node.hpp"',
            "common/include/common/names.hpp": "", "old/include/base/node.hpp": "", "old/near.h": "",
            "tools/run.py": "from .names import TOPIC\nimport os\nfrom shared.more import one, two",
            "tools/names.py": "", "shared/shared/more.py": "", "other/names.py": ""}.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, "utf-8")
    included = programs.Included(tmp_path)
    assert included.of("base/src/node.cpp") == ["base/include/base/node.hpp", "base/src/near.h", "base/include/base/far.hpp",
                                                "common/include/common/names.hpp"]
    assert included.of("tools/run.py") == ["tools/names.py", "shared/shared/more.py"]
