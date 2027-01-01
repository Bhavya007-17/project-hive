"""The hash of the matcher's half covers every file that can change a fact, a level or a grant."""

import shutil

from hive_composer.match import freeze


def copy(tmp_path):
    shutil.copytree(freeze.PACKAGE, tmp_path / "p", ignore=shutil.ignore_patterns("__pycache__"))
    return tmp_path / "p"


def test_a_change_in_any_part_changes_the_hash(tmp_path):
    folder = copy(tmp_path)
    before = freeze.files(folder)
    for name in ("read/facts.py", "describe/startup.py", "match/meaning.py", "level.py", "configure.py", "outputs/agent_package.py"):
        place = folder / name
        place.write_bytes(place.read_bytes() + b"\n# changed\n")
        after = freeze.files(folder)
        assert [one for one in after if after[one] != before[one]] == [name]
        before = after


def test_a_new_file_counts_and_the_service_does_not(tmp_path):
    folder = copy(tmp_path)
    before = freeze.files(folder)
    (folder / "service" / "routes.py").write_text("x = 1\n", encoding="utf-8")
    assert freeze.files(folder) == before
    (folder / "match" / "new.py").write_text("x = 1\n", encoding="utf-8")
    assert freeze.files(folder).keys() - before.keys() == {"match/new.py"}


def test_every_part_of_the_composer_is_either_in_it_or_named_as_left_out():
    parts = {one.name for one in freeze.PACKAGE.iterdir() if one.name != "__pycache__"}
    assert parts == {one.partition("/")[0] for one in freeze.FROZEN} | freeze.LEFT_OUT
