"""A made-up brick on a made-up robot, and on look-alikes that must stay silent."""

import copy
import json
from pathlib import Path

import pytest
import yaml

from hive_composer import library, shapes
from hive_composer.library import recognize

SHAPES = Path(__file__).parent / "shapes"
SOURCE = {"kind": "code_line", "input": "code1", "file": "a.py", "lines": [1, 1], "quote": "x"}


def fact(ident, **fields):
    return {"id": ident, "status": "confirmed", "sources": [SOURCE], "package": "toy"} | fields


def robot(*facts, nodes=({"id": "n.node", "package": "toy", "program": "drive", "source": SOURCE},)):
    return {
        "facts": list(facts),
        "packages": [
            {"name": "toy", "programs": [{"name": "drive", "files": ["a.py"]}], "depends": [], "source": SOURCE}
        ],
        "launch_nodes": list(nodes),
    }


def command(direction="subscribes", **more):
    return fact(
        "cmd.topic", kind="topic", value="/cmd_vel", message_type="geometry_msgs/msg/Twist", direction=direction, **more
    )


TIMEOUT = fact("t.parameter", kind="parameter", name="command_timeout_ms", value=200)
MAX = fact("m.parameter", kind="parameter", name="max_speed", value=0.5)


@pytest.fixture
def brick():
    return json.loads((SHAPES / "brick.json").read_text(encoding="utf-8"))


def test_fires_on_its_source_and_says_where_to_read(brick):
    [hit] = recognize.run([brick], robot(command(), TIMEOUT, MAX))
    assert hit.interface == ("cmd.topic",)
    assert hit.bindings == {"$package": "toy", "$program": "drive"}
    assert hit.reads == {"speed_limit": ["m.parameter"], "command_timeout": ["t.parameter"]}
    assert hit.sources and "0.5" not in str(hit.reads)


@pytest.mark.parametrize(
    "look_alike",
    [
        robot(command("publishes"), MAX),  # the same type, the other way
        robot(command(), nodes=()),  # no launch node runs it
        robot(command()),  # no limit or timeout parameter
        robot(command(), MAX, command("publishes") | {"id": "out.topic"}),  # a multiplexer: never
        robot(command(), MAX, command("publishes", hangs_on=["u"]) | {"id": "out.topic"}),  # a doubt silences
        robot(command(hangs_on=["u"]), MAX),
        robot(command() | {"status": "unconfirmed"}, MAX),
        robot(command() | {"value": "/joy_in"}, MAX),
        robot(command(), MAX | {"package": "other"}),
    ],
)
def test_silent_on_look_alikes(brick, look_alike):
    assert recognize.run([brick], look_alike) == []


def test_an_open_question_of_the_kind_keeps_a_brick_silent(brick):
    """A publisher whose name the code does not settle may be the output that makes this a multiplexer."""
    found = robot(command(), MAX)
    found["unclear"] = [
        {"id": "out.topic", "package": "toy", "direction": "publishes", "message_type": "geometry_msgs/msg/Twist"}
    ]
    assert recognize.run([brick], found) == []
    found["unclear"][0]["message_type"] = "nav_msgs/msg/Odometry"
    assert len(recognize.run([brick], found)) == 1


def test_a_variable_is_the_same_text_in_all_clauses():
    brick = {
        "id": "x.y",
        "reads": [],
        "recognizer": {
            "interface": {"in": "facts", "kind": "parameter", "name": "$controller.type", "value": "diff/Drive"},
            "context": [{"in": "facts", "kind": "parameter", "name": "$controller.wheel_radius"}],
        },
        "endpoint": {"kind": "topic", "name": "/$controller/cmd_vel", "source": {}},
    }
    facts = {
        "facts": [
            fact("a.parameter", kind="parameter", name="left.type", value="diff/Drive"),
            fact("b.parameter", kind="parameter", name="right.wheel_radius", value=1),
        ]
    }
    assert recognize.run_brick(brick, facts) == []
    facts["facts"].append(fact("c.parameter", kind="parameter", name="left.wheel_radius", value=1))
    [hit] = recognize.run_brick(brick, facts)
    assert hit.endpoint == {"kind": "topic", "name": "/left/cmd_vel"}


def test_two_values_for_one_read_are_both_given(brick):
    [hit] = recognize.run([brick], robot(command(), MAX, MAX | {"id": "m_2.parameter"}))
    assert hit.reads == {"speed_limit": ["m.parameter", "m_2.parameter"]}


def write_library(folder, brick, role):
    (folder / "bricks").mkdir(parents=True)
    (folder / "modules").mkdir()
    (folder / "roles.yaml").write_text(yaml.safe_dump([role]), encoding="utf-8")
    brick = brick | {"modules": []}
    (folder / "bricks" / "a.yaml").write_text(yaml.safe_dump([brick]), encoding="utf-8")
    return brick


def test_drafts_load_only_when_asked_and_an_approval_dies_with_a_change(tmp_path, brick):
    role = json.loads((SHAPES / "role.json").read_text(encoding="utf-8")) | {"needs": []}
    draft = write_library(tmp_path, brick, role)
    assert library.load(folder=tmp_path).bricks == {}
    assert list(library.load(drafts=True, folder=tmp_path).bricks) == [draft["id"]]

    approved = copy.deepcopy(draft)  # a made-up approval in made-up test data
    approved["approved"] = {"by": "made-up tester", "at": 1.0, "hash": shapes.content_hash(draft)}
    path = tmp_path / "bricks" / "a.yaml"
    path.write_text(yaml.safe_dump([approved]), encoding="utf-8")
    assert list(library.load(folder=tmp_path).bricks) == [draft["id"]]
    path.write_text(yaml.safe_dump([approved | {"what": "Something else."}]), encoding="utf-8")
    assert library.load(folder=tmp_path).bricks == {}


def test_a_brick_without_its_role_is_refused(tmp_path, brick):
    role = json.loads((SHAPES / "role.json").read_text(encoding="utf-8")) | {"needs": [], "id": "base.other"}
    write_library(tmp_path, brick, role)
    with pytest.raises(library.BadLibrary, match="no role"):
        library.load(drafts=True, folder=tmp_path)


@pytest.mark.parametrize("flag, node, counts", [(False, "base", False), (True, "base", True), (False, "other", True)])
def test_a_limit_counts_only_while_it_is_switched_on(flag, node, counts):
    entries = [
        {"id": "a", "name": "linear.x.max_velocity", "node": "base", "value": 0.5},
        {"id": "b", "name": "linear.x.has_velocity_limits", "node": node, "value": flag},
    ]
    assert recognize.switched_off(entries[0], {"facts": entries}) is not counts


@pytest.mark.parametrize("value, fits", [(0, True), (0.0, True), (1, False), (False, False), ("0", False), (None, False)])
def test_a_number_in_a_clause_is_that_number_and_no_other_word(value, fits):
    assert (recognize.word(0, value, {}) is not None) == fits


def test_only_a_program_that_a_launch_file_starts_can_take_what_another_one_gives():
    """Of a controller or a flight controller nothing tells under which name it reads something."""
    [brick] = [one for one in library.load(drafts=True).bricks.values() if one["id"] == "sensor.imu_broadcaster"]
    brick = brick | {"endpoint": brick["endpoint"] | {"takes": "imu"}}
    with pytest.raises(shapes.BadShape, match="takes what another one of its role gives"):
        shapes.check("brick", brick)


def test_file_in_a_clause_is_a_file_that_says_the_entry():
    """In two clauses it asks for two entries of one file, and a question counts with the file that it stands in."""
    def fact(name, *files):
        return {"id": f"{name}.parameter", "kind": "parameter", "name": name, "value": "x", "status": "confirmed",
                "sources": [{"kind": "param_file", "file": one, "lines": [1, 1]} for one in files]}
    first, second = ({"in": "facts", "kind": "parameter", "name": name, "file": "$file"} for name in ("a", "b"))
    brick = {"id": "toy", "recognizer": {"interface": first, "context": [second], "never": []}, "reads": []}

    def files(*facts, **more):
        return {one.bindings["$file"] for one in recognize.run_brick(brick, {"facts": [*facts], "unclear": []} | more)}
    assert files(fact("a", "one.yaml", "two.yaml"), fact("b", "two.yaml", "three.yaml")) == {"two.yaml"}
    assert files(fact("a", "one.yaml"), fact("b", "two.yaml")) == set()
    brick["recognizer"]["never"] = [{"in": "facts", "kind": "parameter", "name": "c", "file": "$file"}]
    asked = {"id": "c.parameter", "name": "c", "source": {"kind": "param_file", "file": "one.yaml", "lines": [2, 2]}}
    assert files(fact("a", "one.yaml"), fact("b", "one.yaml"), unclear=[asked]) == set()
    asked["source"]["file"] = "two.yaml"
    assert files(fact("a", "one.yaml"), fact("b", "one.yaml"), unclear=[asked]) == {"one.yaml"}


def controller(name, node, kind="arm_controller/Arm"):
    return fact(f"{node}.parameter", kind="parameter", name=name, value=kind, node=node)


@pytest.fixture
def released(brick):
    """A brick on the type of a controller of ros2_control."""
    brick["recognizer"] = {"interface": {"in": "facts", "kind": "parameter", "name": "$controller.type", "value": "arm_controller/Arm"},
                           "context": [{"in": "facts", "kind": "parameter", "name": "joints", "node": "$controller"}], "never": []}
    brick["reads"] = []
    return brick


def test_a_controller_may_say_its_type_in_its_own_section(released):
    """The spawner of ros2_control (jazzy) takes it from there, out of the file that it is given."""
    joints = fact("j.parameter", kind="parameter", name="joints", value=["a"], node="mover")
    [hit] = recognize.run_brick(released, robot(controller("type", "mover"), joints))
    assert hit.bindings == {"$controller": "mover"} and hit.interface == ("mover.parameter",)
    assert hit == recognize.run_brick(released, robot(controller("type", "mover"), controller("type", "other"), joints))[0]


@pytest.mark.parametrize("said", [
    controller("type", "other"), controller("type", "/**"), controller("type", "mover", "other/Arm"), controller("kind", "mover"),
    controller("arm.type", "mover"), {key: value for key, value in controller("type", "mover").items() if key != "node"},
], ids=["of another controller", "to every node", "another type", "another setting", "of a part of it", "no node"])
def test_what_is_no_type_in_the_section_of_this_controller_says_nothing(released, said):
    joints = fact("j.parameter", kind="parameter", name="joints", value=["a"], node="mover")
    assert recognize.run_brick(released, robot(said, joints)) == []
