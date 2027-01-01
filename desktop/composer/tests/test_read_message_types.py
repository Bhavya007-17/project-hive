"""The message type of a call that writes only a short name for it: what a file includes says which one is meant."""

import pytest

from hive_composer.read import check_quotes, facts, parse
from hive_composer.read.intake import Intake, Taken

PACKAGE = '<package format="3"><name>{}</name><version>1.0.0</version><license>MIT</license></package>\n'
LONG = "using Go = std_srvs::srv::Trigger;\n"
CALL = '#include "own/a.hpp"\nnamespace own {\nOwn::Own() : Node("own") {\n  server_ = create_service<Go>("go", cb);\n}\n}\n'
TRIGGER, SET_BOOL = "std_srvs/srv/Trigger", "std_srvs/srv/SetBool"


def header(inside: str = "", before: str = "", top: str = "", base: str = "rclcpp::Node") -> str:
    return f"#pragma once\n{top}namespace own {{\n{before}class Own : public {base} {{\n public:\n  Own();\n {inside}}};\n}}\n"


def types(folder, files) -> dict[str, str]:
    """The name of each service with its type, or with "?" where the type stays open."""
    packages = {name.partition("/")[0] for name in files}
    for name, content in {**{f"{one}/package.xml": PACKAGE.format(one) for one in packages}, **files}.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(content, encoding="utf-8")
    taken = Intake("rover-01", (Taken("code1", "code", ".", "sha256:" + "0" * 64),), (), (), ())
    built = check_quotes.verify(facts.build(parse.read_folder(folder), taken, "Rover"), {"code1": folder})
    asked = {gap["text"].split()[6]: "?" for gap in built["gaps"] if gap["text"].startswith("The message type of the service")}
    return asked | {one["value"]: one["message_type"] for one in built["facts"] if one["kind"] == "service"}


CPP, HPP = "own/src/a.cpp", "own/include/own/a.hpp"
NAMED = CALL.replace("<Go>", "<Trigger>")
KNOWN = {
    "in the class": {HPP: header(LONG)},
    "in front of the class": {HPP: header(before=LONG)},
    "at the top of the header": {HPP: header(top=LONG)},
    "as a typedef": {HPP: header("typedef std_srvs::srv::Trigger Go;\n")},
    "two headers further": {HPP: header(top='#include "own/b.hpp"\n'), "own/include/own/b.hpp": "namespace own {\n" + LONG + "}\n"},
    "in the header of another package": {HPP: header(top='#include "base/b.hpp"\n'), "base/include/base/b.hpp": LONG},
    "in the class that it is made from": {HPP: header(top='#include "base/b.hpp"\n', base="base::Base"),
                                          "base/include/base/b.hpp": "namespace base {\nclass Base : public rclcpp::Node {\n protected:\n" + LONG + "};\n}\n"},
    "a short name for a short name": {HPP: header("using Go = Trigger;\n", before="using std_srvs::srv::Trigger;\n")},
    "in the class, and another one around it": {HPP: header(LONG, top="using Go = std_srvs::srv::SetBool;\n")},
    "a using line for the one name": {HPP: header(top="using std_srvs::srv::Trigger;\n"), CPP: NAMED},
    "a using line for all, and the header brings it": {HPP: header(top="#include <std_srvs/srv/trigger.hpp>\n"),
                                                       CPP: NAMED.replace("namespace", "using namespace std_srvs::srv;\nnamespace", 1)},
    "all of it in the header": {HPP: header(top="#include <std_srvs/srv/trigger.hpp>\nusing namespace std_srvs::srv;\n"), CPP: NAMED},
    "a short name for the namespace": {HPP: header(before="namespace kinds = std_srvs::srv;\n"), CPP: NAMED.replace("<Tr", "<kinds::Tr")},
    "a short name for the package": {HPP: header(top="namespace kinds = std_srvs;\n"), CPP: NAMED.replace("<Tr", "<kinds::srv::Tr")},
    "the package is the namespace": {HPP: header(top="#include <own/srv/trigger.hpp>\n"), CPP: NAMED.replace("<Tr", "<srv::Tr")},
    "the package is a used namespace": {HPP: header(top="#include <std_srvs/srv/trigger.hpp>\nusing namespace std_srvs;\n"),
                                        CPP: NAMED.replace("<Tr", "<srv::Tr")},
}


@pytest.mark.parametrize("files", KNOWN.values(), ids=KNOWN)
def test_a_header_that_the_file_includes_says_what_a_short_name_means(tmp_path, files):
    found = types(tmp_path, {CPP: CALL, **files})
    assert found == {"go": "own/srv/Trigger" if files is KNOWN["the package is the namespace"] else TRIGGER}


OPEN = {
    "nobody says it": {HPP: header()},
    "another class has the name": {HPP: header(before="class Other {\n" + LONG + "};\n")},
    "another namespace has the name": {HPP: header(top="namespace other {\n" + LONG + "}\n")},
    "the header is not included": {HPP: header(), "own/include/own/b.hpp": LONG},
    "the header is not there": {"own/include/own/b.hpp": LONG},
    "the preprocessor chooses": {HPP: header("#ifdef OLD\n" + LONG + "#else\nusing Go = std_srvs::srv::SetBool;\n#endif\n")},
    "a using line for all, and nobody brings it": {HPP: header(), CPP: NAMED.replace("namespace", "using namespace std_srvs::srv;\nnamespace", 1)},
    "two packages have it": {HPP: header(top="#include <std_srvs/srv/trigger.hpp>\n#include <own/srv/trigger.hpp>\nusing namespace std_srvs::srv;\n"
                                             "using namespace own::srv;\n"), CPP: NAMED},
    "a name that means itself": {HPP: header("using Go = Go;\n")},
}


@pytest.mark.parametrize("files", OPEN.values(), ids=OPEN)
def test_a_short_name_that_is_not_settled_stays_open(tmp_path, files):
    assert types(tmp_path, {CPP: CALL, **files}) == {"go": "?"}


def test_two_classes_of_one_file_each_have_their_own_short_name(tmp_path):
    one = 'class {0} : public rclcpp::Node {{\n using Go = std_srvs::srv::{1};\n {0}() : Node("n") {{ s_ = create_service<Go>("{2}", cb); }}\n}};\n'
    found = types(tmp_path, {CPP: "#include <rclcpp/rclcpp.hpp>\n" + one.format("A", "Trigger", "a") + one.format("B", "SetBool", "b")})
    assert found == {"a": TRIGGER, "b": SET_BOOL}


def test_a_function_that_is_given_the_short_name_of_a_header_makes_that_type(tmp_path):
    made = ('#include "own/a.hpp"\nnamespace own {\ntemplate <typename T> void Own::offer(const std::string & name) { s_ = create_service<T>(name, cb); }\n'
            'Own::Own() : Node("own") { offer<Go>("go"); }\n}\n')
    assert types(tmp_path, {CPP: made, HPP: header(LONG + "  template <typename T> void offer(const std::string & name);\n")}) == {"go": TRIGGER}
