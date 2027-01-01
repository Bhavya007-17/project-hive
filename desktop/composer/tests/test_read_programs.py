"""Which files a program is made of, as CMake files say it. What a file does not settle is a gap, and never a guess."""

import time

import pytest

from hive_composer.describe import startup
from hive_composer.read import facts, parse
from hive_composer.read.intake import Intake, Taken


def read(folder, cmake, **files):
    for name, text in {"package.xml": "<package><name>p</name><version>1</version></package>\n", "CMakeLists.txt": cmake,
                       **files}.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text, encoding="utf-8")
    return parse.read_folder(folder)


def programs(found):
    return {name: sorted(files) for _, name, files, _ in found.programs}


def said(found):
    return [one for one in found.gaps if one["id"].startswith("program")]


NODE = ('#include <rclcpp/rclcpp.hpp>\nOwn::Own() : Node("own") {\n'
        '  pub_ = create_publisher<std_msgs::msg::Bool>("ready", 10);\n}\n')
LAUNCH = ('ComposableNodeContainer(package="rclcpp_components", executable="component_container", name="all",\n'
          '    composable_node_descriptions=[ComposableNode(package="p", plugin="p::Own", name="own")])\n')


@pytest.mark.parametrize("register", ['rclcpp_components_register_node(own\n  PLUGIN "p::Own"\n  EXECUTABLE own_node)\n',
                                      'rclcpp_components_register_nodes(own "p::Other" "p::Own")\n',
                                      'rclcpp_components_register_nodes(own "${PROJECT_NAME}::Own" RESOURCE_INDEX mine)\n'])
def test_a_component_that_a_launch_file_loads_leads_to_its_files(tmp_path, register):
    found = read(tmp_path, f"add_library(own SHARED src/own.cpp)\n{register}", **{"src/own.cpp": NODE, "launch/a.launch.py": LAUNCH})
    assert programs(found)["p::Own"] == ["src/own.cpp"]
    assert not {"RESOURCE_INDEX", "mine", "PLUGIN", "own"} & set(programs(found)) and not said(found)
    built = facts.build(found, Intake("rover-01", (Taken("code1", "code", ".", "sha256:" + "0" * 64),), (), (), ()), "Rover")
    topic, = (one for one in built["facts"] if one["kind"] == "topic")
    assert [(one["what"], one["program"]) for one in startup.nodes_of(built, topic)] == [("component", "p::Own")]


def test_the_automatic_forms_take_the_same_words_and_link_the_libraries_made_before(tmp_path):
    found = read(tmp_path, "ament_auto_add_library(core SHARED src/core.cpp)\nament_auto_add_executable(drive src/drive.cpp)\n"
                           "ament_auto_add_executable(alone src/alone.cpp NO_TARGET_LINK_LIBRARIES)\n"
                           "ament_auto_add_library(late src/late.cpp)\nadd_executable(plain src/plain.cpp)\n")
    assert programs(found) == {"drive": ["src/core.cpp", "src/drive.cpp"], "alone": ["src/alone.cpp"], "plain": ["src/plain.cpp"]}
    assert not said(found)


@pytest.mark.parametrize("cmake, files", [
    ("set(NAME drive)\nadd_executable(${NAME} src/a.cpp)", ["src/a.cpp"]),
    ("set(NAME drive)\nset(FILES src/${NAME}.cpp # the main file (old)\n  src/b.cpp)\nadd_executable(drive ${FILES})", ["src/b.cpp", "src/drive.cpp"]),
    ('set(FILES "src/a.cpp;src/b.cpp")\nadd_executable(drive ${FILES})', ["src/a.cpp", "src/b.cpp"]),
    ("project(drive)\nset(${PROJECT_NAME}_FILES src/a.cpp)\nadd_executable(${PROJECT_NAME} ${${PROJECT_NAME}_FILES})", ["src/a.cpp"]),
    ("set(PROJECT_NAME drive)\nproject(${PROJECT_NAME} CXX)\nadd_executable(${PROJECT_NAME} src/a.cpp)", ["src/a.cpp"]),
    ("set(NAME drive)\nif(NAME)\n  message(STATUS NAME)\nendif()\nadd_executable(${NAME} src/a.cpp)", ["src/a.cpp"]),
    ("project(p)\nadd_executable(drive ${CMAKE_CURRENT_SOURCE_DIR}/src/a.cpp ${PROJECT_SOURCE_DIR}/src/b.cpp ./src/c.cpp)",
     ["src/a.cpp", "src/b.cpp", "src/c.cpp"]),
    ("add_executable(drive)\ntarget_sources(drive PRIVATE src/a.cpp)", ["src/a.cpp"]),
])
def test_a_name_that_the_file_sets_once_is_filled_in(tmp_path, cmake, files):
    found = read(tmp_path, cmake + "\n")
    assert programs(found) == {"drive": files} and not said(found)


@pytest.mark.parametrize("before", [
    "", "set(X a)\nset(X b)", "if(ROS)\n  set(X a)\nendif()", "set(X a CACHE STRING \"\")", "set(X a PARENT_SCOPE)", "set(X a)\nlist(APPEND X b)",
    "set(X a ${Y})", "set(X a)\nunset(X)", "function(f)\n  set(X a)\nendfunction()", "file(GLOB X src/*.cpp)", "# set(X a)", "set(X)",
    "set(X a)\nown_macro(X)", "set(X a)\nforeach(X b c)\nendforeach()", "set(X a)\nfunction(f X)\nendfunction()", "#[[\nset(X a)\n]]",
])
@pytest.mark.parametrize("build", ["add_executable(${X}_node src/a.cpp)", "add_executable(drive ${X})", "install(PROGRAMS scripts/${X}.py DESTINATION lib/p)",
                                   "ament_auto_add_executable(${X} src/a.cpp)", 'rclcpp_components_register_nodes(own "p::${X}")'])
def test_a_program_that_hangs_on_an_unsettled_name_is_a_gap(tmp_path, before, build):
    found = read(tmp_path, f"add_library(own src/own.cpp)\n{before}\n{build}\n")
    gap, = said(found)
    assert programs(found) == {} and "${X}" in gap["text"]
    assert gap["source"]["quote"] == build and (gap["kind"], gap["blocks"]) == ("unreadable_source", "nothing")


def test_a_value_set_after_its_use_is_not_the_one_that_is_used(tmp_path):
    found = read(tmp_path, "set(Y ${X})\nadd_executable(${X} src/a.cpp)\nset(X drive)\nadd_executable(${Y} src/a.cpp)\n")
    assert programs(found) == {} and len(said(found)) == 2


@pytest.mark.parametrize("name", ["project(a)\nproject(b)", "if(ROS)\n  project(a)\nendif()", "project(${OTHER})"])
def test_an_unsettled_project_name_is_not_that_of_the_package(tmp_path, name):
    found = read(tmp_path, f"{name}\nadd_executable(${{PROJECT_NAME}} src/a.cpp)\n")
    assert programs(found) == {} and len(said(found)) == 1


def test_each_program_of_a_loop_is_said_once(tmp_path):
    found = read(tmp_path, "foreach(name a b)\n  add_executable(${name} src/${name}.cpp)\nendforeach()\nadd_executable(c src/c.cpp)\n")
    assert programs(found) == {"c": ["src/c.cpp"]} and len(said(found)) == 1


@pytest.mark.parametrize("rest", [
    "add_executable(drive src/a.cpp ${FILES})", "add_library(core ${FILES})\nadd_executable(drive src/a.cpp)\ntarget_link_libraries(drive core)",
    "add_library(far ${FILES})\nadd_library(core INTERFACE)\ntarget_link_libraries(core far)\nadd_executable(drive src/a.cpp)\ntarget_link_libraries(drive core)",
    "add_library(far src/far.cpp)\nset(LIBS rclcpp)\nlist(APPEND LIBS far)\nadd_executable(drive src/a.cpp)\ntarget_link_libraries(drive ${LIBS})",
    "add_library(${LIB} src/b.cpp)\nadd_executable(drive src/a.cpp)\ntarget_link_libraries(drive ${LIB})",
    "ament_auto_add_executable(drive src/a.cpp DIRECTORY src/more)",
])
def test_a_program_with_some_files_that_nobody_can_tell_keeps_the_others(tmp_path, rest):
    found = read(tmp_path, f"file(GLOB FILES src/*.cpp)\n{rest}\n")
    gap, = said(found)
    assert programs(found) == {"drive": ["src/a.cpp"]} and "drive" in gap["text"]


def test_what_is_no_program_of_these_files_is_no_gap(tmp_path):
    found = read(tmp_path, "find_package(Boost)\nfile(GLOB MORE lib/*.cpp)\nadd_library(unused ${MORE})\nadd_executable(tool IMPORTED)\n"
                           "add_executable(p::tool ALIAS tool)\n# add_executable(${OLD} a.cpp)\nadd_executable(drive src/a.cpp)\n"
                           "find_library(CAN_LIB can)\nset(LIBS m)\nlist(APPEND LIBS pthread)\ntarget_link_libraries(drive ${CAN_LIB} ${LIBS})\n"
                           "target_link_libraries(drive ${Boost_LIBRARIES} $<BUILD_INTERFACE:x> pthread)\n")
    assert programs(found) == {"drive": ["src/a.cpp"]} and not said(found)


def test_a_program_has_the_files_of_the_libraries_behind_its_libraries(tmp_path):
    found = read(tmp_path, "add_library(far src/far.cpp)\nadd_library(near src/near.cpp)\nadd_library(p::near ALIAS near)\nadd_library(other src/other.cpp)\n"
                           "target_link_libraries(near PUBLIC far)\nadd_executable(drive src/a.cpp)\ntarget_link_libraries(drive p::near)\n")
    assert programs(found) == {"drive": ["src/a.cpp", "src/far.cpp", "src/near.cpp"]}


def test_a_component_of_a_library_that_the_file_does_not_make_is_known_by_name_only(tmp_path):
    found = read(tmp_path, 'rclcpp_components_register_node(${LIB} PLUGIN "p::Own" EXECUTABLE own_node)\n')
    gap, = said(found)
    assert programs(found) == {"own_node": ["CMakeLists.txt"], "p::Own": ["CMakeLists.txt"]} and "${LIB}" in gap["text"]


def test_a_cmake_file_of_no_package_says_nothing(tmp_path):
    (tmp_path / "CMakeLists.txt").write_text("add_executable(${X} a.cpp)\n", encoding="utf-8")
    assert not said(parse.read_folder(tmp_path))


def test_brackets_that_nobody_closes_do_not_hold_up_the_reading(tmp_path):
    """Each of them was looked for to the end of the file: 120 kB took ten seconds."""
    began = time.monotonic()
    found = read(tmp_path, "add_executable(drive src/a.cpp)\n" + "[[ " * 40000)
    assert programs(found) == {"drive": ["src/a.cpp"]} and time.monotonic() - began < 3
