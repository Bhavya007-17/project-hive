"""The rover alone in the demo room drives to the red box, up to it and to the handoff place by odometry/filtered.

Its true place is not compared. The test looks at where the rover believes it is, and at where its own LiDAR then sees the
red box and the walls of the written room."""

import math

import numpy as np
import pytest
from hive_sim_arena.rooms import ROVER_HANDOFF, ROVER_LOOKS_FROM_M, ROVER_START, WALL_X_M, WALL_Y_M, make_room
from hive_sim_rover.picker import Box
from hive_sim_rover.route import Driver, before_box_side, difference, line, turn_to, up_to_box, way_to_box, way_to_handoff
from nav2_msgs.msg import CollisionMonitorState
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import PointCloud2
from sensor_msgs_py.point_cloud2 import read_points_numpy
from test_sensors import collect, fixed_frames_of, in_base_link

DOMAIN = 88
SEED = 2  # the red box stands far away and to the side
NODE = Driver
X_M, Y_M, YAW_RAD = ROVER_START
LAUNCH = [
    ("hive_sim_arena", "room.launch.py", f"seed:={SEED}", "gui:=false"),
    ("rover_bringup", "rover.launch.py", "sim:=true", f"x:={X_M}", f"y:={Y_M}", f"yaw:={YAW_RAD}"),
]
BOX_OFF_M = 0.08  # test_route.py tries the ways to the box with a place that is this much off
# At the handoff place the mule measures the gap to the rover itself, and the arm sets the box down on a deck that stands this
# much beside the rover's middle (test_picking.py).
OFF_M, OFF_RAD = 0.12, 0.05  # the angle is a guess


def looks(rover, frames, seconds=2.0):
    """All LiDAR points of the standing rover, in the room as the rover believes it, x, y and z in columns."""
    clouds = collect(rover, PointCloud2, "unilidar/cloud_filtered", seconds, qos_profile_sensor_data)
    assert len(clouds) > 10, "the LiDAR is silent"
    points = [read_points_numpy(cloud, ("x", "y", "z"), skip_nans=True) for cloud in clouds]
    x, y, z = in_base_link(np.concatenate(points), clouds[0].header.frame_id, frames).T
    at_x, at_y, yaw = rover.pose
    cos, sin = math.cos(yaw), math.sin(yaw)
    return np.column_stack([at_x + cos * x - sin * y, at_y + sin * x + cos * y, z])


def box_off_m(points, box):
    """How far beside its written place the LiDAR sees a box: middle between its outermost points, along its own sides."""
    x, y = points[:, 0] - box["x_m"], points[:, 1] - box["y_m"]
    near = (np.hypot(x, y) < 0.3) & (points[:, 2] > 0.04) & (points[:, 2] < 0.2)
    assert near.sum() > 30, "the LiDAR does not see the red box"
    cos, sin = math.cos(box["yaw_rad"]), math.sin(box["yaw_rad"])
    along, across = (cos * x + sin * y)[near], (cos * y - sin * x)[near]
    middle = [(side.min() + side.max()) / 2 for side in (along, across)]
    print(f"red box: {near.sum()} points, sizes {np.ptp(along):.3f} and {np.ptp(across):.3f} m, middle {np.round(middle, 3)} m off")
    return math.hypot(*middle)


def walls_off(points, pose):
    """How far beside its written place the LiDAR sees the walls, along x and along y, and turned by how much. It leans
    forward, so it does not see the ones behind the rover. At least one in each direction has to be there."""
    x, y, z = points.T
    high = (z > 0.2) & (z < 0.9)  # over the boxes
    off = {"x": [], "y": []}
    turned = []
    for name, across, along, here, places, ends, sign in (
        ("x", x, y, pose[1], WALL_X_M, WALL_Y_M, -1),
        ("y", y, x, pose[0], WALL_Y_M, WALL_X_M, 1),
    ):
        for place in places:
            near = high & (abs(across - place) < 0.3) & (along > ends[0] + 0.5) & (along < ends[1] - 0.5)
            if near.sum() > 100:
                slope, middle = np.polyfit(along[near] - here, across[near], 1)
                off[name].append(middle - place)
                turned.append(sign * math.atan(slope))
    print(f"walls: x {np.round(off['x'], 3)} m, y {np.round(off['y'], 3)} m, turned {np.round(turned, 4)} rad")
    assert off["x"] and off["y"], "the LiDAR sees no wall in one direction"
    return abs(np.mean(off["x"])), abs(np.mean(off["y"])), abs(np.mean(turned))


def written(box, pose):
    """The box as the rover would see it from this pose if its odometry were right."""
    x, y, yaw = box["x_m"] - pose[0], box["y_m"] - pose[1], pose[2]
    return Box(x * math.cos(yaw) + y * math.sin(yaw), y * math.cos(yaw) - x * math.sin(yaw), box["yaw_rad"] - yaw)


def test_drives_to_the_box_and_to_the_handoff_place(rover):
    red = make_room(SEED)["boxes"][0]
    box = red["x_m"], red["y_m"]
    frames, states = fixed_frames_of(rover), []
    rover.create_subscription(CollisionMonitorState, "collision_monitor_state", states.append, 10)

    began_s = rover.now_s()
    rover.stands_at(ROVER_START)
    rover.follow(way_to_box(box))
    print(f"room {SEED}: {rover.now_s() - began_s:.0f} s to the red box at {box}, believes to be at {np.round(rover.pose, 3)}")
    assert math.dist(rover.pose[:2], box) == pytest.approx(ROVER_LOOKS_FROM_M, abs=0.03)
    points = looks(rover, frames)
    assert box_off_m(points, red) < BOX_OFF_M
    walls_off(points, rover.pose)

    began_s = rover.now_s()
    goal = before_box_side(rover.pose, written(red, rover.pose))
    rover.follow([*line(rover.pose, goal), turn_to(goal[2])])
    rover.follow(line(rover.pose, up_to_box(rover.pose, written(red, rover.pose))))
    rover.follow(way_to_handoff(rover.pose))
    print(f"{rover.now_s() - began_s:.0f} s up to the box and to the handoff place, believes to be at {np.round(rover.pose, 3)}")
    assert rover.pose[:2] == pytest.approx(ROVER_HANDOFF[:2], abs=0.03)
    assert difference(rover.pose[2], ROVER_HANDOFF[2]) == pytest.approx(0, abs=0.03)
    off_x_m, off_y_m, off_rad = walls_off(looks(rover, frames), rover.pose)
    assert off_x_m < OFF_M and off_y_m < OFF_M and off_rad < OFF_RAD
    held = [state.polygon_name for state in states if state.action_type == CollisionMonitorState.STOP]
    assert not held, "the obstacle stop held the rover on a free way"
