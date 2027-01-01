import subprocess

from hive_composer import library
from hive_composer.library import clones


def made_up_origin(folder):
    """A made-up repository with two commits; returns the first one."""
    folder.mkdir()

    def git(*args):
        command = ["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
        return subprocess.run([*command, *args], check=True, capture_output=True, text=True).stdout

    git("init", "--quiet")
    (folder / "LICENSE").write_bytes(b"Apache License\nVersion 2.0\n")
    (folder / "a.yaml").write_bytes(b"speed: 1\n")
    git("add", ".")
    git("commit", "--quiet", "-m", "one")
    first = git("rev-parse", "HEAD").strip()
    (folder / "a.yaml").write_bytes(b"speed: 2\n")
    git("commit", "--quiet", "-am", "two")
    git("config", "uploadpack.allowAnySHA1InWant", "true")
    return first


def test_fetches_the_pinned_commit_and_not_the_newest(tmp_path):
    (tmp_path / "owner").mkdir()
    first = made_up_origin(tmp_path / "owner" / "base")
    source = {"repo": (tmp_path / "owner" / "base").as_uri(), "commit": first, "license": "Apache-2.0"}
    ok, line = clones.report_line(source, tmp_path / "work")
    assert ok, line
    assert (tmp_path / "work" / "owner__base" / "a.yaml").read_bytes() == b"speed: 1\n"
    assert first in line and "LICENSE=Apache-2.0" in line
    assert clones.report_line(source, tmp_path / "work")[0], "a second run must pass too"


def test_an_unknown_commit_fails_loudly(tmp_path):
    (tmp_path / "owner").mkdir()
    made_up_origin(tmp_path / "owner" / "base")
    source = {"repo": (tmp_path / "owner" / "base").as_uri(), "commit": "0" * 40, "license": "x"}
    ok, line = clones.report_line(source, tmp_path / "work")
    assert not ok and line.startswith("FAILED")


def test_the_sources_are_pinned_and_licensed():
    listed = clones.sources()
    assert len(listed) == 47
    assert all(len(s["commit"]) == 40 and s["license"] for s in listed)
    assert len({clones.folder_name(s["repo"]) for s in listed}) == len(listed)


def test_every_line_that_a_brick_names_is_in_a_pinned_repository():
    pinned = {(one["repo"], one["commit"]) for part in clones.PARTS for one in clones.sources(part=part)}
    for brick in library.load(drafts=True).bricks.values():
        for where in [*brick["seen_in"], *([brick["endpoint"]["source"]] if "endpoint" in brick else [])]:
            assert (where["repository"], where["commit"]) in pinned, brick["id"]
