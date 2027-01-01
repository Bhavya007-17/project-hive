"""The hash over the library: the same on both systems, and another one after every change."""

from hive_composer.library import freeze


def put(folder, content: bytes, name: str = "bricks/base.yaml"):
    (folder / name).parent.mkdir(parents=True, exist_ok=True)
    (folder / name).write_bytes(content)
    return freeze.whole(freeze.files(folder))


def test_line_ends_and_the_files_of_python_do_not_count(tmp_path):
    first = put(tmp_path, b"a: 1\nb: 2\n")
    assert put(tmp_path, b"a: 1\r\nb: 2\r\n") == first
    put(tmp_path, b"compiled", "__pycache__/freeze.cpython-312.pyc")
    assert freeze.whole(freeze.files(tmp_path)) == first


def test_a_changed_a_new_and_a_renamed_file_give_another_hash(tmp_path):
    first = put(tmp_path, b"a: 1\n")
    changed = put(tmp_path, b"a: 2\n")
    more = put(tmp_path, b"c: 3\n", "modules/arm.yaml")
    (tmp_path / "modules/arm.yaml").rename(tmp_path / "modules/view.yaml")
    assert len({first, changed, more, freeze.whole(freeze.files(tmp_path))}) == 4
