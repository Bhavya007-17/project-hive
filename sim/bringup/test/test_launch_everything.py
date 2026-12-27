"""Which programs everything.launch.py would start, and in which ROS domain. The test starts none of them."""

import tempfile
from collections import Counter
from pathlib import Path

import pytest
import yaml
from hive_sim_arena.rooms import MULE_START, ROVER_START
from launch import LaunchContext
from launch.actions import ExecuteLocal
from launch.launch_description_sources import get_launch_description_from_python_launch_file
from launch.utilities import normalize_to_list_of_substitutions, perform_substitutions
from launch_ros.actions import Node
from launch_ros.utilities import evaluate_parameters

FILE = Path(__file__).parents[1] / "launch" / "everything.launch.py"
SERVER, MULE = "11", "12"


def programs_in(entity, context):
    """Goes through the launch file as ROS does, but only notes the programs."""
    if isinstance(entity, ExecuteLocal):
        return [Program(entity, context)]
    return [program for part in entity.visit(context) or [] for program in programs_in(part, context)]


class Program:
    def __init__(self, action, context):
        def text(value):
            return perform_substitutions(context, normalize_to_list_of_substitutions(value))

        ros = isinstance(action, Node)
        environment = {text(name): text(value) for name, value in action.additional_env or []}
        self.domain = environment.get("ROS_DOMAIN_ID")
        self.what = f"{text(action.node_package)}/{text(action.node_executable)}" if ros else "gazebo"
        self.arguments = [text(part) for part in (action._Node__arguments or [] if ros else action.cmd)]
        self.parameters = {}
        for part in evaluate_parameters(context, action._Node__parameters or []) if ros else []:
            if isinstance(part, dict):
                self.parameters |= part

    def clocks(self):
        """How many bridges for Gazebo's clock this program is."""
        if self.what != "ros_gz_bridge/parameter_bridge":
            return 0
        file = self.parameters.get("config_file")
        rows = yaml.safe_load(Path(file).read_text()) if file else []
        return sum(a.startswith("/clock@") for a in self.arguments) + sum(r["ros_topic_name"] == "/clock" for r in rows)


@pytest.fixture(scope="module")
def programs(tmp_path_factory):
    context = LaunchContext()
    context.launch_configurations["gui"] = "false"
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(tempfile, "tempdir", str(tmp_path_factory.mktemp("room")))  # the room is written there
        return programs_in(get_launch_description_from_python_launch_file(str(FILE)), context)


def test_one_gazebo_server_in_the_domain_of_the_controllers(programs):
    assert [p.domain for p in programs if p.what == "gazebo"] == [SERVER]
    spawners = [p.domain for p in programs if p.what == "controller_manager/spawner"]
    assert len(spawners) >= 2 and set(spawners) == {SERVER}


def test_every_domain_has_exactly_one_clock(programs):
    clocks = Counter()
    for program in programs:
        clocks[program.domain] += program.clocks()
    assert clocks == Counter({SERVER: 1, MULE: 1})


def test_every_robot_has_its_programs_in_its_own_domain(programs):
    domains = [p.domain for p in programs if p.what == "robot_state_publisher/robot_state_publisher"]
    assert sorted(domains) == [SERVER, MULE]
    copies = [p for p in programs if p.domain is None]  # these get their two domains as arguments
    assert {p.what for p in copies} == {"domain_bridge/domain_bridge"}
    assert sorted(p.arguments[:4] for p in copies) == [
        ["--from", SERVER, "--to", MULE],
        ["--from", MULE, "--to", SERVER],
    ]


def test_every_robot_gets_its_own_start_place(programs):
    places = {}
    for program in programs:
        if program.what == "ros_gz_sim/create":
            values = dict(zip(program.arguments[::2], program.arguments[1::2], strict=True))
            places[values["-name"]] = tuple(float(values[axis]) for axis in ("-x", "-y", "-Y"))
    assert places == {"rover_01": tuple(ROVER_START), "mule_01": tuple(MULE_START)}
