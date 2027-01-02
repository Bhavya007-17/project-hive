"""The unclear spots of the made-up tiny robot, asked of the pretend campus."""

import json
import re
import time
from pathlib import Path

import pytest

import hive_models.clean_copy
from hive_common import pages
from hive_common.models import ModelClient
from hive_composer import shapes
from hive_composer.read import feeds, fill_gaps, pipeline
from hive_models.pretend_campus import DEEPSEEK, GLM, PretendCampus, Reply
from hive_models.slots import CALLER, FixedSlots, slot

TINY = Path(__file__).parent / "shapes/tiny_robot"
PUBLIC = "https://example.org/made-up/r"
MODELS = fill_gaps.models_for(DEEPSEEK, GLM)
ODOM = {"file": "tiny_base/src/tiny_base_node.cpp", "lines": [12, 12],
        "quote": '"/cmd_vel", 10'}


@pytest.fixture
def read(tmp_path, monkeypatch):
    return read_with(tmp_path, monkeypatch)


def read_with(tmp_path, monkeypatch, *changes):
    """The tiny robot, read by the parsers. A change is (file, old words, new words)."""
    monkeypatch.setattr(hive_models.clean_copy, "scan", lambda program, folder: [])

    def fetch(repo, commit, folder):
        for file in TINY.rglob("*"):
            if file.is_file():
                (folder / file.relative_to(TINY)).parent.mkdir(parents=True, exist_ok=True)
                (folder / file.relative_to(TINY)).write_bytes(file.read_bytes())
        for name, old, new in changes:
            text = (folder / "tiny_base" / name).read_text("utf-8")
            assert old in text
            (folder / "tiny_base" / name).write_text(text.replace(old, new), "utf-8")

    message = {"schema": "hive.intake/v1", "robot_id": "rover-01", "not_provided": [], "by": "Tester", "inputs": [
        {"kind": "code", "repo": PUBLIC, "commit": "1" * 40, "path": "."}]}
    return pipeline.read(message, tmp_path / "read", Path("betterleaks"), "Tiny Base", fetcher=fetch)


def answers(value, checked=None, calls=None, source=ODOM, ident="odom_topic.topic"):
    """The reader finds the odometry topic (`ident`), the checker agrees or says `checked`. Every other spot stays open."""

    def answer(body):
        if calls is not None:
            calls.append(body["model"])
        if body["model"] == GLM:
            return Reply(json.dumps({"why": "made up", "found": True, "value": value if checked is None else checked}))
        text = body["messages"][-1]["content"]
        asked = re.findall(r"^([a-z0-9_.]+): ", text.rpartition("QUESTIONS:\n")[2], re.MULTILINE)
        said = {name: {"found": name == ident, "sources": [source] if name == ident else [],
                       "value": value if name == ident else None} for name in asked}
        return Reply(json.dumps({"answers": said, "orders_in_the_code": []}))
    return answer


async def run(read, tmp_path, answer, public=(PUBLIC,)):
    with PretendCampus(answer) as service:
        client = ModelClient(CALLER, FixedSlots(*(slot(job, model, service.endpoint) for job, model in MODELS.items())),
                             service.keys())
        try:
            return await fill_gaps.fill(read.facts, read.cleaned.folders, list(public), client, MODELS, tmp_path / "m",
                                        say=lambda _: None, wait_s=0.0)
        finally:
            await client.aclose()


async def test_what_both_models_confirm_with_a_quote_becomes_a_fact(read, tmp_path):
    filled = await run(read, tmp_path, answers("/cmd_vel"))
    fact, = [one for one in filled.facts["facts"] if one["id"] == "odom_topic.topic"]
    assert (fact["value"], fact["message_type"], fact["direction"]) == ("/cmd_vel", "nav_msgs/msg/Odometry", "publishes")
    assert fact["sources"][0]["input"] == "code1" and fact["sources"][0]["kind"] == "code_line"
    assert "odom_topic.topic" not in {one["id"] for one in filled.facts["unclear"]}
    assert shapes.check("facts", filled.facts)


async def test_two_models_that_differ_leave_the_spot_open_for_a_person(read, tmp_path):
    filled = await run(read, tmp_path, answers("/cmd_vel", checked="odometry"))
    assert "odom_topic.topic" in {one["id"] for one in filled.facts["unclear"]}
    assert [one["id"] for one in filled.disagreed] == ["odom_topic.topic"] * len(filled.disagreed) and filled.disagreed


async def test_the_gap_of_two_readings_names_both_values_and_where_they_were_asked(read, tmp_path):
    filled = await run(read, tmp_path, answers("/cmd_vel", checked="odometry"))
    gap, = [one for one in filled.facts["gaps"] if ".two_values" in one["id"]]
    assert all(word in gap["text"] for word in ("/cmd_vel", "odometry", "odom_topic.topic", "stays open"))
    assert (gap["about"], gap["blocks"]) == ("odom_topic.topic", "nothing") and gap["source"]["file"]
    assert shapes.check("facts", filled.facts)


def test_long_paths_do_not_cut_the_place_out_of_the_gap():
    path = "a_package_with_a_very_long_name/" * 5 + "src/node.cpp"
    said = {"id": "odom_topic_of_a_long_name.topic", "reader": {"value": "x" * 80, "sources": [
        {"file": path, "lines": [118, 118], "quote": f'"{"x" * 80}"'}]}, "checker": {"found": True, "value": "y" * 80}}
    gap = fill_gaps._two_values(said, {"source": {"kind": "code_line", "file": path, "lines": [120, 120]}})
    assert "line 120 of ..." in gap["text"] and "line 118 of the same file" in gap["text"]
    assert gap["text"].endswith("until a person or a source settles it.")


def said(question, answer, choice=""):
    return ({"question": question, "answer": answer, "by": "Tester", "at": 5.0} | ({"choice": choice} if choice else {}),)


async def test_two_values_become_a_question_with_both_answers(read, tmp_path):
    filled = await run(read, tmp_path, answers("/cmd_vel", checked="/tiny/cmd_vel"))
    question, = fill_gaps.questions(filled.to_choose, ())
    assert (question["kind"], question["about"]) == ("models_disagree", "odom_topic.topic")
    assert [one["says"] for one in question["choices"]] == ["/cmd_vel", "/tiny/cmd_vel (the second model names no line)"]
    assert question["choices"][0]["source"]["quote"] == ODOM["quote"]
    assert pages.check({"schema": "hive.review_bundle/v1", "run_id": "c1", "robot_id": "rover-01", "version": 1,
                        "package_hash": "sha256:" + "0" * 64, "graph_hash": "sha256:" + "0" * 64,
                        "plan_hash": "sha256:" + "0" * 64, "warnings": [], "bundle_hash": "sha256:" + "0" * 64,
                        "questions": [{"item_id": "q1"} | question]})
    assert fill_gaps.decided(filled.facts, filled.to_choose, ()) == filled.facts  # no answer: it stays a gap


@pytest.mark.parametrize(("choice", "value", "quoted"), [("reader", "/cmd_vel", True), ("checker", "/tiny/cmd_vel", False)])
async def test_the_choice_of_a_person_is_a_source_of_its_own(read, tmp_path, choice, value, quoted):
    filled = await run(read, tmp_path, answers("/cmd_vel", checked="/tiny/cmd_vel"))
    question, = fill_gaps.questions(filled.to_choose, ())
    given = said(question, "choose", choice)
    facts = fill_gaps.decided(filled.facts, filled.to_choose, given)
    fact, = [one for one in facts["facts"] if one["id"] == "odom_topic.topic"]
    assert fact["value"] == value and fact["sources"][0]["file"] and fact["sources"][-1] == {
        "kind": "person_choice", "stated_by": "Tester", "stated_at": 5.0}
    assert (ODOM["quote"] in [one.get("quote") for one in fact["sources"][1:]]) is quoted
    assert "odom_topic.topic" not in {one["id"] for one in facts["unclear"]}
    assert not [one for one in facts["gaps"] if ".two_values" in one["id"]]
    assert fill_gaps.questions(filled.to_choose, given) == []


async def test_a_rejected_choice_is_not_asked_again_and_stays_open(read, tmp_path):
    filled = await run(read, tmp_path, answers("/cmd_vel", checked="/tiny/cmd_vel"))
    question, = fill_gaps.questions(filled.to_choose, ())
    given = said(question, "reject")
    assert fill_gaps.questions(filled.to_choose, given) == []
    assert fill_gaps.decided(filled.facts, filled.to_choose, given) == filled.facts


async def test_an_answer_holds_only_for_the_two_values_that_it_was_given_for(read, tmp_path):
    filled = await run(read, tmp_path, answers("/cmd_vel", checked="/tiny/cmd_vel"))
    question, = fill_gaps.questions(filled.to_choose, ())
    given = said(question | {"asks": question["asks"].replace("/tiny/cmd_vel", "/tiny/cmd")}, "choose", "checker")
    assert fill_gaps.decided(filled.facts, filled.to_choose, given) == filled.facts
    assert fill_gaps.questions(filled.to_choose, given) == [question]


async def test_a_value_that_stands_nowhere_in_the_code_is_no_choice(read, tmp_path):
    """The second model names no line. What it made up must not become a topic because a person picked it."""
    filled = await run(read, tmp_path, answers("/cmd_vel", checked="scan_from_nowhere"))
    assert filled.to_choose == [] and [one for one in filled.facts["gaps"] if ".two_values" in one["id"]]


PLAIN = 'declare_parameter<std::string>("odom_topic", "odom")'
WRAPPED = 'setting_or(this, "odom_topic", "odom")'  # a helper of the robot, which the parsers do not read
IN_A_FILE = ("config/tiny_base.yaml", "max_speed: 0.25", "max_speed: 0.25\n    odom_topic: {}")
CODE = ("src/tiny_base_node.cpp", 'declare_parameter<std::string>("odom_topic")')
AT_START = ("launch/tiny_base.launch.py", 'parameters=["config/tiny_base.yaml"]',
            'parameters=["config/tiny_base.yaml", {{"odom_topic": {}}}]')


def declared(default):
    return {"file": "tiny_base/src/tiny_base_node.cpp", "lines": [10, 10], "quote": default}


@pytest.mark.parametrize("checked", [None, "/tiny/cmd_vel"])
@pytest.mark.parametrize("default", [PLAIN, WRAPPED])
@pytest.mark.parametrize("change, value", [(IN_A_FILE, "wheel/odom"), (AT_START, '"wheel/odom"'), (AT_START, "some_name()")])
async def test_a_default_that_the_robot_changes_at_its_start_is_no_fact(tmp_path, monkeypatch, default, change, value, checked):
    """The models are asked what the code says when nobody changes a setting. Here somebody does."""
    read = read_with(tmp_path, monkeypatch, (*CODE, default), (*change[:2], change[2].format(value)))
    filled = await run(read, tmp_path, answers("odom", checked=checked, source=declared(default)))
    assert "odom_topic.topic" in {one["id"] for one in filled.facts["unclear"]}
    assert "odom_topic.topic" not in {one["id"] for one in filled.facts["facts"]} and filled.to_choose == []
    (gap,) = [one for one in filled.facts["gaps"] if ".set_elsewhere" in one["id"]]
    assert gap["about"] == "odom_topic.topic" and "odom_topic" in gap["text"] and shapes.check("facts", filled.facts)


@pytest.mark.parametrize("value, fact", [("wheel/odom", None), ("odom", "odom")])
@pytest.mark.parametrize("long", [
    'setting_or(this,\n        "odom_topic",\n        "odom")',
    'setting_or(this,\n        // 1) the name\n        "odom_topic",  // a) relative\n        // 2) the default :(\n        "odom")',
    'settings_or(this, {\n        {"odom_topic",\n         "odom"}})',
    'setting_or(this, "odom_topic", std::string{\n        "odom"})',
    'pick({"odom_topic", [](auto v) { return v; },\n        "odom"})'])
async def test_a_quote_of_the_last_line_of_a_call_still_shows_the_setting(tmp_path, monkeypatch, long, value, fact):
    """The name of the setting stands above the value that the models quote, and nowhere else."""
    read = read_with(tmp_path, monkeypatch, (*CODE, long), (CODE[0], "odom_topic_", "out_"), (*IN_A_FILE[:2], IN_A_FILE[2].format(value)))
    line = 10 + long.count("\n")
    filled = await run(read, tmp_path, answers("odom", source={**declared(long.rpartition("\n")[2]), "lines": [line, line]}, ident="out.topic"))
    assert next((one["value"] for one in filled.facts["facts"] if one["id"] == "out.topic"), None) == fact


@pytest.mark.parametrize("value, fact", [("wheel/odom", None), ("odom", "odom")])
async def test_a_quote_of_the_end_of_a_line_still_shows_the_setting(tmp_path, monkeypatch, value, fact):
    read = read_with(tmp_path, monkeypatch, (*CODE, WRAPPED), (CODE[0], "odom_topic_", "out_"), (*IN_A_FILE[:2], IN_A_FILE[2].format(value)))
    filled = await run(read, tmp_path, answers("odom", source=declared('"odom");'), ident="out.topic"))
    assert next((one["value"] for one in filled.facts["facts"] if one["id"] == "out.topic"), None) == fact


@pytest.mark.parametrize("value, fact", [("wheel/odom", None), ("odom", "odom")])
@pytest.mark.parametrize("before, quote, after", [
    ('out_ = has_parameter("odom_topic") ? get_parameter("odom_topic").as_string()', ': "odom";', ""),
    ('out_ = find_setting<std::string>("odom_topic")', '.value_or("odom");', ""),
    ('if (!get_parameter("odom_topic", out_))', 'out_ = "odom";', ""),
    ('if (!get_parameter("odom_topic", out_))\n{\n    warn("no name");', 'out_ = "odom";', "\n}"),
    ("", 'out_ = "odom";', '\n    get_parameter("odom_topic", out_);'),
    ("#ifdef SIM", 'out_ = setting_or(this, "sim_topic", "odom");', '\n#else\n    out_ = setting_or(this, "odom_topic", "odom");\n#endif')])
async def test_a_setting_that_stands_apart_from_its_default_still_counts(tmp_path, monkeypatch, before, quote, after, value, fact):
    read = read_with(tmp_path, monkeypatch, ("src/tiny_base_node.cpp", "odom_topic_ = declare_parameter<std::string>(\"odom_topic\");",
                                             f"{before}\n    {quote}{after}"),
                     (CODE[0], "odom_topic_", "out_"), (*IN_A_FILE[:2], IN_A_FILE[2].format(value)))
    line = 11 + before.count("\n")
    filled = await run(read, tmp_path, answers("odom", source={**declared(quote), "lines": [line, line]}, ident="out.topic"))
    assert next((one["value"] for one in filled.facts["facts"] if one["id"] == "out.topic"), None) == fact


async def test_another_setting_of_the_same_list_says_nothing_about_this_one(tmp_path, monkeypatch):
    both = 'settings_or(this, {\n        {"scan_topic", "scan"},\n        {"odom_topic", "odom"}})'
    read = read_with(tmp_path, monkeypatch, (*CODE, both), (CODE[0], "odom_topic_", "out_"),
                     (*IN_A_FILE[:2], IN_A_FILE[2].format("odom") + "\n    scan_topic: front/scan"))
    source = {**declared('{"odom_topic", "odom"}'), "lines": [12, 12]}
    filled = await run(read, tmp_path, answers("odom", source=source, ident="out.topic"))
    assert [one["value"] for one in filled.facts["facts"] if one["id"] == "out.topic"] == ["odom"]


@pytest.mark.parametrize("changes", [(), ((IN_A_FILE, "odom"),), ((AT_START, '"odom"'),)])
async def test_a_default_that_nobody_changes_is_a_fact(tmp_path, monkeypatch, changes):
    read = read_with(tmp_path, monkeypatch, (*CODE, WRAPPED), *((*change[:2], change[2].format(value)) for change, value in changes))
    filled = await run(read, tmp_path, answers("odom", source=declared(WRAPPED)))
    (fact,) = [one for one in filled.facts["facts"] if one["id"] == "odom_topic.topic"]
    assert fact["value"] == "odom"


@pytest.mark.parametrize("written, said, fact", [
    ("int dof_ = 6;", "6", 6), ("double dof_{0.25f};", "0.25", 0.25), ("bool dof_ = true;", "true", True),
    ("int dof_(-6);", "-6", -6), ("double dof_ = 1e-3;", "1e-3", 0.001), ("const int wheels_ = 4, dof_ = 6;", "6", 6),
    ('std::string dof_ = "6";', "6", "6"), ("int dof_ = axis6;  // 6 or 7", "6", None), ("int dof_ = six;", "6", None),
    # the value stands there, but it is not the value of this setting
    ("int dof_ = kDof;  // default: 6", "6", None), ("int dof_ = kDof;  /* was: 6, now in the header */", "6", None),
    ("bool dof_ = kSim;  // = true; on the robot", "true", None), ("bool dof_ = !true;", "true", None),
    ('std::string dof_ = kHelp + "joints (default: 6), at most 7";', "6", None), ("int dof_ = kSim ? 7 : 6;", "6", None),
    ("int dof_ = count_joints(6);", "6", None), ("int dof_ = std::max(kJoints, 6);", "6", None), ("int dof_ = -(6);", "6", None),
    ("double dof_ = 1.0 / 50.0;", "1.0", None), ("double dof_ = 2.0\n    * M_PI;", "2.0", None), ("int dof_ : 6;", "6", None),
    ("std::vector<double> dof_ = {0.3, 0.5};", "0.3", None), ("int dof_ = kDof, wheels_ = 4;", "4", None),
    ("int dof_ = kDof;  int wheels_ = 4;", "4", None), ("bool dof_ = 1;", "1", None),
    ("int dof_ = 6;\nvoid count() { dof_ = count_joints(); }", "6", None), ("int dof_ = 6;\n#else\nint dof_ = kDof;", "6", None),
    ("int dof_ = 6;\nvoid twice() { dof_ *= 2; }", "6", None), ("int dof_ = 6;\nvoid read() { dof_ = get_parameter(\"dof\").as_int(); }", "6", 6),
    ("int dof_ = 010;", "010", None), ("int dof_ = 1'000;", "1", None)])
async def test_a_setting_gets_the_sort_of_value_that_the_code_writes(tmp_path, monkeypatch, written, said, fact):
    """The parser does not know whether `dof_` is a number, so the question asks for a text."""
    read = read_with(tmp_path, monkeypatch, (CODE[0], "class TinyBase", f"{written}\nclass TinyBase"), (
        CODE[0], "    odom_topic_ =", '    declare_parameter("dof", dof_);\n    odom_topic_ ='))
    lines = (read.cleaned.folders["code1"] / f"tiny_base/{CODE[0]}").read_text("utf-8").split("\n")
    written = written.partition("\n")[0]  # a model may leave the rest of the statement out
    line = lines.index(written) + 1
    filled = await run(read, tmp_path, answers(said, ident="dof.parameter", source={
        "file": f"tiny_base/{CODE[0]}", "lines": [line, line], "quote": written}))
    found = [one["value"] for one in filled.facts["facts"] if one["id"] == "dof.parameter"]
    assert found == ([] if fact is None else [fact]) and [type(one) for one in found] == ([] if fact is None else [type(fact)])
    assert shapes.check("facts", filled.facts)


@pytest.mark.parametrize("line, said, typed", [
    ("self.dof = 6  # joints", "6", 6), ("self.dof: bool = True", "True", True), ("self.dof = 7 // 2", "7", "7"),
    ("self.dof = 6 if real else 7", "6", "6"), ("other.dof = 6", "6", "6"), ("self.dof = kDof  # = 6", "6", "6"),
    ("'''\nself.dof = 6\n'''", "6", "6")])
def test_a_value_in_python_counts_only_when_it_is_the_whole_right_side(tmp_path, line, said, typed):
    (tmp_path / "node.py").write_text(f'{line}\nself.declare_parameter("dof", self.dof)\n', "utf-8")
    end = line.count("\n") + 1
    asked = {"source": {"file": "node.py", "lines": [end + 1] * 2, "quote": 'self.declare_parameter("dof", self.dof)'}}
    answer = {"value": said, "sources": [{"file": "node.py", "lines": [1, end], "quote": line}]}
    got = fill_gaps._typed(answer, asked, tmp_path)["value"]
    assert got == typed and type(got) is type(typed)


@pytest.mark.parametrize("given, code, typed", [
    ("dof_", "int dof_ = 6;", 6), ("dof_, about", "int dof_ = 6;", 6), ("-dof_", "int dof_ = 6;", "6"), ("2 * dof_", "int dof_ = 6;", "6"),
    ("in_radians(dof_)", "int dof_ = 6;", "6"), ("std::max(4, dof_)", "int dof_ = 6;", "6"), ("config_.dof", "int dof = 6;", "6"),
    ("dof_", "int dof_ = std::max(int(6), kJoints);", "6"), ("dof_", 'auto help = R"(say "\nint dof_ = 6;\n)";', "6")])
def test_a_number_counts_only_when_the_setting_takes_the_variable_as_it_is(tmp_path, given, code, typed):
    (tmp_path / "node.cpp").write_text(f'{code}\ndeclare_parameter<int>("dof", {given});\n', "utf-8")
    line = code.count("\n") + 2
    asked = {"source": {"file": "node.cpp", "lines": [line, line], "quote": "made up"}}
    got = fill_gaps._typed({"value": "6", "sources": [{"file": "node.cpp", "lines": [1, line - 1], "quote": code}]}, asked, tmp_path)["value"]
    assert got == typed and type(got) is type(typed)


@pytest.mark.parametrize("text", ["/* " * 60000, "x" * 20000, "a." * 10000, "1" * 20000])
def test_an_odd_file_does_not_hold_up_the_reading(tmp_path, text):
    (tmp_path / "node.cpp").write_text(f'{text}\nint dof_ = 6;\n', "utf-8")
    source, begun = {"file": "node.cpp", "lines": [2, 2], "quote": "int dof_ = 6;"}, time.monotonic()
    fill_gaps._typed({"value": "6", "sources": [source]}, {"source": source}, tmp_path)
    assert time.monotonic() - begun < 2


async def test_two_models_that_read_different_numbers_leave_a_number_to_choose(tmp_path, monkeypatch):
    read = read_with(tmp_path, monkeypatch, (CODE[0], "class TinyBase", "int dof_ = 6;\nvoid grow() { dof_ = 7; }\nclass TinyBase"), (
        CODE[0], "    odom_topic_ =", '    declare_parameter("dof", dof_);\n    odom_topic_ ='))
    line = (read.cleaned.folders["code1"] / f"tiny_base/{CODE[0]}").read_text("utf-8").split("\n").index("int dof_ = 6;") + 1
    filled = await run(read, tmp_path, answers("6", checked="7", ident="dof.parameter", source={
        "file": f"tiny_base/{CODE[0]}", "lines": [line, line], "quote": "int dof_ = 6;"}))
    choice, = filled.to_choose
    assert choice["values"] == [6, 7]


@pytest.mark.parametrize("given, changed", [("true", None), ("false", "publish_odom")])
def test_a_condition_that_a_parameter_file_turns_off_does_not_hold(tmp_path, monkeypatch, given, changed):
    read = read_with(tmp_path, monkeypatch, (*IN_A_FILE[:2], f"max_speed: 0.25\n    publish_odom: {given}"))
    place = {"kind": "code_line", "input": "code1", "file": "tiny_base/src/tiny_base_node.cpp", "lines": [13, 13]}
    asked = {"id": "if_publish_odom.parameter", "package": "tiny_base", "source": place | {"quote": "if (publish_odom_) {"}}
    answer = {"value": True, "sources": [place | {"quote": 'setting_or(this, "publish_odom", true)'}]}
    behind = fill_gaps._behind(asked, answer, (), lambda name: feeds.pieces(read.cleaned.folders["code1"] / name))
    assert fill_gaps._changed(read.facts, asked, answer, behind) == changed


@pytest.mark.parametrize("change", [{"id": "battery_topic.topic"}, {"id": "bms_low_v.parameter"}, {"question": "Which value does the setting packBMSVolt have?"}, {"message_type": "tiny_msgs/msg/BmsState"}, {"message_type": "sensor_msgs/msg/BatteryState"}])
async def test_no_model_is_asked_about_the_battery(read, tmp_path, change):
    """AGENTS.md: no program reads battery data."""
    read.facts["unclear"].append(read.facts["unclear"][0] | {"id": "made_up.topic"} | change)
    asked = []

    def answer(body):
        asked.append(body["messages"][-1]["content"])
        return answers("/cmd_vel")(body)

    await run(read, tmp_path, answer)
    assert asked and not [one for one in asked if change.get("id", "made_up.topic") in one]


async def test_private_code_reaches_no_model(read, tmp_path):
    calls = []
    filled = await run(read, tmp_path, answers("/cmd_vel", calls=calls), public=())
    assert calls == [] and filled.facts == read.facts


def test_a_settled_entry_holds_nobody_and_a_false_condition_stays():
    entry = {"id": "a.topic", "hangs_on": ["x.parameter", "y.parameter"]}
    assert fill_gaps._free(entry, {"x.parameter": 1}) == {"id": "a.topic", "hangs_on": ["y.parameter"]}
    assert fill_gaps._free(entry, {"x.parameter": 1, "y.parameter": 1}) == {"id": "a.topic"}


async def test_every_asked_spot_is_settled_disagreed_or_marked_not_found(read, tmp_path):
    asked = {one["id"] for one in read.facts["unclear"]}
    filled = await run(read, tmp_path, answers("/cmd_vel"))
    assert asked == {"odom_topic.topic"} | set(filled.not_found)


async def test_what_a_parser_could_not_even_name_is_not_asked(read, tmp_path):
    other = read.facts["unclear"][0] | {"id": "made_up.parameter", "why": "other", "question": "What is `NOT_A_PARAM`?"}
    read.facts["unclear"].append(other)
    filled = await run(read, tmp_path, answers("/cmd_vel"))
    assert "made_up.parameter" in {one["id"] for one in filled.facts["unclear"]}
    assert "made_up.parameter" not in filled.not_found


async def test_a_known_value_that_also_stands_in_a_private_file_is_not_shown(read, tmp_path):
    """The code is public, the name that it uses comes from a parameter file that is not."""
    secret, asked = "/plant_seven/cmd_vel", []
    fact = next(one for one in read.facts["facts"] if one["kind"] == "topic" and "cmd_vel" in str(one["value"]))
    read.facts["inputs"].append({"id": "param_file1", "kind": "param_file", "path": "robot.yaml",
                                 "content_hash": "sha256:" + "5" * 64})
    fact["value"] = secret
    fact["sources"].append({"kind": "param_file", "input": "param_file1", "file": "robot.yaml", "lines": [3, 3],
                            "quote": f"command_topic: {secret}"})

    def answer(body):
        asked.append(body["messages"][-1]["content"])
        return answers("/cmd_vel")(body)

    await run(read, tmp_path, answer)
    assert asked and not [text for text in asked if secret in text]
