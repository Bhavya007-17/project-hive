"""Takes pictures of a red and a gray box in the room's light. A gray picture must not tell them apart."""

import time

import numpy as np
import pytest
import rclpy
from hive_sim_arena.simulation import Simulation
from hive_sim_arena.world import world_sdf
from rclpy.executors import SingleThreadedExecutor
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image

DOMAIN = 81
BOX_X = 3.0
BOX_Y = {"red_box": -1.0, "gray_box_1": 1.0}
# camera from the middle of the box: back, up, pitch. The first is near like the wrist camera, the second far and
# steep like the drone's.
VIEWS = {"near": (0.5, 0.35, 0.55), "far": (1.5, 2.2, 0.98)}


def camera(name, y, view):
    back, up, pitch = view
    return f"""<model name="{name}"><static>true</static><pose>{BOX_X - back} {y} {up} 0 {pitch} 0</pose>
<link name="link"><sensor name="camera" type="camera"><topic>{name}</topic><update_rate>5</update_rate><camera>
<horizontal_fov>0.6</horizontal_fov><image><width>320</width><height>240</height><format>R8G8B8</format></image>
<clip><near>0.05</near><far>20</far></clip></camera></sensor></link></model>"""


@pytest.fixture(scope="module")
def pictures(tmp_path_factory):
    folder = tmp_path_factory.mktemp("colors")
    boxes = [{"name": n, "x_m": BOX_X, "y_m": y, "z_m": 0.0635, "yaw_rad": 0.4} for n, y in BOX_Y.items()]
    cameras = {f"{view}_{box}": camera(f"{view}_{box}", y, VIEWS[view]) for view in VIEWS for box, y in BOX_Y.items()}
    world = folder / "colors.sdf"
    world.write_text(world_sdf({"boxes": boxes}).replace("</world>", "".join(cameras.values()) + "</world>"))
    found = {}
    with Simulation(DOMAIN, folder) as sim:
        sim.start("gz", "sim", "-s", "-r", "--headless-rendering", world, env={"LIBGL_ALWAYS_SOFTWARE": "1"})
        bridges = [f"/{name}@sensor_msgs/msg/Image[gz.msgs.Image" for name in cameras]
        sim.start("ros2", "run", "ros_gz_bridge", "parameter_bridge", *bridges)
        rclpy.init(domain_id=DOMAIN)
        node, executor = rclpy.create_node("looker"), SingleThreadedExecutor()
        executor.add_node(node)
        try:
            for name in cameras:
                node.create_subscription(
                    Image, f"/{name}", lambda picture, name=name: found.update({name: picture}), qos_profile_sensor_data
                )
            end = time.monotonic() + 60
            while len(found) < len(cameras) and time.monotonic() < end:
                executor.spin_once(timeout_sec=0.2)
        finally:
            executor.shutdown()
            node.destroy_node()
            rclpy.shutdown()
        assert len(found) == len(cameras), f"only {sorted(found)}\n{sim.logs()}"
    return {
        name: np.frombuffer(picture.data, np.uint8).reshape(picture.height, picture.width, 3).astype(float)
        for name, picture in found.items()
    }


def inside(mask):
    """Without the outermost pixels: there the box is mixed with the floor behind it."""
    smaller = mask.copy()
    for axis, step in ((0, 1), (0, -1), (1, 1), (1, -1)):
        smaller &= np.roll(mask, step, axis)
    return smaller


@pytest.mark.parametrize("view", VIEWS)
def test_red_and_gray_are_equally_bright(pictures, view):
    red, gray = pictures[f"{view}_red_box"], pictures[f"{view}_gray_box_1"]
    on_box = inside(red[..., 0] - red[..., 1] > 50)
    assert on_box.sum() > 500
    brightness = [picture[on_box] @ (0.299, 0.587, 0.114) for picture in (red, gray)]
    shades = np.unique(np.round(brightness[0] / 5))
    difference = np.abs(brightness[0] - brightness[1])
    print(f"{view}: {on_box.sum()} pixels, {len(shades)} shades, difference mean {difference.mean():.2f}, "
          f"most {difference.max():.2f} of 255")
    assert len(shades) >= 2, "the faces of the box must have different light"
    assert difference.max() <= 2


def test_a_color_camera_tells_them_apart(pictures):
    red, gray = pictures["near_red_box"], pictures["near_gray_box_1"]
    on_box = inside(red[..., 0] - red[..., 1] > 50)
    spread = gray[on_box].max(axis=1) - gray[on_box].min(axis=1)
    assert spread.max() <= 2
