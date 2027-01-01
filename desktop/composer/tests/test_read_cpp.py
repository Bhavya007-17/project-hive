"""Words of C++ that are easy to read wrongly: a number that is read wrongly counts as confirmed, and nobody asks."""

import pytest

from hive_composer.read import parse


def declared(folder, word):
    (folder / "n.cpp").write_text(f'void f() {{ declare_parameter("x", {word}); }}\n', encoding="utf-8")
    one, = parse.read_folder(folder).interfaces
    return one.default


@pytest.mark.parametrize("word, value", [
    ("0x4F", 79), ("0x1F", 31), ("0xFF", 255), ("0XfF", 255), ("0xF", 15), ("-0x1F", -31), ("- 0x1F", -31), ("-010", -8), ("+5", 5), ("-.5f", -0.5), ("0xFFu", 255), ("0x1FUL", 31), ("0x1Full", 31),
    ("1'000", 1000), ("0x7F'FF", 32767), ("1'000.5f", 1000.5), ("010", 8), ("0'17", 15), ("00", 0), ("0", 0), ("0b101", 5), ("0B11u", 3),
    *((f"12{end}", 12) for end in "u U l L ul uL Ul UL lu LU ll LL ull uLL Ull ULL llu LLU z Z uz UZ zu".split()),
    ("1.5f", 1.5), ("1.5F", 1.5), ("1.5l", 1.5), ("1.5L", 1.5), ("2.f", 2.0), (".5f", 0.5), ("1e3", 1000.0), ("1E-3f", 0.001), ("010.5", 10.5),
    ("0x1p3", 8.0), ("0x1.8p1", 3.0), ("0x1.8P+1f", 3.0), ("0x.8p0", 0.5), ("0xFp-1L", 7.5),
])
def test_a_number_is_what_cpp_makes_of_it(tmp_path, word, value):
    found = declared(tmp_path, word)
    assert found == value and type(found) is type(value)


@pytest.mark.parametrize("word", ["09", "1f", "0b12", "0x", "12uu", "12lL", "1.5u", "0x1.8", "1_000", "1j", "0o17", "0xFFg", "100ms", "1.0f16", "1e999", "0x1p9999", "9" * 5000])
def test_a_word_that_is_no_number_in_cpp_stays_unread(tmp_path, word):
    assert declared(tmp_path, word) is None


@pytest.mark.parametrize("word, name", [
    ('std::string("scan")', "scan"), ('std::string{"scan"}', "scan"), ('std::string( /* the lidar */ "scan" )', "scan"),
    ('std::string("scan", 2)', ""), ("std::string(3, 'a')", ""), ('std::string("a") + side', ""), ("std::string{side}", ""),
    ('std::string{"a", "b"}', ""), ('own::string("scan")', ""), ('std::string_view("scan")', ""),
])
def test_a_plain_text_made_into_a_string_is_that_text(tmp_path, word, name):
    (tmp_path / "n.cpp").write_text(f"void f() {{ create_publisher<std_msgs::msg::Bool>({word}, 1); }}\n", encoding="utf-8")
    found = parse.read_folder(tmp_path)
    one, = found.interfaces
    assert one.name == name and len(found.unclear) == (not name)


@pytest.mark.parametrize("word, value", [
    ("std::string()", ""), ("std::string{}", ""), ('rclcpp::ParameterValue(std::string("slow"))', "slow"), ("std::string{5}", None)])
def test_a_string_as_a_default(tmp_path, word, value):
    assert declared(tmp_path, word) == value


@pytest.mark.parametrize("text", ['L"wide"', 'u8"eight"', r'"\N"'])
def test_a_text_that_only_cpp_knows_ends_nothing(tmp_path, text):
    (tmp_path / "a.hpp").write_text(f"const auto * NAME = {text};\n", encoding="utf-8")
    assert declared(tmp_path, text) is None
