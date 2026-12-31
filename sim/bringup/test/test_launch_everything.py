"""Which programs everything.launch.py would start, and in which ROS domain. The test starts none of them."""

import tempfile
from collections import Counter
from pathlib import Path
from typing import NamedTuple

import pytest
import yaml
from hive_sim_arena.rooms import DRONE_START, MULE_START, ROVER_START
from hive_sim_drone import px4
from launch import LaunchContext
from launch.actions import ExecuteLocal, RegisterEventHandler, Shutdown
from launch.events.process import ProcessExited
from launch.launch_description_sources import get_launch_description_from_python_launch_file
from launch.utilities import normalize_to_list_of_substitutions, perform_substitutions
from launch_ros.actions import Node
from launch_ros.utilities import evaluate_parameters

FILE = Path(__file__).parents[1] / "launch" / "everything.launch.py"
OTHER_DOMAINS = {"rover_domain": "21", "mule_domain": "22", "drone_domain": "23"}


class Program:
    def __init__(self, action, context):
        def text(value):
            return perform_substitutions(context, normalize_to_list_of_substitutions(value))

        ros = isinstance(action, Node)
        environment = {text(name): text(value) for name, value in action.additional_env or []}
        self.action = action
        self.domain = environment.get("ROS_DOMAIN_ID")
        self.arguments = [text(part) for part in (action._Node__arguments or [] if ros else action.cmd)]
        self.what = (
            f"{text(action.node_package)}/{text(action.node_executable)}" if ros else Path(self.arguments[0]).name
        )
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


def programs_in(entity, context, handlers):
    """Goes through the launch file as ROS does, but only notes the programs and what waits for an event."""
    if isinstance(entity, ExecuteLocal):
        yield Program(entity, context)
    elif isinstance(entity, RegisterEventHandler):
        handlers.append(entity.event_handler)
    else:
        for part in entity.visit(context) or []:
            yield from programs_in(part, context, handlers)


def everything():
    return get_launch_description_from_python_launch_file(str(FILE))


def all_programs(**arguments):
    """Also those that wait for another program, as if that one had ended well."""
    context, handlers = LaunchContext(), []
    context.launch_configurations.update(arguments)
    programs = list(programs_in(everything(), context, handlers))
    for program in programs:  # the list grows on the way
        ended = ProcessExited(returncode=0, action=program.action, name="", cmd=[], cwd=None, env=None, pid=0)
        for handler in [handler for handler in handlers if handler.matches(ended)]:
            following = handler.handle(ended, context)
            for entity in following if isinstance(following, (list, tuple)) else [following]:
                programs += programs_in(entity, context, handlers)
    return programs


def built_px4(folder):
    """What the launch file looks for in a built PX4. The real one is not needed here."""
    build = folder / "build" / "px4_sitl_default"
    version = f'#define PX4_GIT_TAG_STR "{px4.VERSION}"\n'
    for file, content in (("bin/px4", ""), ("src/lib/version/build_git_version.h", version)):
        (build / file).parent.mkdir(parents=True)
        (build / file).write_text(content)
    return folder


class Run(NamedTuple):
    window: bool
    server: str  # domain of the Gazebo server, of all controllers and of the rover's programs
    mule: str
    drone: str
    programs: list


@pytest.fixture(scope="module", params=["with a window", "without a window, other domains"])
def run(request, tmp_path_factory):
    window = request.param == "with a window"
    arguments = {} if window else {"gui": "false", **OTHER_DOMAINS}
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(tempfile, "tempdir", str(tmp_path_factory.mktemp("made")))  # the room is written there
        patch.setenv("PX4_DIR", str(built_px4(tmp_path_factory.mktemp("px4"))))
        programs = all_programs(**arguments)
    return Run(window, *(("11", "12", "13") if window else OTHER_DOMAINS.values()), programs)


def test_one_gazebo_server_in_the_domain_of_the_controllers(run):
    (gazebo,) = (p for p in run.programs if p.what == "gz")
    assert gazebo.domain == run.server
    assert ("-s" in gazebo.arguments) is not run.window  # -s: only the server
    spawners = [p.domain for p in run.programs if p.what == "controller_manager/spawner"]
    assert len(spawners) >= 2 and set(spawners) == {run.server}


def test_every_domain_has_exactly_one_clock(run):
    clocks = Counter(p.domain for p in run.programs for _ in range(p.clocks()))
    assert clocks == {run.server: 1, run.mule: 1, run.drone: 1}


def test_every_robot_has_its_programs_in_its_own_domain(run):
    def domains(what):
        return [p.domain for p in run.programs if p.what == what]

    assert sorted(domains("robot_state_publisher/robot_state_publisher")) == [run.server, run.mule, run.drone]
    assert domains("moveit_ros_move_group/move_group") == [run.server]
    assert sorted(domains("nav2_collision_monitor/collision_monitor")) == [run.server, run.mule]
    assert sorted(domains("hive_sim_arena/wheel_board")) == [run.server, run.mule]
    assert domains("ros_gz_image/image_bridge") == [run.drone]


def test_the_grip_helper_runs_in_the_rovers_domain(run):
    (helper,) = (p for p in run.programs if p.what == "hive_sim_rover/grip_helper")
    assert helper.domain == run.server
    assert helper.parameters == {"world": "hive_arena", "use_sim_time": True}
    assert isinstance(helper.action._ExecuteLocal__on_exit, Shutdown)  # without it the rover would wait for a dead one


def test_only_px4_and_the_copies_between_domains_have_no_domain(run):
    without = [p for p in run.programs if p.domain is None]
    assert Counter(p.what for p in without) == {"px4": 1, "domain_bridge/domain_bridge": 2}  # PX4 does not use ROS
    assert sorted(p.arguments[:4] for p in without if p.what != "px4") == [
        ["--from", run.server, "--to", run.mule],
        ["--from", run.mule, "--to", run.server],
    ]


def test_every_robot_gets_its_own_start_place(run):
    places = {}
    for program in run.programs:
        if program.what == "ros_gz_sim/create":
            values = dict(zip(program.arguments[::2], program.arguments[1::2], strict=True))
            places[values["-name"]] = tuple(float(values[axis]) for axis in ("-x", "-y", "-Y"))
    assert places == {"rover_01": ROVER_START, "mule_01": MULE_START, "drone_01": DRONE_START}


@pytest.mark.parametrize("px4_dir", [None, "empty"])
def test_a_missing_px4_is_said_before_anything_starts(px4_dir, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))  # PX4 is looked for there when PX4_DIR is not set
    if px4_dir is None:
        monkeypatch.delenv("PX4_DIR", raising=False)
    else:
        monkeypatch.setenv("PX4_DIR", str(tmp_path / px4_dir))
    started = []
    with pytest.raises(FileNotFoundError, match="no built PX4 in .*#setup/px4, or set PX4_DIR"):
        for program in programs_in(everything(), LaunchContext(), []):
            started.append(program.what)
    assert started == []
