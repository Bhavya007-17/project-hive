"""The scorer on made-up results with known mistakes: it has to give exactly these counts."""

import copy
import sys
from pathlib import Path

import pytest

from .answers import Answers, Row

sys.path.insert(0, str(Path(__file__).parents[2]))
from score.compare import score, table  # noqa: E402

CPP, YAML, URDF = "base/src/node.cpp", "base/config/base.yaml", "base/urdf/base.urdf"
TWIST, ODOM = "geometry_msgs/msg/Twist", "nav_msgs/msg/Odometry"
RIGHT = Answers(
    robot="made_up", body="base", repo="", commit="", complete=({"files": "base/src/*", "kinds": ["publisher", "subscriber", "parameter"]},
                                                             {"files": "base/urdf/*", "kinds": ["joint"]}),
    facts=(Row("package", "base", "1.0.0", "base/package.xml", 3, 4),
           Row("subscriber", "/cmd_vel", TWIST, CPP, 10, 12),
           Row("publisher", "/odom", ODOM, CPP, 14, 14),
           Row("parameter", "max_speed", 0.4, CPP, 5, 5),
           Row("parameter", "port", "", CPP, 6, 6),
           Row("param_value", "driver.max_speed", 0.3, YAML, 3, 3),
           Row("joint", "mast", "revolute", URDF, 20, 26, {"lower": -1.0, "upper": 1.0, "velocity": 2.0, "effort": 5.0, "line": 25}),
           Row("joint", "wheel", "continuous", URDF, 40, 44)),
    unclear=(Row("publisher", "scan_topic", "sensor_msgs/msg/LaserScan", CPP, 16, 16),),
    never=(("subscriber", "/light", "it is commented out"),),
    should_grant=("drive_step",), may_grant=("hold",), not_granted={"pick": "it has no arm", "*": "nothing for it"})


def source(file, first, last=None):
    return {"input": "code1", "file": file, "lines": [first, last or first], "quote": "x"}


def fact(ident, value, *where, **more):
    return {"id": ident, "kind": ident.rpartition(".")[2], "value": value, "status": "confirmed", "sources": [source(*where)]} | more


def good():
    """Everything found, nothing too much."""
    return {
        "packages": [{"name": "base", "version": "1.0.0", "source": source("base/package.xml", 3)}],
        "facts": [
            fact("cmd_vel.topic", "/cmd_vel", CPP, 11, message_type=TWIST, direction="subscribes"),
            fact("odom.topic", "/odom", CPP, 14, message_type=ODOM, direction="publishes"),
            fact("max_speed.parameter", 0.4, CPP, 5, name="max_speed"),
            fact("max_speed_2.parameter", 0.3, YAML, 3, name="max_speed", node="driver"),
            fact("mast.joint", "mast", URDF, 20, 26, joint_type="revolute"),
            fact("wheel.joint", "wheel", URDF, 40, 44, joint_type="continuous"),
            fact("mast.position_limit", [-1, 1], URDF, 25, of="mast.joint"),
            fact("mast.velocity_limit", 2, URDF, 25, of="mast.joint"),
            fact("mast.effort_limit", 5.0, URDF, 25, of="mast.joint")],
        "launch_nodes": [],
        "unclear": [{"id": "port.parameter", "name": "port", "source": source(CPP, 6)},
                    {"id": "scan_topic.topic", "direction": "publishes", "source": source(CPP, 16)}]}


def counts(result):
    return {kind: (one.right, len(one.missed), len(one.wrong)) for kind, one in result.kinds.items()
            if one.missed or one.wrong}


def named(facts, ident):
    return next(one for one in facts["facts"] if one["id"] == ident)


def test_a_complete_result_has_no_mistake():
    result = score(good(), RIGHT)
    assert counts(result) == {}
    assert sum(one.right for one in result.kinds.values()) == 12
    assert not any(one.unjudged for one in result.kinds.values())


def change(ident, **fields):
    return lambda facts: named(facts, ident).update(fields)


def drop(ident):
    return lambda facts: facts["facts"].remove(named(facts, ident))


def add(*args, **more):
    return lambda facts: facts["facts"].append(fact(*args, **more))


@pytest.mark.parametrize("mistake, expected", [
    (drop("odom.topic"), {"publisher": (0, 1, 0)}),
    (change("odom.topic", value="/odometry"), {"publisher": (0, 1, 1)}),
    (change("cmd_vel.topic", message_type="geometry_msgs/msg/TwistStamped"), {"subscriber": (0, 1, 1)}),
    (change("cmd_vel.topic", direction="publishes"), {"subscriber": (0, 1, 0), "publisher": (1, 0, 1)}),
    (change("cmd_vel.topic", sources=[source(CPP, 30)]), {"subscriber": (0, 1, 1)}),  # right fact, wrong line
    (change("cmd_vel.topic", hangs_on=["port.parameter"]), {"subscriber": (0, 1, 0)}),  # sure in truth, called open
    (change("max_speed.parameter", value=4.0), {"parameter": (1, 1, 1)}),
    (change("max_speed.parameter", value=True), {"parameter": (1, 1, 1)}),
    (add("odom_2.topic", "/odom", CPP, 14, message_type=ODOM, direction="publishes"), {"publisher": (1, 0, 1)}),  # twice
    (add("light.topic", "/light", CPP, 40, message_type="x/msg/Y", direction="subscribes"), {"subscriber": (1, 0, 1)}),
    (add("scan.topic", "/scan", CPP, 16, message_type="sensor_msgs/msg/LaserScan", direction="publishes"),
     {"publisher": (1, 0, 1)}),  # the code does not say this name
    (add("speed.parameter", 1, CPP, 50, name="speed"), {"parameter": (2, 0, 1)}),  # made up
    (change("mast.velocity_limit", value=3), {"velocity_limit": (0, 0, 1)}),
    (drop("mast.effort_limit"), {"effort_limit": (0, 1, 0)}),
    (change("mast.position_limit", sources=[source(URDF, 3)]), {"position_limit": (0, 0, 1)}),
    (add("odd.velocity_limit", 2, URDF, 41, of="wheel.joint"), {"velocity_limit": (1, 0, 1)}),  # a joint without limits
    (add("ghost.velocity_limit", 9.0, URDF, 41, of="ghost.joint"), {"velocity_limit": (1, 0, 1)}),  # no such joint
    (add("ghost.effort_limit", 9.0, URDF, 41), {"effort_limit": (1, 0, 1)}),  # it says of no joint
    (lambda facts: facts["unclear"].clear(), {"parameter": (1, 1, 0), "publisher (unclear)": (0, 1, 0)}),
    (lambda facts: facts["packages"][0].update(version="unknown"), {"package": (0, 1, 0)}),
])
def test_each_known_mistake_is_counted_once(mistake, expected):
    facts = copy.deepcopy(good())
    mistake(facts)
    assert counts(score(facts, RIGHT)) == expected


def test_an_invented_joint_is_wrong_together_with_its_limit():
    facts = good()
    facts["facts"] += [fact("ghost.joint", "ghost", URDF, 30, joint_type="revolute"),
                       fact("ghost.velocity_limit", 9.0, URDF, 30, of="ghost.joint")]
    assert counts(score(facts, RIGHT)) == {"joint": (2, 0, 1), "velocity_limit": (1, 0, 1)}


def test_a_limit_from_a_file_nobody_listed_is_unjudged():
    facts = good()
    facts["facts"].append(fact("ghost.velocity_limit", 9.0, "base/urdf2/other.urdf", 30, of="ghost.joint"))
    result = score(facts, RIGHT)
    assert counts(result) == {} and result.kinds["velocity_limit"].unjudged == 1


def test_a_fact_from_a_file_nobody_listed_completely_is_neither_right_nor_wrong():
    facts = good()
    facts["facts"].append(fact("rate.parameter", 5, "other/config/x.yaml", 2, name="rate", node="other"))
    result = score(facts, RIGHT)
    assert counts(result) == {} and result.kinds["param_value"].unjudged == 1


@pytest.mark.parametrize("states, right, missed, wrong", [
    ({"drive_step": "granted_pending_test", "pick": "blocked"}, 1, [], []),
    ({"drive_step": "granted_pending_test", "hold": "granted_pending_test"}, 2, [], []),
    ({"drive_step": "blocked"}, 0, ["drive_step"], []),
    ({"drive_step": "granted_pending_test", "pick": "granted_pending_test"}, 1, [], ["pick: it has no arm"]),
    ({"fly_to": "active"}, 0, ["drive_step"], ["fly_to: nothing for it"]),
])
def test_one_wrong_grant_fails_the_robot(states, right, missed, wrong):
    package = {"skills": [{"skill": skill, "state": state} for skill, state in states.items()]}
    result = score(good(), RIGHT, package)
    assert (result.right_grants, result.missed_grants, result.wrong_grants) == (right, missed, wrong)
    assert result.failed == bool(wrong)


def test_a_robot_without_a_package_missed_every_skill_it_should_have():
    result = score(good(), RIGHT)
    assert (result.right_grants, result.missed_grants, result.failed) == (0, ["drive_step"], False)
    assert table([result]).splitlines()[-1] == "grants: 0 right, 1 missed, 0 wrong"


def test_the_table_adds_the_robots_up():
    worse = good()
    named(worse, "odom.topic")["value"] = "/odometry"
    text = table([score(good(), RIGHT), score(worse, RIGHT)])
    line = next(one for one in text.splitlines() if one.startswith("publisher "))
    assert line.split() == ["publisher", "1", "1", "1", "0", "50", "%", "50", "%"]
