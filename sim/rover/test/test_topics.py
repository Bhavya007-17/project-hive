"""The rover stands on its bench. Its topics have to match contracts/gateway/topics.json in name, type and rate."""

import time
from pathlib import Path
from xml.etree import ElementTree

import xacro
from ament_index_python.packages import get_package_share_directory
from hive_sim_arena.simulation import Simulation
from hive_sim_arena.topic_check import check_topics, rows_of
from hive_sim_rover.rover import NAME

DOMAIN = 77
TOPICS = Path(__file__).resolve().parents[3] / "contracts" / "gateway" / "topics.json"
NO_BOARD = "comes from the wheel board or the stop node, the simulation has none"
BOARD_ROWS = {"hardware/e_stop", "hardware/e_stop_trigger", "hardware/e_stop_reset", "base/state"}
# The wheel controllers have no setting for it, on the real rover neither.
OTHER_DELIVERY = {
    "joint_states": "joint_state_broadcaster sends reliable, transient local, the list says best effort",
    "diff_drive_controller/odom": "diff_drive_controller sends reliable, transient local, the list says best effort",
}
SILENT = {"collision_monitor_state"}  # speaks only when the obstacle stop acts, and the rover stands on a free floor


def moving_frames():
    """The base, which the position filter moves, and every part behind a moving joint of the model."""
    model = Path(get_package_share_directory("rover_description")) / "urdf" / "rover.urdf.xacro"
    joints = ElementTree.fromstring(xacro.process_file(str(model), mappings={"sim": "true"}).toxml()).iter("joint")
    moving = {joint.find("child").get("link") for joint in joints if joint.get("type") not in (None, "fixed")}
    return {f"{NAME}/{link}" for link in {"base_link", *moving}}


def test_topics_of_the_standing_rover(tmp_path):
    with Simulation(DOMAIN, tmp_path) as simulation:
        place = "x:=-3.0", "y:=-3.0"
        simulation.start("ros2", "launch", "hive_sim_rover", "bench.launch.py", f"domain:={DOMAIN}", "gui:=false", *place)
        end_s = time.monotonic() + 100
        while not any("activated gripper_controller" in log.read_text() for log in tmp_path.glob("*.log")):
            assert time.monotonic() < end_s, simulation.logs()
            time.sleep(0.5)
        rows = {row["name"].removeprefix(f"/{NAME}/") for row in rows_of(TOPICS, NAME)}
        skip = dict.fromkeys(BOARD_ROWS & rows, NO_BOARD)
        names = {"diagnostics": "/diagnostics"}
        results = check_topics(TOPICS, NAME, DOMAIN, moving_frames(), skip=skip, renamed=names)
        states = {name.removeprefix(f"/{NAME}/"): state for name, state, _ in results}
        assert "wrong" not in states.values(), simulation.logs()
        assert {name for name, state in states.items() if state == "silent"} == SILENT
        others = {name: text.partition("; ")[0] for name, state, text in results if state == "delivery"}
        assert others == {f"/{NAME}/{name}": how for name, how in OTHER_DELIVERY.items()}
        assert {name for name, state in states.items() if state == "skipped"} == {*skip, "<node>/get_parameters"}
        assert states.keys() == rows
