"""The simulated drone's topics against contracts/gateway/topics.json: name, type and rate, then what is in them."""

import math
import time
from pathlib import Path

import cv2
import numpy as np
import pytest
import rclpy
from hive_sim_arena.simulation import Simulation
from hive_sim_arena.topic_check import check_topics
from rclpy.executors import SingleThreadedExecutor
from rclpy.qos import DurabilityPolicy, QoSProfile, qos_profile_sensor_data
from sensor_msgs.msg import CameraInfo, CompressedImage
from tf2_msgs.msg import TFMessage

DOMAIN = 96
LENS_HEIGHT_M = 0.125  # of the depth camera when the drone stands on its feet, from the model
STILL_S, STILL_MM = 2.0, 2  # guess: the drone stands when the depth changed no more than this for so long
HERE = Path(__file__).resolve().parent
TOPICS_FILE = HERE.parents[2] / "contracts" / "gateway" / "topics.json"


@pytest.fixture(scope="module", autouse=True)
def reader(tmp_path_factory):
    """The drone stands in its room, and this one node reads its topics in all tests.

    A new one for each test sometimes heard nothing for 30 s. Fast DDS 2.14.6 deletes the shared memory port of a program
    that ends, and one that starts at the same moment can be left with the deleted port.
    """
    context = rclpy.Context()
    rclpy.init(context=context, domain_id=DOMAIN)
    node, executor = rclpy.create_node("topic_reader", context=context), SingleThreadedExecutor(context=context)
    executor.add_node(node)
    with Simulation(DOMAIN, tmp_path_factory.mktemp("standing_drone")) as sim:
        sim.start("ros2", "launch", HERE / "standing_drone.launch.py")
        yield node
    print(sim.logs())
    executor.shutdown()
    node.destroy_node()
    rclpy.shutdown(context=context)


def test_names_types_and_rates():
    results = check_topics(TOPICS_FILE, "drone_01", DOMAIN, frames=())  # the drone itself sends no tf, see below
    wrong = [result for result in results if result[1] == "wrong"]
    assert not wrong
    assert sorted(name for name, state, _ in results if state == "skipped") == [
        "/drone_01/<node>/get_parameters",
        "/drone_01/odometry",  # Thomas's gateway makes these two on the desktop from MAVLink
        "/drone_01/tf",
    ]


def newest(reader, wanted, ready=lambda heard: True, limit_s=30):
    """One message of each topic, the newest when all came and ready(heard) says yes.

    wanted: {topic: (type, how to listen)}. ready sees each new message once. limit_s is real time.
    """
    heard, done = {}, []

    def hear(topic, message):
        heard[topic] = message
        if ready(heard) and len(heard) == len(wanted):
            done.append(True)

    subscriptions = [
        reader.create_subscription(kind, topic, lambda message, topic=topic: hear(topic, message), how)
        for topic, (kind, how) in wanted.items()
    ]
    end = time.monotonic() + limit_s
    while not done and time.monotonic() < end:
        reader.executor.spin_once(timeout_sec=0.1)
    for subscription in subscriptions:
        reader.destroy_subscription(subscription)
    assert set(heard) == set(wanted)
    assert done, f"all topics came, but they were not ready within {limit_s} s"
    return heard


def millimeters_in(message):
    packed = bytes(message.data)
    return cv2.imdecode(np.frombuffer(packed[packed.index(b"\x89PNG") :], np.uint8), cv2.IMREAD_UNCHANGED)


class Standing:
    """The drone starts 1 cm above the floor. It stands when the depth in the middle of row 40 has not changed for a while.

    The time is that of the pictures, so it is the simulator's.
    """

    def __init__(self, depth):
        self.depth, self.seen = depth, []  # (time of the picture, millimeters)

    def __call__(self, heard):
        if self.depth not in heard:
            return False
        stamp = heard[self.depth].header.stamp
        now = stamp.sec + stamp.nanosec / 1e9
        if not self.seen or now > self.seen[-1][0]:
            self.seen.append((now, int(millimeters_in(heard[self.depth])[40, 212])))
        since = [then for then, value in self.seen if then <= now - STILL_S]
        last = [value for then, value in self.seen if since and then >= since[-1]]
        return bool(last) and max(last) - min(last) <= STILL_MM


def test_pictures_have_the_size_of_the_list(reader):
    color, depth, down = (
        f"/drone_01/{name}"
        for name in (
            "front/color/image_raw/compressed",
            "front/depth/image_rect_raw/compressedDepth",
            "down/image_raw/compressed",
        )
    )
    front_lens, down_lens = "/drone_01/front/color/camera_info", "/drone_01/down/camera_info"
    pictures = dict.fromkeys((color, depth, down), (CompressedImage, qos_profile_sensor_data))
    lenses = dict.fromkeys((front_lens, down_lens), (CameraInfo, qos_profile_sensor_data))
    standing = Standing(depth)
    heard = newest(reader, pictures | lenses, standing)

    for topic, lens, size in ((color, front_lens, (848, 480)), (down, down_lens, (728, 544))):
        assert "jpeg" in heard[topic].format
        picture = cv2.imdecode(np.frombuffer(heard[topic].data, np.uint8), cv2.IMREAD_COLOR)
        assert picture.shape == (size[1], size[0], 3)
        assert (heard[lens].width, heard[lens].height) == size
        assert heard[topic].header.frame_id == heard[lens].header.frame_id

    assert heard[depth].format.startswith("16UC1; compressedDepth")
    millimeters = millimeters_in(heard[depth])
    assert millimeters.shape == (240, 424) and millimeters.dtype == np.uint16
    # On the ground the lens is LENS_HEIGHT_M over the floor and looks 30 degrees down. In row 40 it looks at the floor
    # beyond its shortest distance of 0.4 m, and before the wall
    down_per_forward = (40 + 0.5 - 120) / (212 / math.tan(math.radians(87) / 2))
    floor_m = LENS_HEIGHT_M / (math.sin(math.radians(30)) + down_per_forward * math.cos(math.radians(30)))
    print(
        f"DEPTH: {[(round(when, 1), value) for when, value in standing.seen]}, the floor is {1000 * floor_m:.0f} mm away"
    )
    assert millimeters[40, 212] == pytest.approx(1000 * floor_m, rel=0.05)


def test_down_camera_moves_in_tf(reader):
    """The angles are measured, and Gazebo measures only what moves. The drone stands level, so they are near zero."""
    message = newest(reader, {"/drone_01/tf": (TFMessage, 10)})["/drone_01/tf"]
    joints = {(one.header.frame_id, one.child_frame_id): one.transform.rotation.w for one in message.transforms}
    assert set(joints) == {
        ("drone_01/base_link", "drone_01/gimbal_roll_link"),
        ("drone_01/gimbal_roll_link", "drone_01/gimbal_pitch_link"),
    }
    assert min(joints.values()) > math.cos(math.radians(1) / 2)


def test_cameras_are_in_tf_static(reader):
    once = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
    message = newest(reader, {"/drone_01/tf_static": (TFMessage, once)})["/drone_01/tf_static"]
    frames = {one.child_frame_id for one in message.transforms}
    lenses = ("front_color", "front_depth", "down")
    assert {f"drone_01/{lens}_optical_frame" for lens in lenses} <= frames
