"""The stop zones and the scan filter of driving.yaml against the outline of the mule's model.

The margins around the outline are those of site/notes/mule.md and site/notes/software/mule.md."""

import ast
import itertools
import math
from pathlib import Path

import numpy as np
import pytest
import xacro
import yaml
from ament_index_python.packages import get_package_share_directory
from urdf_parser_py.urdf import URDF, Box

DRIVING = Path(__file__).parents[1] / "config" / "driving.yaml"
STOP_MARGIN_M = 0.05
DOCKING_MARGIN_M = 0.02
DOCKING_MPS = 0.05
BEFORE_CONTACT_S = 1.0
ROUNDED_M = 0.002  # the file has whole millimeters


def settings(node):
    return yaml.safe_load(DRIVING.read_text())[f"/mule_01/{node}"]["ros__parameters"]


def points_of(polygon):
    return np.array(ast.literal_eval(polygon["points"]))


def turned(points, rpy):
    roll, pitch, yaw = rpy or (0, 0, 0)
    about_x = [[1, 0, 0], [0, math.cos(roll), -math.sin(roll)], [0, math.sin(roll), math.cos(roll)]]
    about_y = [[math.cos(pitch), 0, math.sin(pitch)], [0, 1, 0], [-math.sin(pitch), 0, math.cos(pitch)]]
    about_z = [[math.cos(yaw), -math.sin(yaw), 0], [math.sin(yaw), math.cos(yaw), 0], [0, 0, 1]]
    return points @ (np.array(about_z) @ np.array(about_y) @ np.array(about_x)).T


def edge_points(shape):
    if isinstance(shape, Box):
        return np.array(list(itertools.product(*[(-size / 2, size / 2) for size in shape.size])))
    circle = [(shape.radius * math.cos(a), shape.radius * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 73)]
    return np.array([(x, y, z) for x, y in circle for z in (-shape.length / 2, shape.length / 2)])


@pytest.fixture(scope="module")
def outline():
    """Edge points of every part of the real mule in base_link, seen from above."""
    model = Path(get_package_share_directory("mule_description")) / "urdf" / "mule.urdf.xacro"
    robot = URDF.from_xml_string(xacro.process_file(str(model)).toxml().encode())
    joints = {joint.child: joint for joint in robot.joints}
    points = []
    for link in robot.links:
        for collision in link.collisions:
            here, origin, name = edge_points(collision.geometry), collision.origin, link.name
            while True:
                if origin:
                    here = turned(here, origin.rpy) + (origin.xyz or (0, 0, 0))
                if name == "base_link":
                    break
                name, origin = joints[name].parent, joints[name].origin
            points.append(here[:, :2])
    return np.vstack(points)


def rectangle(outline, ahead_m=0.0, behind_m=0.0, aside_m=0.0):
    """Its corners in the order of driving.yaml: front left, front right, rear right, rear left."""
    (rear, right), (front, left) = outline.min(axis=0) - (behind_m, aside_m), outline.max(axis=0) + (ahead_m, aside_m)
    return pytest.approx(np.array([(front, left), (front, right), (rear, right), (rear, left)]), abs=ROUNDED_M)


@pytest.mark.parametrize(
    ("name", "ahead_m", "behind_m", "aside_m"),
    [
        ("docking", DOCKING_MARGIN_M, DOCKING_MARGIN_M, DOCKING_MARGIN_M),
        ("forward", STOP_MARGIN_M, 0, STOP_MARGIN_M),
        ("backward", 0, STOP_MARGIN_M, STOP_MARGIN_M),
    ],
)
def test_a_stop_zone_is_the_outline_and_its_margin(outline, name, ahead_m, behind_m, aside_m):
    zone = points_of(settings("collision_monitor")["stop_zone"][name])
    assert zone == rectangle(outline, ahead_m, behind_m, aside_m)


def test_the_zone_for_turning_lies_around_the_circle_that_the_corners_sweep(outline):
    around = points_of(settings("collision_monitor")["stop_zone"]["turning"])
    middles = (around + np.roll(around, 1, axis=0)) / 2  # of its sides, there it is nearest
    swept_m = np.hypot(*outline.T).max()
    assert np.hypot(*middles.T) == pytest.approx(swept_m + STOP_MARGIN_M, abs=ROUNDED_M)


def test_the_small_zone_counts_only_at_docking_speed():
    docking = settings("collision_monitor")["stop_zone"]["docking"]
    assert (docking["linear_min"], docking["linear_max"]) == (-DOCKING_MPS, DOCKING_MPS)


def test_it_slows_down_for_what_the_outline_itself_would_touch(outline):
    brake = settings("collision_monitor")["brake_zone"]
    assert points_of(brake) == rectangle(outline)
    assert brake["time_before_collision"] == BEFORE_CONTACT_S


def test_the_filter_cuts_out_the_mule_and_nothing_that_the_docking_zone_must_see(outline):
    """site/notes/software/mule.md: "must not hide the rover's side"."""
    cut = settings("scan_filter")["filter1"]["params"]
    docking = points_of(settings("collision_monitor")["stop_zone"]["docking"])
    low, high = (cut["min_x"], cut["min_y"]), (cut["max_x"], cut["max_y"])
    assert (low < outline.min(axis=0)).all() and (outline.max(axis=0) < high).all()
    assert (docking.min(axis=0) < low).all() and (high < docking.max(axis=0)).all()
