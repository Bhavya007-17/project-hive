"""LiDAR, motion sensors and wrist camera: rates, formats, and that they look where the model says."""

import math

import cv2
import numpy as np
import pytest
from hive_sim_rover.bench import BOX_START, DECK
from hive_sim_rover.picker import FREE_POSE_M
from hive_sim_rover.planned_arm import PlannedArm
from hive_sim_rover.rover import ARM
from rclpy.qos import DurabilityPolicy, QoSProfile, qos_profile_sensor_data
from rclpy.time import Time
from sensor_msgs.msg import CameraInfo, CompressedImage, Imu, PointCloud2
from sensor_msgs_py.point_cloud2 import read_points_numpy
from tf2_msgs.msg import TFMessage

DOMAIN = 89
NODE = PlannedArm
NAME = "rover_01"
BOX_M = 0.127


def collect(rover, kind, topic, time_s, qos=qos_profile_sensor_data):
    """All messages of a topic during this time."""
    return listen(rover, kind, topic, time_s, qos)[0]


def listen(rover, kind, topic, time_s, qos):
    """All messages from the first one on, and the start and the end of this time."""
    seen = []
    listener = rover.create_subscription(kind, topic, seen.append, qos)
    assert rover.wait(lambda: seen, 5), f"nothing on {topic}"
    start_s = rover.now_s()
    rover.wait(lambda: rover.now_s() > start_s + time_s, time_s + 5)
    end_s = rover.now_s()
    rover.destroy_subscription(listener)
    return seen, start_s, end_s


def stamp_s(message):
    return Time.from_msg(message.header.stamp).nanoseconds / 1e9


def rate_between(times_s, start_s, end_s, rate_hz):
    """Messages a second. Fails when the topic was silent for a part of the time, at the ends too."""
    inside = [at for at in times_s if start_s <= at <= end_s]
    marks = [start_s, *inside, end_s]
    pause_s = max(after - before for before, after in zip(marks, marks[1:]))
    assert pause_s <= 3 / rate_hz + 0.1, f"silent for {pause_s:.2f} of {end_s - start_s:.1f} s"
    return (len(inside) - 1) / (inside[-1] - inside[0])


def test_rate_counts_the_whole_time():
    steady = [n / 10 for n in range(51)]
    assert rate_between(steady, 0.0, 5.0, 10) == pytest.approx(10)
    assert rate_between(steady[3:9], 0.25, 0.85, 10) == pytest.approx(10)  # exact also with few messages
    for part in (steady[:3], steady[40:], steady[:20] + steady[35:], []):
        with pytest.raises(AssertionError, match="silent"):
            rate_between(part, 0.0, 5.0, 10)


@pytest.mark.parametrize(
    "kind, topic, frame, rate_hz",
    [
        (PointCloud2, "unilidar/cloud", "unilidar_eye", 12.3),
        (Imu, "unilidar/imu", "unilidar_imu", 500),
        (Imu, "imu/data", "imu_link", 50),
        (CompressedImage, "wrist/image_raw/compressed", "wrist_camera_optical", 10),
        (CameraInfo, "wrist/camera_info", "wrist_camera_optical", 10),
    ],
)
def test_rates_and_frames(rover, kind, topic, frame, rate_hz):
    qos = QoSProfile(depth=1000, reliability=qos_profile_sensor_data.reliability)
    seen, start_s, end_s = listen(rover, kind, topic, 5.0, qos)
    measured_hz = rate_between([stamp_s(message) for message in seen], start_s, end_s, rate_hz)
    print(f"{topic}: {measured_hz:.1f} a second")
    assert measured_hz == pytest.approx(rate_hz, rel=0.05)
    assert seen[-1].header.frame_id == f"{NAME}/{frame}"


def turn(q):
    x, y, z, w = q.x, q.y, q.z, q.w
    return np.array(
        [
            [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
        ]
    )


def in_base_link(points, frame, fixed_frames):
    while frame != f"{NAME}/base_link":
        step = fixed_frames[frame]
        move = step.transform.translation
        points = points @ turn(step.transform.rotation).T + [move.x, move.y, move.z]
        frame = step.header.frame_id
    return points


def fixed_frames_of(rover):
    latched = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
    return {t.child_frame_id: t for m in collect(rover, TFMessage, "tf_static", 1.0, latched) for t in m.transforms}


def test_lidar_sees_floor_box_and_block_where_they_are(rover):
    fixed_frames = fixed_frames_of(rover)
    cloud = collect(rover, PointCloud2, "unilidar/cloud", 1.0)[-1]
    points = read_points_numpy(cloud, ("x", "y", "z"), skip_nans=True)
    points = points[np.isfinite(points).all(axis=1)]
    x, y, z = in_base_link(points, cloud.header.frame_id, fixed_frames).T
    floor = (x > 0.6) & (x < 3) & (y > -1.5) & (y < -0.6)
    print(f"{cloud.width * cloud.height} rays, {len(points)} hits, floor {floor.sum()} points at {z[floor].mean():.4f} m")
    # Worked out: 54 rays point at this piece of floor, and the box hides 20 of them.
    assert floor.sum() == pytest.approx(34, abs=5) and abs(z[floor].mean()) < 0.01
    off_x, off_y, yaw = x - BOX_START["x_m"], y - BOX_START["y_m"], BOX_START["yaw_rad"]
    from_middle = np.maximum(abs(off_x * math.cos(yaw) + off_y * math.sin(yaw)), abs(off_y * math.cos(yaw) - off_x * math.sin(yaw)))
    sides = (from_middle < 0.1) & (z > 0.02) & (z < 0.10)
    print(f"box sides {sides.sum()} points, {np.median(from_middle[sides]):.4f} m from its middle")
    assert np.median(from_middle[sides]) == pytest.approx(BOX_M / 2, abs=0.015)
    front = (abs(x - DECK[0]) < 0.05) & (z > 0.05) & (z < 0.19) & (y > 0.0) & (y < 0.45)
    print(f"block front {front.sum()} points at x {np.median(x[front]):.4f} m")
    assert np.median(x[front]) == pytest.approx(DECK[0], abs=0.015)


def test_wrist_camera_sends_gray_and_sees_the_box_before_the_jaws(rover):
    rover.wait_until_ready()
    _, bearing_rad = rover.geometry.polar(BOX_START["x_m"], BOX_START["y_m"])
    looks_down = rover.geometry.joints_at(0.30, 0.20, -bearing_rad)
    for place in (rover.geometry.joints_at(*FREE_POSE_M, turn) for turn in (rover.position["joint_1"], -bearing_rad)):
        rover.move_arm(place)
    rover.move_arm(looks_down)
    assert all(abs(rover.position[j] - looks_down[j]) < 0.01 for j in ARM)
    message = collect(rover, CompressedImage, "wrist/image_raw/compressed", 1.0)[-1]
    picture = cv2.imdecode(np.frombuffer(message.data, np.uint8), cv2.IMREAD_UNCHANGED)
    assert message.format == "mono8; jpeg compressed mono8"
    assert picture.shape == (400, 640)
    lens = collect(rover, CameraInfo, "wrist/camera_info", 1.0)[-1]
    assert (lens.width, lens.height) == (640, 400)
    assert lens.k[0] == pytest.approx(457, abs=2)  # 70 degrees across
    dark = picture < 0.6 * np.median(picture[:60, :60])
    # Worked out from the place of the lens in the model: the far edge of the box's top is at row 248, and in the middle of
    # rows 260 to 300 the top is 237 pixels wide. The jaws show only outside of columns 100 to 540.
    top_edge = np.argmax(dark[:, 320])
    columns = np.nonzero(dark[260:300, 100:540])[1] + 100
    width = len(columns) / 40
    print(f"box {width:.0f} pixels wide, middle at column {columns.mean():.0f}, top edge at row {top_edge}")
    assert not dark[:220, 100:540].any()
    assert top_edge == pytest.approx(248, abs=10)
    assert columns.mean() == pytest.approx(320, abs=20)
    assert width == pytest.approx(237, abs=20)
