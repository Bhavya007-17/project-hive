"""Five boxes at random places in reach have to end on the deck. The judge is Gazebo's true place of the box."""

import math
import random
import subprocess

import pytest
from hive_sim_arena.true_places import TruePlaces
from hive_sim_rover.bench import BLOCK_START_M, BOX_START, DECK, DECK_HEIGHT_M, NAME
from hive_sim_rover.grip_helper import seen_from
from hive_sim_rover.loader import Loader
from hive_sim_rover.picker import BOX_M, FREE_POSE_M, SQUARE_RAD, Box, Deck
from hive_sim_rover.rover import ARM
from moveit_msgs.msg import PlanningSceneComponents
from moveit_msgs.srv import GetPlanningScene

DOMAIN = 90
NODE = Loader
ARM_AXIS_X_M = 0.131
ASIDE_M = (0.0, 3.0, DECK_HEIGHT_M / 2)
DECKS_LEFT_M = (0.0, 0.12, -0.12, 0.06, -0.06)  # so far beside the rover the deck may stand, one for each box


def random_places(count, seed=1):
    """In reach of the arm and with one side toward it, as the rover stands after it has lined up."""
    dice = random.Random(seed)
    places = []
    for _ in range(count):
        reach, bearing = dice.uniform(0.365, 0.42), math.radians(dice.uniform(-50, 25))
        yaw = bearing + dice.randrange(4) * math.pi / 2 + dice.uniform(-0.98, 0.98) * SQUARE_RAD
        places.append(Box(ARM_AXIS_X_M + reach * math.cos(bearing), reach * math.sin(bearing), yaw))
    return places


def set_place(name, x_m, y_m, z_m, yaw_rad=0.0):
    request = (
        f'name: "{name}", position: {{x: {x_m}, y: {y_m}, z: {z_m}}}, '
        f"orientation: {{z: {math.sin(yaw_rad / 2)}, w: {math.cos(yaw_rad / 2)}}}"
    )
    done = subprocess.run(
        ["gz", "service", "-s", f"/world/{NAME}/set_pose", "--reqtype", "gz.msgs.Pose", "--reptype", "gz.msgs.Boolean"]
        + ["--timeout", "5000", "--req", request],
        capture_output=True,
        text=True,
    )
    assert "true" in done.stdout, done.stdout + done.stderr


def set_box(box):
    set_place("red_box", box.x_m, box.y_m, BOX_M / 2, box.yaw_rad)


@pytest.fixture(scope="module")
def truth(rover):
    rover.wait_until_ready()
    with TruePlaces(NAME) as places:
        assert rover.wait(lambda: places.of("red_box"), 20)
        yield places


def pause(rover, time_s):
    end_s = rover.now_s() + time_s
    rover.wait(lambda: rover.now_s() > end_s, time_s + 5)


@pytest.fixture(autouse=True)
def empty_jaws_up(rover, truth):
    """After a pick that failed the jaws may still hold the box, or stand where the next test puts it. The block goes back to
    where the arm has room beside it."""
    set_place("block", *BLOCK_START_M)
    rover.open_jaws()
    rover.show_box_in_jaws()  # MoveIt refuses to forget a box that it does not know
    rover.forget_box()
    rover.move_arm(rover.geometry.joints_at(*FREE_POSE_M, rover.position["joint_1"]))
    pause(rover, 0.5)


@pytest.mark.parametrize("box, left_m", zip(random_places(5), DECKS_LEFT_M))
def test_box_ends_on_the_deck(rover, truth, box, left_m):
    """The block comes after the pick, like the mule. Before that it would stand where some of the boxes are. Its middle is the
    middle of the deck."""
    set_place("block", *ASIDE_M)
    set_box(box)
    pause(rover, 0.5)
    began_s = rover.now_s()
    rover.pick(box)
    pause(rover, 0.2)
    assert truth.of("red_box").z_m == pytest.approx(FREE_POSE_M[1], abs=0.01)
    with pytest.raises(RuntimeError, match="already hold a box"):
        rover.pick(box)
    x_m, y_m, z_m, yaw_rad = DECK
    deck = Deck(x_m, y_m + left_m, z_m, yaw_rad)
    set_place("block", BLOCK_START_M[0], left_m, BLOCK_START_M[2])
    pause(rover, 0.5)
    rover.place(deck)
    took_s = rover.now_s() - began_s
    pause(rover, 1.0)
    on_deck, stands = truth.of("red_box"), truth.of("rover_01")
    want_x, want_y = deck.box_place()
    off_x, off_y = on_deck.x_m - want_x, on_deck.y_m - want_y
    print(f"rover stands at {1000 * stands.x_m:+.1f} {1000 * stands.y_m:+.1f} mm, yaw {stands.yaw_rad:+.4f} rad")
    print(f"deck {1000 * left_m:+.0f} mm to the left, box {1000 * off_x:+.1f} {1000 * off_y:+.1f} mm off, height {on_deck.z_m:.4f} m, tilt {on_deck.tilt_rad:.4f}, {took_s:.0f} s")
    assert on_deck.z_m == pytest.approx(DECK_HEIGHT_M + BOX_M / 2, abs=0.002)
    assert on_deck.tilt_rad < 0.01
    assert math.hypot(off_x, off_y) < 0.010


def box_start():
    return Box(BOX_START["x_m"], BOX_START["y_m"], BOX_START["yaw_rad"])


def test_refuses_a_box_with_no_side_toward_the_arm(rover, truth):
    """The arm cannot turn its hand to the side."""
    before, box = dict(rover.position), box_start()
    with pytest.raises(RuntimeError, match=r"no side of the box looks toward the arm, the best one is turned by \+0.15 rad"):
        rover.pick(Box(box.x_m, box.y_m, box.yaw_rad + 0.15))
    assert all(abs(rover.position[j] - before[j]) < 0.001 for j in ARM)


def test_says_so_when_there_is_no_box(rover, truth):
    set_box(Box(1.5, -1.0))
    pause(rover, 0.5)
    before = truth.of("red_box")
    with pytest.raises(RuntimeError, match="no box between the jaws"):
        rover.pick(box_start())
    pause(rover, 0.5)
    assert truth.of("red_box") == pytest.approx(before, abs=0.001)  # nobody pulled it in
    rover.open_jaws()


def test_refuses_to_move_into_the_deck(rover, truth):
    rover.show_deck(Deck(*DECK))
    x, y = Deck(*DECK).box_place()
    before = dict(rover.position)
    with pytest.raises(RuntimeError, match="MoveIt error"):
        rover.move_arm(rover.geometry.joints_over(x, y, 0.22))
    assert all(abs(rover.position[j] - before[j]) < 0.001 for j in ARM)


def known_things(rover):
    """The names of the obstacles that MoveIt knows, and of the things that it takes for held."""
    parts = PlanningSceneComponents.WORLD_OBJECT_NAMES | PlanningSceneComponents.ROBOT_STATE_ATTACHED_OBJECTS
    service = rover.create_client(GetPlanningScene, "get_planning_scene")
    assert rover.wait(service.service_is_ready, 10)
    answer = service.call_async(GetPlanningScene.Request(components=PlanningSceneComponents(components=parts)))
    assert rover.wait(answer.done, 10)
    rover.destroy_client(service)
    scene = answer.result().scene
    return {thing.id for thing in scene.world.collision_objects}, {
        held.object.id for held in scene.robot_state.attached_collision_objects
    }


def test_forgets_what_a_failed_script_has_left_in_the_scene(rover, truth):
    set_box(Box(1.5, -1.0))
    rover.show_deck(Deck(*DECK))
    rover.show_box_in_jaws()
    assert known_things(rover) == ({"deck"}, {"box"})
    with pytest.raises(RuntimeError, match="no mule in sight"):
        rover.load()
    assert known_things(rover) == (set(), {"box"})  # loading begins with a held box
    rover.show_deck(Deck(*DECK))
    with pytest.raises(RuntimeError, match="no box between the jaws"):
        rover.pick(box_start())
    assert known_things(rover) == (set(), set())


def test_the_box_stays_level_when_the_jaws_hold_it_square(rover, truth):
    """Exactly parallel to the box, flat jaws in Gazebo once left the arm without force, and it sank with the box."""
    start = box_start()
    square = Box(start.x_m, start.y_m, math.atan2(start.y_m, start.x_m - ARM_AXIS_X_M))
    set_box(square)
    pause(rover, 0.5)
    stands, box, tilts_rad = truth.of("rover_01"), truth.of("red_box"), []
    x, y, _ = seen_from(stands, box.x_m, box.y_m, box.z_m)
    truth.on_places = lambda _, places: tilts_rad.append(places["red_box"].tilt_rad)
    rover.pick(Box(x, y, box.yaw_rad - stands.yaw_rad))
    rover.place(Deck(*DECK))
    print(f"largest tilt of the box {max(tilts_rad):.4f} rad")
    assert max(tilts_rad) < 0.02  # guess
