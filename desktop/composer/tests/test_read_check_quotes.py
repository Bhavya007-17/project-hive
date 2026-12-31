"""Changing one letter of a quoted line makes the check fail."""

from pathlib import Path

import pytest

import hive_models.clean_copy
from hive_composer.read import check_quotes, pipeline
from hive_composer.read.code import File

TINY = Path(__file__).parent / "shapes/tiny_robot"


@pytest.fixture
def no_scanner(monkeypatch):
    monkeypatch.setattr(hive_models.clean_copy, "scan", lambda program, folder: [])


def run(tmp_path, source):
    def fetch(repo, commit, folder):
        for file in source.rglob("*"):
            if file.is_file():
                (folder / file.relative_to(source)).parent.mkdir(parents=True, exist_ok=True)
                (folder / file.relative_to(source)).write_bytes(file.read_bytes())

    message = {"schema": "hive.intake/v1", "robot_id": "rover-01", "not_provided": ["deploy_config"], "by": "Tester",
               "inputs": [{"kind": "code", "repo": "https://example.org/made-up/r", "commit": "1" * 40, "path": "."}]}
    return pipeline.read(message, tmp_path, Path("betterleaks"), "Tiny Base", fetcher=fetch)


def sources(facts):
    for one in facts["facts"] + facts["unclear"]:
        yield one, one.get("sources", [one.get("source")])[0]


def test_every_quote_of_the_tiny_robot_stands(tmp_path, no_scanner):
    read = run(tmp_path, TINY)
    assert [check_quotes.problem(source, read.cleaned.folders) for _, source in sources(read.facts)] == [
        "" for _ in sources(read.facts)]
    assert check_quotes.verify(read.facts, read.cleaned.folders) == read.facts


def test_one_changed_letter_makes_the_check_fail(tmp_path, no_scanner):
    read = run(tmp_path, TINY)
    path = read.cleaned.folders["code1"] / "tiny_base/src/tiny_base_node.cpp"
    path.chmod(0o644)
    path.write_bytes(path.read_bytes().replace(b'"/cmd_vel"', b'"/cmd_vez"'))
    topic, = [one for one in read.facts["facts"] if one["value"] == "/cmd_vel"]
    assert "does not stand" in check_quotes.problem(topic["sources"][0], read.cleaned.folders)
    checked = check_quotes.verify(read.facts, read.cleaned.folders)
    assert topic["id"] not in {one["id"] for one in checked["facts"]}
    assert any(topic["id"] in gap["text"] for gap in checked["gaps"])


def test_a_quote_over_the_limit_is_cut_between_words():
    line = "value = " + "abcdefgh " * 60
    source = File("code1", "a.py", line.encode()).source(1)
    assert len(source["quote"]) <= 400 and line.startswith(source["quote"]) and source["quote"].endswith(" ")


def test_what_hangs_on_an_entry_with_a_wrong_quote_goes_with_it(tmp_path, no_scanner):
    read = run(tmp_path, TINY)
    first = next(one for one in read.facts["facts"] if one["kind"] == "topic")
    wrong = {"id": "made.up", "kind": "parameter", "why": "condition", "question": "Is it on?", "value_type": "bool",
             "source": first["sources"][0] | {"quote": "no such line"}}
    facts = read.facts | {"unclear": read.facts["unclear"] + [wrong], "facts": [
        one | {"hangs_on": ["made.up"], "status": "unconfirmed"} if one is first else one for one in read.facts["facts"]]}
    checked = check_quotes.verify(facts, read.cleaned.folders)
    assert first["id"] not in {one["id"] for one in checked["facts"]}  # without its condition it would look certain


def test_a_wrong_quote_of_a_package_drops_the_package_only(tmp_path, no_scanner):
    read = run(tmp_path, TINY)
    package = read.facts["packages"][0]
    wrong = package | {"source": package["source"] | {"quote": "no such line"}}
    checked = check_quotes.verify(read.facts | {"packages": [wrong]}, read.cleaned.folders)
    assert not checked["packages"]
    assert [len(checked[key]) for key in ("facts", "launch_nodes", "unclear")] == [
        len(read.facts[key]) for key in ("facts", "launch_nodes", "unclear")]


def test_a_topic_whose_quote_does_not_show_its_name_is_no_fact(tmp_path, no_scanner):
    read = run(tmp_path, TINY)
    topic, = [one for one in read.facts["facts"] if one["value"] == "/cmd_vel"]
    lying = [one | {"value": "/stop"} if one is topic else one for one in read.facts["facts"]]
    checked = check_quotes.verify(read.facts | {"facts": lying}, read.cleaned.folders)
    assert topic["id"] not in {one["id"] for one in checked["facts"]}
