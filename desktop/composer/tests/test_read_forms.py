"""The search for a value in every form it can be written in: what it finds, what it leaves, and that no file makes it slow."""

import time

import pytest
from hive_composer.read import forms


@pytest.mark.parametrize("text, left", [
    ("a: ab1&cd/ef, b", "a: *, b"),
    ("a: ab1&amp;cd&#47;ef, b", "a: *, b"),
    ("a: ab1%26cd%2Fef, b", "a: *, b"),
    (r'a: ab1\&cd\\\/ef\", b', r'a: *\", b'),
    (r"a: ab1\x26cd\u002fef ab1&cd/ef", "a: * *"),
    ("a: ab1%25252526cd/ef&amp;x", "a: *&amp;x"),
    ("&speed; ab1&cd/ef &speed;", "&speed; * &speed;"),
    ("ab1&cd/e f", "ab1&cd/e f"),
    ("ab1&cd%2ef", "ab1&cd%2ef"),
    (r"a: ab1\046cd\\057ef, b", "a: *, b"),
])
def test_only_the_value_is_found(text, left):
    for start, end in reversed(forms.places(text, forms.plain_values(["ab1&cd/ef"]))):
        text = text[:start] + "*" + text[end:]
    assert text == left


def test_a_word_of_the_code_with_an_and_sign_before_it():
    assert forms.places("a&amp;speed;12", forms.plain_values(["a&speed;12"])) == [(0, 14)]


@pytest.mark.parametrize("text", ["it''s7%of$9{x}", 'it\'\\\'\'s7%of$9{x}', "it's7%%of$9{x}", "it's7%of$$9{x}", "it's7%of$9{{x}}", "it's7%%25of$9{x}"])
def test_a_sign_that_is_written_twice(text):
    assert forms.places(f"a {text} b", forms.plain_values(["it's7%of$9{x}"])) == [(2, 2 + len(text))]


def test_two_values_that_overlap_are_one_place():
    assert forms.places("x ab1cd2ef3gh4 y", ("ab1cd2ef3", "cd2ef3gh4")) == [(2, 14)]


def test_a_value_that_is_a_plain_word_in_its_plain_form_is_not_searched():
    assert forms.plain_values(["p&#97;ssword", "John&#39;s", "a&amp;b12"]) == ()


BACK = "\\"
VALUES = {"backslashes": "abcdefg1" + BACK * 40 + "x", "and signs": "abcdefg1" + "&" * 40 + "x", "per cent": "abcdefg1" + "%25" * 40 + "x",
          "a backslash after each sign": BACK.join("abcdefg1" * 5), "plain": "abcdefg1"}
TEXTS = {"backslashes": "abcdefg1" + BACK * 10**6 + "y", "backslash and x": "g1" + (BACK + "x5c") * 250_000, "amp": "abcdefg1&" + "amp;" * 250_000,
         "and signs": "abcdefg1" + "&amp;" * 200_000, "25": "abcdefg1%" + "25" * 500_000 + "z",
         "%25": "abcdefg1" + "%25" * 330_000, "%5c": "g1" + "%5c" * 330_000,
         "zeros": "&#" + "0" * 10**6, "and zeros": "&#x0" * 250_000, "the value itself": "abcdefg1" * 125_000, "names": "&" + "a" * 10**6,
         "bytes": "\xc3\xbc" * 500_000, "signs twice": "''%%$$" * 160_000,
         "octal": "\\\\047" * 200_000, "per cent signs": "abcdefg1" + "%" * 10**6}


@pytest.mark.parametrize("text", TEXTS)
def test_no_file_makes_the_search_slow(text):
    """1 MB each. A pattern that grew with the value took 20 s for a line of 70 signs."""
    values = forms.plain_values(VALUES.values())
    start = time.process_time()
    forms.places(TEXTS[text], values)
    assert time.process_time() - start < 1
