"""What belongs to a file of code stands in the question, and a part of it that does not fit counts as not seen."""

import json
import re

import pytest

from hive_composer import shapes
from hive_composer.read import feeds
from hive_composer.read.included import Included
from hive_models.pretend_campus import GLM, Reply

from . import test_read_fill_gaps
from .test_read_fill_gaps import CODE, IN_A_FILE, TINY, answers, read_with, run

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


NAMES = "include/tiny_base/names.hpp"
MEMBER = 'struct Names {\n  std::string prefix_ = "/left";\n};\n'
MANY = {f"launch/more_{number}.launch.py": "# nothing\n" * 1_700 + (TINY / "tiny_base/launch/tiny_base.launch.py").read_text("utf-8")
        for number in range(10)}  # they alone fill a question


async def shown(read, tmp_path, words):
    """Whether both models see the words when they are asked for the topic."""
    seen = {}

    def answer(body, usual=answers("/odom", source=quoted(read, JOINED), ident="topic.topic")):
        text = body["messages"][-1]["content"]
        if "`topic_`" in text.rpartition("QUESTION")[2]:
            seen.setdefault(body["model"], []).append(words in text)
        return usual(body)

    await run(read, tmp_path, answer)
    return len(seen) == 2 and all(all(one) for one in seen.values())


def test_the_files_that_include_a_header_belong_to_it_too(tmp_path):
    """The node may stand in the header itself, and a function of no class in another file fills its variables."""
    for name, text in {"node.hpp": "struct Config { std::string out_name; };\n", "config.cpp": '#include "node.hpp"\n', "other.cpp": ""}.items():
        (tmp_path / name).write_text(text, "utf-8")
    assert Included(tmp_path).of("node.hpp") == ["config.cpp"]


@pytest.mark.parametrize("more", [{}, MANY])
async def test_both_models_see_the_header_that_gives_a_variable_its_first_value(tmp_path, monkeypatch, more):
    read = tiny(tmp_path, monkeypatch, {NAMES: MEMBER, **more}, *CHANGES)
    assert await shown(read, tmp_path, 'std::string prefix_ = "/left";')


async def test_an_include_may_have_a_space_after_its_sign(tmp_path, monkeypatch):
    read = tiny(tmp_path, monkeypatch, {NAMES: MEMBER}, *CHANGES, (CODE[0], '#include "tiny_base', '#  include "tiny_base'))
    assert await shown(read, tmp_path, 'std::string prefix_ = "/left";')


# The class of the node stands in a header, and each of its two files of code has some of its functions.
SPLIT = ((CODE[0], "class TinyBase : public rclcpp::Node {\n public:\n  TinyBase() :", "TinyBase::TinyBase() :"), (CODE[0], "\n  }\n};", "\n  }"))
CLASS = """class {} TinyBase : public {} {{
 public:
  TinyBase();
  void setup();
  std::string prefix_, out_ = "odom";
}};
"""
OTHER = '#include "tiny_base/names.hpp"\n\nvoid {}::setup()\n{{\n  {}\n}}\n'


@pytest.mark.parametrize("header, other", [
    (CLASS.format("", "rclcpp::Node"), OTHER.format("TinyBase", 'prefix_ = "/left";')),
    (CLASS.format("TINY_PUBLIC", "rclcpp::Node"), OTHER.format("TinyBase", 'prefix_ = "/left";')),
    (CLASS.format("", "rclcpp::Node").replace("TinyBase :", "TinyBase final :"), OTHER.format("TinyBase", 'prefix_ = "/left";')),
    ("class Named : public rclcpp::Node {\n void setup();\n std::string prefix_;\n};\n" + CLASS.format("", "tiny::Named"),
     OTHER.format("Named", 'prefix_ = "/left";'))])
async def test_both_models_see_the_other_files_of_the_class_and_of_what_it_comes_from(tmp_path, monkeypatch, header, other):
    read = tiny(tmp_path, monkeypatch, {NAMES: header, "src/setup.cpp": other, **MANY}, *CHANGES, *SPLIT)
    assert await shown(read, tmp_path, 'prefix_ = "/left";')


@pytest.mark.parametrize("big", ["", "// nothing\n" * 20_000])
@pytest.mark.parametrize("line", ['get_parameter("odom_topic", out_);', 'out_ = declare_parameter<std::string>("odom_topic", "odom");'])
@pytest.mark.parametrize("value, facts", [("wheel/odom", []), ("odom", ["odom"])])
async def test_a_setting_that_another_file_of_the_class_reads_counts(tmp_path, monkeypatch, big, line, value, facts):
    header = CLASS.format("", "rclcpp::Node")
    read = tiny(tmp_path, monkeypatch, {NAMES: header, "src/setup.cpp": OTHER.format("TinyBase", line) + big}, CHANGES[0], *SPLIT,
                (CODE[0], CHANGES[1][1], ""), (CODE[0], "(odom_topic_, 10)", "(out_, 10)"), (*IN_A_FILE[:2], IN_A_FILE[2].format(value)))
    quote = 'std::string prefix_, out_ = "odom";'
    source = {"file": f"tiny_base/{NAMES}", "lines": [5, 5], "quote": quote}
    filled = await run(read, tmp_path, answers("odom", source=source, ident="out.topic"))
    found = [one["value"] for one in filled.facts["facts"] if one["id"] == "out.topic"]
    assert found == ([] if big else facts)  # a file that the models did not see may say anything


@pytest.mark.parametrize("big", ["", "// nothing\n" * 20_000])
@pytest.mark.parametrize("value, facts", [("wheel/odom", []), ("odom", ["odom"])])
async def test_a_setting_that_a_function_of_no_class_reads_counts(tmp_path, monkeypatch, big, value, facts):
    """The header declares the variables, and a file that the code never names fills them."""
    header = 'struct Config {\n  std::string out_name = "odom";\n};\nvoid load(rclcpp::Node & node, Config & config);\n'
    fills = '#include "tiny_base/names.hpp"\n\nvoid load(rclcpp::Node & node, Config & config)\n{\n  node.get_parameter("odom_topic", config.out_name);\n}\n'
    read = tiny(tmp_path, monkeypatch, {NAMES: header, "src/config.cpp": fills + big}, CHANGES[0], (CODE[0], CHANGES[1][1], "load(*this, config_);"),
                (CODE[0], "(odom_topic_, 10)", "(config_.out_name, 10)"), (*IN_A_FILE[:2], IN_A_FILE[2].format(value)))
    source = {"file": f"tiny_base/{NAMES}", "lines": [2, 2], "quote": 'std::string out_name = "odom";'}
    [ident] = [one["id"] for one in read.facts["unclear"] if "config_.out_name" in one["question"]]
    filled = await run(read, tmp_path, answers("odom", source=source, ident=ident))
    assert [one["value"] for one in filled.facts["facts"] if one["id"] == ident] == ([] if big else facts)


@pytest.mark.parametrize("given, facts", [('LaunchConfiguration("params_file")', []), ('"config/tiny_base.yaml"', ["odom"])])
async def test_a_parameter_file_that_nobody_can_read_may_change_a_setting_without_a_plain_default(tmp_path, monkeypatch, given, facts):
    line = 'out_ = declare_parameter<std::string>("odom_topic", out_);'
    read = tiny(tmp_path, monkeypatch, {NAMES: CLASS.format("", "rclcpp::Node")}, CHANGES[0], *SPLIT, (CODE[0], CHANGES[1][1], line),
                (CODE[0], "(odom_topic_, 10)", "(out_, 10)"), ("launch/tiny_base.launch.py", 'parameters=["config/tiny_base.yaml"]', f"parameters=[{given}]"))
    source = {"file": f"tiny_base/{NAMES}", "lines": [5, 5], "quote": 'std::string prefix_, out_ = "odom";'}
    filled = await run(read, tmp_path, answers("odom", source=source, ident="out.topic"))
    assert [one["value"] for one in filled.facts["facts"] if one["id"] == "out.topic"] == facts


@pytest.mark.parametrize("line", ['std::string prefix() const { return "/left"; }', 'void setup() { get_parameter("side", prefix_); }'])
async def test_a_header_that_does_not_fit_may_give_the_value_through_a_function(tmp_path, monkeypatch, line):
    header = f"struct Names {{\n  {line}\n}};\n" + "// nothing\n" * 20_000
    joined = JOINED.replace("prefix_", "prefix()") if "prefix()" in line else JOINED
    read = tiny(tmp_path, monkeypatch, {NAMES: header}, *((name, old, new.replace(JOINED, joined)) for name, old, new in CHANGES))
    filled = await run(read, tmp_path, answers("/odom", source=quoted(read, joined), ident="topic.topic"))
    assert values(filled) == []


async def test_a_launch_file_that_does_not_fit_says_nothing_about_a_variable_of_the_code(tmp_path, monkeypatch):
    more = {name: f'topic_ = "other"\n{text}' for name, text in MANY.items()}
    read = tiny(tmp_path, monkeypatch, {NAMES: "struct Names {\n  std::string prefix_;\n};\n", **more}, *CHANGES)
    filled = await run(read, tmp_path, answers("/odom", source=quoted(read, JOINED), ident="topic.topic"))
    assert values(filled) == ["/odom"]


def test_what_a_name_belongs_to_is_no_variable():
    """A header that did not fit gives `std` a value, or so it looks when the parser cannot split it."""
    assert "std" not in feeds.settings_behind([], [], "std::string topic = tiny::prefix(name_);")
    assert "name" in feeds.settings_behind([], [], "std::string topic = tiny::prefix(name_);")


def test_a_keyword_and_a_standard_type_are_no_variables():
    """nlohmann/json.hpp gives both a value, or so it looks when the parser cannot split it. It fits into no question."""
    behind = feeds.settings_behind([], [], 'if (number_ > 1) std::string topic = tiny::PREFIX + string_ + "/odom"; else return iffy;')
    assert {"number", "topic", "PREFIX", "string", "iffy"} <= behind and behind.isdisjoint({"if", "else", "return"})
    assert "string" not in feeds.settings_behind([], [], 'std::string topic = prefix_ + "/odom";')


@pytest.mark.parametrize("line, facts", [('std::string prefix_ = "/left";', []), ("std::string prefix_;", ["/odom"]), ("int count_ = 3;", ["/odom"])])
async def test_a_header_that_does_not_fit_may_give_the_value(tmp_path, monkeypatch, line, facts):
    """The models did not see it, so they cannot know that the prefix is not empty."""
    header = f"struct Names {{\n  {line}\n}};\n" + "// nothing\n" * 20_000
    read = tiny(tmp_path, monkeypatch, {NAMES: header}, *CHANGES)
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
    included = Included(tmp_path)
    assert included.of("base/src/node.cpp") == ["base/include/base/node.hpp", "base/src/near.h", "base/include/base/far.hpp",
                                                "common/include/common/names.hpp"]
    assert included.of("tools/run.py") == ["tools/names.py", "shared/shared/more.py"]
