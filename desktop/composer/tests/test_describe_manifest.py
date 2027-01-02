import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from hive_common import pages
from hive_composer import shapes
from hive_composer.describe import manifest, startup
from hive_composer.match import find

from .test_match import ARM, heron, library, source

HERE = Path(__file__).parent / "shapes"
SPEED, RENAMED = "base.speed_limit", "base.velocity_command.topic"
DRIVE = json.loads((HERE / "role.json").read_text("utf-8"))


def example(shape):
    return json.loads((HERE / f"{shape}.json").read_text("utf-8"))


def entry(facts, ident):
    return next(one for where in ("facts", "launch_nodes") for one in facts[where] if one["id"] == ident)


def described(change=None, brick=None, reads=None, own=False):
    """The description of the tiny robot after a change of its facts. Its driver is a released one, or its `own`."""
    facts, found, known = example("facts"), example("matches"), example("brick")
    if change:
        change(facts)
    known |= (brick or {}) | ({} if own else {"release": {"package": "tiny_base", "versions": "1"}})
    if reads is not None:
        found["matches"][0]["reads"] = reads
    library = SimpleNamespace(hash=found["library_hash"], bricks={known["id"]: known}, roles={DRIVE["id"]: DRIVE})
    found["facts_hash"] = shapes.content_hash(facts)
    return manifest.describe(facts, found, library, "rover-01", "wheeled_base")


def of(description, ident):
    return next((one for one in description["facts"] if one["id"] == ident), None)


def gap(description, ident):
    return next((one for one in description["gaps"] if one["id"] == ident), None)


def test_every_value_has_a_source_and_the_rest_is_a_gap():
    description = described()
    for fact in description["facts"]:
        assert fact["sources"] and not pages.errors(fact["sources"][0], "hive.source/v1")
    assert gap(description, "missing.base.command_timeout")["about"] == "base.command_timeout"
    assert gap(description, "unclear.odom.topic") and gap(description, "missing.deploy_config")
    assert of(description, "base.command_timeout") is None


def test_nobody_is_asked_about_a_battery():
    """Hive reads, shows and decides on no battery data, so the report does not ask for a setting of one."""
    def change(facts):
        plain = {key: given for key, given in facts["unclear"][0].items() if key not in ("direction", "message_type")}
        for name in ("initial_battery_capacity", "batteries.low", "bms_port", "submsg_queue", "publish_rate"):
            facts["unclear"].append(plain | {"id": f"{name}.parameter", "name": name})
        facts["unclear"].append(plain | {"id": "mainbmsport.parameter", "question": "Which value does the setting mainBmsPort have?"})
    description = described(change)
    asked = {one["about"] for one in description["gaps"] if one["id"].startswith("unclear.")}
    assert {"publish_rate.parameter", "submsg_queue.parameter"} <= asked and not [one for one in asked if "batter" in one or "bms_" in one or "bmsport" in one]


def test_a_topic_has_the_name_that_the_launch_file_gives_it():
    fact = of(described(), RENAMED)
    assert (fact["value"], fact["status"]) == ("/tiny/cmd_vel", "set_by_rule")
    assert [one["lines"][0] for one in fact["sources"]] == [11, 13]
    fact = of(described(lambda facts: entry(facts, "tiny_base.tiny_base_node").update(renames=[])), RENAMED)
    assert (fact["value"], fact["status"]) == ("/cmd_vel", "confirmed")


def test_a_relative_topic_stands_in_the_namespace():
    def change(facts):
        entry(facts, "cmd_vel.topic")["value"] = "cmd_vel"
        entry(facts, "tiny_base.tiny_base_node").update(renames=[], namespace="left")
    assert of(described(change), RENAMED)["value"] == "/left/cmd_vel"


def test_a_name_that_hangs_on_a_condition_is_a_conflict():
    description = described(lambda facts: entry(facts, "tiny_base.tiny_base_node").update(hangs_on=["publish_body.parameter"]))
    assert of(description, RENAMED)["status"] == "conflict"
    assert gap(description, f"conflict.{RENAMED}")["closed_by"] == "person"


def test_two_programs_with_two_names_are_a_conflict():
    def change(facts):
        node = entry(facts, "tiny_base.tiny_base_node")
        facts["launch_nodes"].append(node | {"id": "tiny_base.second", "name": "second", "renames": []})
    assert of(described(change), RENAMED)["value"] == "/tiny/cmd_vel or /cmd_vel"


@pytest.mark.parametrize("code, written, kept, first", [(0.3, 0.25, 0.25, ["param_file", "code_line"]),
                                                        (0.3, 2.0, 0.3, ["code_line", "param_file"])])
def test_the_lower_limit_wins_its_source_goes_first_and_all_sources_stay(code, written, kept, first):
    def change(facts):
        entry(facts, "max_speed.parameter")["value"] = code
        entry(facts, "max_speed_2.parameter")["value"] = written
    fact = of(described(change), SPEED)
    assert (fact["value"], fact["status"], fact["unit"]) == (kept, "set_by_rule", "m/s")
    assert fact["derived_from"] == {"rule": "min_of_sources", "facts": ["max_speed.parameter", "max_speed_2.parameter"]}
    assert [one["kind"] for one in fact["sources"]] == first


def test_a_lower_limit_in_the_launch_file_wins_too():
    def change(facts):
        node = entry(facts, "tiny_base.tiny_base_node")
        node["settings"].append({"name": "max_speed", "value": 0.1, "source": node["source"]})
    fact = of(described(change), SPEED)
    assert fact["value"] == 0.1 and len(fact["sources"]) == 3 and fact["sources"][0]["file"].endswith(".launch.py")


def test_a_limit_that_a_launch_argument_sets_is_not_known():
    def change(facts):
        node = entry(facts, "tiny_base.tiny_base_node")
        node["settings"].append({"name": "max_speed", "source": node["source"]})
    assert of(described(change), SPEED)["status"] == "conflict"


@pytest.mark.parametrize("value", ["fast", True, [0.1, "x"]])
def test_a_limit_that_is_no_number_is_not_used(value):
    fact = of(described(lambda facts: entry(facts, "max_speed_2.parameter").update(value=value)), SPEED)
    assert fact["status"] == "conflict" and isinstance(fact["value"], str)


TIMEOUT = {"fact": "command_timeout", "unit": "ms", "times": 0.001, "why": "This driver counts in milliseconds.",
           "from": {"in": "facts", "kind": "parameter", "package": "$package", "name": "command_timeout"}}


def with_timeouts(*values, loaded=True, unit="ms"):
    """The default in the code, then one parameter file for each further value."""
    def change(facts):
        first = entry(facts, "command_timeout.parameter")
        first["value"] = values[0]
        node = entry(facts, "tiny_base.tiny_base_node")
        node["settings"] = node["settings"] if loaded else []
        for number, value in enumerate(values[1:], 2):
            source = entry(facts, "max_speed_2.parameter")["sources"][0]
            file = source["file"] if number == 2 else source["file"].replace("tiny_base.yaml", f"more_{number}.yaml")
            facts["facts"].append(first | {"id": f"command_timeout_{number}.parameter", "value": value,
                                           "sources": [source | {"file": file}]})
            if loaded and number > 2:
                node["settings"].append({"file": file, "source": node["source"]})
    ids = ["command_timeout.parameter", *(f"command_timeout_{n}.parameter" for n in range(2, len(values) + 1))]
    way = TIMEOUT if unit == "ms" else {k: v for k, v in TIMEOUT.items() if k not in ("times", "why")} | {"unit": "s"}
    return of(described(change, {"reads": [way]}, {"command_timeout": ids}), "base.command_timeout")


def test_what_is_no_limit_follows_the_launch_order():
    fact = with_timeouts(500, 800)
    assert (fact["value"], fact["unit"], fact["derived_from"]["rule"]) == (0.8, "s", "launch_order")
    assert with_timeouts(500, 800, 200)["value"] == 0.2


def test_a_parameter_file_that_no_launch_file_loads_settles_nothing():
    fact = with_timeouts(500, 800, loaded=False)
    assert (fact["value"], fact["status"]) == ("0.5 or 0.8", "conflict")


def test_the_same_value_twice_is_sure():
    assert with_timeouts(500, 500, loaded=False)["status"] == "confirmed"
    assert with_timeouts(0.5, unit="s")["value"] == 0.5


def test_a_joint_keeps_its_own_limits():
    read = {"fact": "position_limit", "unit": "rad", "from": {"in": "facts", "kind": "position_limit", "package": "$package"}}

    def change(facts):
        first = entry(facts, "mast_joint.position_limit")
        facts["facts"].append(first | {"id": "mast_joint_2.position_limit", "value": [-1.0, 2.0]})
    fact = of(described(change, {"reads": [read]},
                        {"position_limit": ["mast_joint.position_limit", "mast_joint_2.position_limit"]}),
              "base.mast_joint.position_limit")
    assert (fact["value"], fact["status"]) == ([-1.0, 1.5], "set_by_rule")


def test_a_hint_never_becomes_a_sure_value():
    def change(facts):
        facts["facts"] = [one for one in facts["facts"] if one["id"] != "max_speed_2.parameter"]
        entry(facts, "max_speed.parameter").update(status="unconfirmed", sources=[], hint="The manual says 0.3 m/s.")
    fact = of(described(change, reads={"speed_limit": ["max_speed.parameter"]}), SPEED)
    assert (fact["status"], fact["hint"], fact["sources"]) == ("unconfirmed", "The manual says 0.3 m/s.", [])


def test_nothing_of_a_look_alike_gets_in():
    facts, found, brick = example("facts"), example("matches"), example("brick")
    library = SimpleNamespace(hash=found["library_hash"], bricks={brick["id"]: brick})
    with pytest.raises(shapes.BadShape, match="another robot"):
        manifest.describe(facts | {"robot": "Look-alike"}, found, library, "rover-01", "wheeled_base")
    library.hash = "sha256:" + "4" * 64
    with pytest.raises(manifest.NotSaved, match="another version of the library"):
        manifest.describe(facts, found, library, "rover-01", "wheeled_base")


@pytest.mark.parametrize("change, error", [
    (lambda d: d["facts"][0].update(sources=[]), "sources|source"),
    (lambda d: d["facts"][0]["sources"][0].update(input="code9"), "no input of this robot"),
    (lambda d: d["facts"].append(d["facts"][0]), "twice"),
    (lambda d: d["facts"][0].update(kind="service"), "does not end in its kind"),
    (lambda d: d["facts"][0].update(value=None), "value"),
    (lambda d: d.update(battery=1), "battery"),
])
def test_a_wrong_description_is_not_saved(change, error):
    description = described()
    change(description)
    with pytest.raises(manifest.NotSaved, match=error):
        manifest.check(description)


def test_a_new_version_only_adds_sources():
    old, new = described(), described()
    of(new, SPEED)["sources"].append(of(new, RENAMED)["sources"][0])
    assert manifest.check_next(old, new)
    with pytest.raises(manifest.NotSaved, match="only added"):
        manifest.check_next(new, old)
    with pytest.raises(manifest.NotSaved, match="not of rover-01"):
        manifest.check_next(old, new | {"robot_id": "rover-02"})


def test_the_same_code_gives_the_same_description():
    def turned(facts):
        for where in ("facts", "unclear", "gaps", "packages"):
            facts[where].reverse()
    assert described(turned)["facts"] == described()["facts"]


def test_a_value_of_the_robots_own_program_has_no_unit_until_a_test_shows_it():
    description = described(own=True)
    fact = of(description, SPEED)
    assert fact["status"] == "unconfirmed" and "gives no unit" in fact["hint"] and fact["sources"]
    assert gap(description, f"hint.{SPEED}")["closed_by"] == "live_test"


@pytest.mark.parametrize("value", [0.0, -1.0])
def test_a_limit_of_zero_or_less_is_no_limit(value):
    def change(facts):
        entry(facts, "max_speed_2.parameter")["value"] = value
    description = described(change)
    assert of(description, SPEED)["status"] == "conflict"
    assert "there is none" in gap(description, f"conflict.{SPEED}")["text"]


# A base on wheels has to stop by itself when the commands stop.

UNSAFE = "unsafe.base.command_timeout"


def timed(value=0.5, own=False, launched=None):
    """The tiny robot whose brick reads the time-out in seconds; `launched` is what its launch file sets it to."""
    def change(facts):
        entry(facts, "command_timeout.parameter")["value"] = value
        if launched is not None:
            node = entry(facts, "tiny_base.tiny_base_node")
            node["settings"].append({"name": "command_timeout", "value": launched, "source": node["source"]})
    read = {"fact": "command_timeout", "unit": "s", "from": TIMEOUT["from"]}
    return described(change, {"reads": [read]}, {"command_timeout": ["command_timeout.parameter"]}, own)


def test_a_missing_time_out_stops_all_motion_until_the_owner_acts():
    found = gap(described(), UNSAFE)
    assert (found["kind"], found["blocks"], found["closed_by"]) == ("unsafe_setting", "all_motion", "robot_owner")
    assert found["about"] == "base.command_timeout" and "time-out" in found["text"]
    assert gap(described(), "missing.base.command_timeout")  # what the skills that name it point to


@pytest.mark.parametrize("own", [True, False])
@pytest.mark.parametrize("value", [0, -1, 0.0])
def test_a_time_out_that_is_off_stops_all_motion(value, own):
    assert "off" in gap(timed(value, own), UNSAFE)["text"]


@pytest.mark.parametrize("own", [True, False])
def test_a_launch_file_that_turns_the_time_out_off_stops_all_motion(own):
    assert gap(timed(0.5, own, launched=0), UNSAFE)


def test_a_time_out_that_nobody_settled_stops_all_motion():
    assert gap(timed(0.5), UNSAFE) is None
    assert gap(timed("soon"), UNSAFE)


def test_a_list_is_no_time_out_and_no_speed_limit():
    """ros2_control takes such a file, so somebody writes one. A range is a value of its own kind and never one number."""
    def change(facts):
        entry(facts, "max_speed.parameter")["value"] = [0.2, 0.4]
    timeout, speed = timed([0.5, 100.0]), described(change, reads={"speed_limit": ["max_speed.parameter"]})
    assert of(timeout, "base.command_timeout")["status"] == of(speed, SPEED)["status"] == "conflict"
    assert gap(timeout, UNSAFE) and "is a number" in gap(speed, f"conflict.{SPEED}")["text"]


@pytest.mark.parametrize("own", [True, False])
def test_a_long_time_out_is_an_open_point_and_no_verdict(own):
    description = timed(2.0, own)
    found = gap(description, "slow.base.command_timeout")
    assert gap(description, UNSAFE) is None and found["blocks"] == "nothing" and "2.0 s" in found["text"]
    assert gap(timed(0.5, own), "slow.base.command_timeout") is None


@pytest.mark.parametrize("own", [True, False])
@pytest.mark.parametrize("value", [500, 2.5, 1000.0])
def test_a_time_out_of_no_sane_size_stops_all_motion_until_the_owner_names_its_unit(value, own):
    """500 milliseconds and 500 seconds look the same in a file without a unit."""
    description = timed(value, own)
    found = gap(description, UNSAFE)
    assert (found["kind"], found["blocks"], found["closed_by"]) == ("unsafe_setting", "all_motion", "robot_owner")
    assert str(value) in found["text"] and "unit" in found["text"] and gap(description, "slow.base.command_timeout") is None


# The joints of an arm: those that its controller moves, with what the robot model says about each.

ARM_ROLE = DRIVE | {"id": "arm.trajectory_action", "part": "arm", "on_silence": "keeps_going"}


def arm(change=None, *more_roles):
    facts = heron()
    model = "heron/urdf/heron.urdf"
    for number, name in enumerate(("shoulder", "elbow")):
        for kind, value, unit in (("position_limit", [-1.5, 1.5 + number], "rad"), ("velocity_limit", 2.0 + number, "rad/s")):
            facts["facts"].append({"id": f"{name}.{kind}", "kind": kind, "value": value, "unit": unit, "of": f"{name}.joint",
                                   "status": "confirmed", "sources": [source(11 + 10 * number, kind, model, "code_line")]})
    if change:
        change(facts)
    parts = library(ARM)
    parts.roles |= {name: ARM_ROLE | {"id": name} for name in ("arm.trajectory_action", *more_roles)}
    found = find.match(facts, parts, "fixed_arm", ros_distro="jazzy")
    assert shapes.binds(found["matches"][0]), found["matches"][0]["why"]
    found["matches"] += [found["matches"][0] | {"role": name} for name in more_roles]
    return manifest.describe(facts, found, parts, "rover-01", "fixed_arm")


def test_the_joints_of_the_controller_bring_their_limits():
    description = arm()
    assert of(description, "arm.elbow.joint")["value"] == "elbow"
    assert of(description, "arm.elbow.velocity_limit")["value"] == 3.0
    limit = of(description, "arm.elbow.position_limit")
    assert (limit["value"], limit["unit"], limit["status"]) == ([-1.5, 2.5], "rad", "confirmed") and limit["sources"]
    assert gap(description, "missing.arm.elbow.effort_limit") is None  # no skill asks for it


def test_two_commands_for_the_same_joints_name_each_joint_once():
    joints = [one["id"] for one in arm(None, "arm.trajectory_topic")["facts"] if one["kind"] == "joint"]
    assert joints == ["arm.shoulder.joint", "arm.elbow.joint"]


def test_a_joint_that_no_controller_moves_is_no_joint_of_the_arm():
    def change(facts):
        wheel = entry(facts, "elbow.joint") | {"id": "wheel.joint", "value": "wheel"}
        facts["facts"] += [wheel, entry(facts, "elbow.velocity_limit") | {"id": "wheel.velocity_limit", "of": "wheel.joint"}]
    assert not [one for one in arm(change)["facts"] if "wheel" in one["id"]]


def test_a_joint_without_its_limit_is_a_gap():
    def change(facts):
        facts["facts"] = [one for one in facts["facts"] if one["id"] != "elbow.velocity_limit"]
    description = arm(change)
    assert gap(description, "missing.arm.elbow.velocity_limit")["about"] == "arm.elbow.velocity_limit"
    assert of(description, "arm.elbow.velocity_limit") is None and of(description, "arm.shoulder.velocity_limit")


def test_a_joint_that_turns_without_end_needs_no_range():
    def change(facts):
        facts["facts"] = [one for one in facts["facts"] if one["id"] != "elbow.position_limit"]
        entry(facts, "elbow.joint")["joint_type"] = "continuous"
    assert gap(arm(change), "missing.arm.elbow.position_limit") is None


def test_two_models_of_one_joint_give_the_range_that_both_allow():
    def change(facts):
        facts["facts"] += [entry(facts, "elbow.joint") | {"id": "elbow_2.joint"},
                           entry(facts, "elbow.position_limit") | {"id": "elbow_2.position_limit", "of": "elbow_2.joint",
                                                                   "value": [-1.0, 3.0]}]
    limit = of(arm(change), "arm.elbow.position_limit")
    assert (limit["value"], limit["status"]) == ([-1.0, 2.5], "set_by_rule")


def test_the_files_of_a_controller_are_looked_up_once_and_not_for_each_setting(monkeypatch):
    """A stranger's settings file decides how many settings there are, and each look goes through all facts."""
    facts, asked = heron(), []
    row = next(one for one in facts["facts"] if one["kind"] == "parameter" and startup.JOINT_NAMES.fullmatch(one["name"]))
    facts["facts"] += [row | {"id": f"again_{number}.parameter"} for number in range(50)]
    whole = startup.loading
    monkeypatch.setattr(startup, "loading", lambda facts, source: asked.append(source) or whole(facts, source))
    assert startup.joints_named(facts, row["node"]) and len(asked) == 1


@pytest.mark.parametrize("ids, reads, ident", [
    (["max_speed.parameter"], {"speed_limit": ["max_speed.parameter"]}, SPEED),
    (["max_speed.parameter", "max_speed_2.parameter"], None, SPEED),
    (["command_timeout.parameter"], {"command_timeout": ["command_timeout.parameter"]}, "base.command_timeout"),
])
@pytest.mark.parametrize("own", [False, True])
def test_a_value_that_hangs_on_something_unclear_is_not_confirmed(ids, reads, ident, own):
    """The description has no place for what it hangs on, so a sure value would hide the condition."""
    def change(facts):
        for one in ids:
            entry(facts, one).update(hangs_on=["publish_body.parameter"], value=0.25)
    sure = of(described(lambda facts: [entry(facts, one).update(value=0.25) for one in ids], reads=reads), ident)
    assert sure["status"] == "confirmed", "without the condition it is sure"
    assert of(described(change, reads=reads, own=own), ident)["status"] != "confirmed"


def test_none_of_our_own_fields_gets_into_the_description():
    """What the Composer notes for itself, such as the program a topic stands in, is no part of hive.package/v1."""
    there = {"id", "kind", "value", "unit", "status", "sources", "derived_from", "hint"}
    ours = {key for one in example("facts")["facts"] for key in one} - there
    description = described(own=True)
    assert {"package", "node", "direction", "message_type"} <= ours and description["facts"]
    assert not [one for one in description["facts"] if set(one) - there]
