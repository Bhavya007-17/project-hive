"""The mule drives to the rover at the handoff place, gets the red box from the test and brings it home.

The rover only stands there. The test sets the box on the deck, so nothing is said here about the arm."""

import subprocess
import time
from xml.etree import ElementTree

import pytest
import xacro
from ament_index_python.packages import get_package_share_directory
from hive_sim_arena import trips
from hive_sim_arena.rooms import BOX_SIZE_M, ROVER_HANDOFF, WORLD
from hive_sim_arena.simulation import Simulation
from hive_sim_arena.true_places import TruePlaces
from hive_sim_bringup.scorer import DECK_HEIGHT_M, DECK_SIZE_M, score

ROVER_DOMAIN, MULE_DOMAIN = 86, 87
BOX_ON_DECK_M = 0.254 - 0.0508 - 0.015 - BOX_SIZE_M / 2  # docs/notes/mule.md, "Handoff reach with the rover"


def model(robot):
    file = f"{get_package_share_directory(f'{robot}_description')}/urdf/{robot}.urdf.xacro"
    return ElementTree.fromstring(xacro.process_file(file, mappings={"sim": "true"}).toxml())


def places(robot):
    """{link: its place in the link it hangs on}"""
    joints = [
        joint for joint in robot.iter("joint") if joint.find("child") is not None and joint.find("origin") is not None
    ]
    return {
        j.find("child").get("link"): [float(v) for v in j.find("origin").get("xyz", "0 0 0").split()] for j in joints
    }


def test_sizes_are_those_of_the_models():
    assert trips.DECK_FRONT_M == DECK_SIZE_M / 2
    laser_x, _, laser_z = places(model("mule"))["laser"]
    assert laser_x == trips.LASER_X_M
    rover = model("rover")
    body_z = places(rover)["body"][2]
    boxes = []
    for collision in rover.find("link[@name='body']").iter("collision"):
        _, wide, high = map(float, collision.find("geometry/box").get("size").split())
        z = body_z + float(collision.find("origin").get("xyz", "0 0 0").split()[2])
        boxes.append((z - high / 2, z + high / 2, wide / 2))
    assert max(wide for *_, wide in boxes) == trips.ROVER_LEFT_SIDE_M
    assert [wide for low, high, wide in boxes if low < laser_z < high] == [trips.SEEN_SIDE_M]


def test_mule_fetches_the_box_and_brings_it_home(tmp_path):
    track = []

    def trip(name, limit_s):
        done = subprocess.run(
            ["ros2", "run", "hive_sim_arena", name],
            env=sim.env | {"ROS_DOMAIN_ID": str(MULE_DOMAIN)},
            capture_output=True,
            text=True,
            timeout=limit_s,
        )
        print(done.stderr[-600:])
        assert done.returncode == 0, done.stderr[-2000:] + sim.logs()

    with Simulation(ROVER_DOMAIN, tmp_path) as sim:
        launch = ("ros2", "launch")
        sim.start(*launch, "hive_sim_arena", "room.launch.py", "seed:=7", "gui:=false", f"domain:={ROVER_DOMAIN}")
        place = [f"{axis}:={value}" for axis, value in zip(("x", "y", "yaw"), ROVER_HANDOFF, strict=True)]
        sim.start(*launch, "rover_bringup", "rover.launch.py", "sim:=true", f"domain:={ROVER_DOMAIN}", *place)
        domains = (f"domain:={MULE_DOMAIN}", f"controller_domain:={ROVER_DOMAIN}")
        sim.start(*launch, "mule_bringup", "mule.launch.py", "sim:=true", *domains, "y:=-0.5")
        with TruePlaces(env=sim.env, on_places=lambda *place: track.append(place)) as truth:
            end = time.monotonic() + 100
            while not (truth.of("mule_01") and truth.of("rover_01")):
                assert time.monotonic() < end, sim.logs()
                time.sleep(0.2)

            trip("mule_to_rover", 150)
            mule, rover = truth.of("mule_01"), truth.of("rover_01")
            gap = rover.x_m - trips.ROVER_LEFT_SIDE_M - mule.x_m - trips.DECK_FRONT_M
            print(f"true gap {gap:.4f} m, mule {mule}, rover {rover}")
            assert gap == pytest.approx(trips.HANDOFF_GAP_M, abs=0.015)
            assert mule.y_m == pytest.approx(ROVER_HANDOFF[1], abs=0.02)

            x, y, z = mule.x_m + BOX_ON_DECK_M, mule.y_m, DECK_HEIGHT_M + BOX_SIZE_M / 2 + 0.002
            request = f'name: "red_box", position: {{x: {x}, y: {y}, z: {z}}}, orientation: {{w: 1}}'
            types = ("--reqtype", "gz.msgs.Pose", "--reptype", "gz.msgs.Boolean", "--timeout", "5000")
            service = ("gz", "service", "-s", f"/world/{WORLD}/set_pose", *types, "--req", request)
            answer = subprocess.run(service, env=sim.env, capture_output=True, text=True, timeout=20)
            assert "true" in answer.stdout, answer
            time.sleep(3)
            on_deck = truth.of("red_box").x_m - truth.of("mule_01").x_m

            trip("mule_home", 200)
            time.sleep(3)
            slid = truth.of("red_box").x_m - truth.of("mule_01").x_m - on_deck
            print(f"home: {truth.of('mule_01')}, the box slid {slid * 1000:.2f} mm")
        checks = score(track)
        print(*checks, sep="\n")
        assert all(check.ok for check in checks)
