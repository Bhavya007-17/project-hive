"""Shows that the folder is set up. Put your own tests beside this file."""

import tree_sitter_cpp
import tree_sitter_python
import yaml
from lxml import etree
from tree_sitter import Language, Parser

import hive_composer
from hive_common import pages


def test_everything_can_be_imported():
    assert hive_composer.__doc__ and etree and yaml
    assert (pages.FOLDER / "onboarding/intake.schema.json").is_file()


def test_both_languages_can_be_parsed():
    for language, code in (
        (tree_sitter_cpp, b"int main() { return 0; }"),
        (tree_sitter_python, b"def main():\n    return 0\n"),
    ):
        tree = Parser(Language(language.language())).parse(code)
        assert not tree.root_node.has_error
