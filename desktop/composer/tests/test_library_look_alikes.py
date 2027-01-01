"""The committed bricks on made-up look-alikes: what resembles an ability and is none stays silent."""

import pytest

from hive_composer import library
from hive_composer.describe import manifest
from hive_composer.library import recognize
from hive_composer.read import safety

SOURCE = {"kind": "code_line", "input": "code1", "file": "a.py", "lines": [1, 1], "quote": "x"}
BRICKS = list(library.load(drafts=True).bricks.values())


def facts(*listed):
    made = []
    for number, fields in enumerate(listed):
        made.append(
            {"id": f"x{number}.{fields['kind']}", "status": "confirmed", "sources": [SOURCE], "package": "toy"} | fields
        )
    return {"facts": made, "packages": [], "launch_nodes": []}


def param(name, value, node="ctl"):
    return {"kind": "parameter", "name": name, "value": value, "node": node}


def topic(direction, message_type, value):
    return {"kind": "topic", "direction": direction, "message_type": message_type, "value": value}


def roles(found):
    return {brick["role"] for brick in BRICKS for _ in recognize.run_brick(brick, found)}


def trajectory_controller(*joints):
    return facts(
        param("ctl.type", "joint_trajectory_controller/JointTrajectoryController", "controller_manager"),
        param("joints", list(joints)),
    )


TWIST = "geometry_msgs/msg/Twist"
LOOK_ALIKES = {
    "steering servos of a rover": trajectory_controller("left_front_joint", "right_back_joint"),
    "a gripper on a trajectory controller": trajectory_controller("left_finger_joint"),
    "a velocity multiplexer": facts(
        topic("subscribes", TWIST, "cmd_vel_nav"), topic("publishes", TWIST, "cmd_vel"), param("timeout", 0.5)
    ),
    "a twist that another program consumes": facts(topic("subscribes", TWIST, "cmd_vel")),
    "a diff drive controller without wheels": facts(
        param("ctl.type", "diff_drive_controller/DiffDriveController", "controller_manager")
    ),
    "a scan made from a point cloud": facts(
        topic("subscribes", "sensor_msgs/msg/PointCloud2", "points"),
        topic("publishes", "sensor_msgs/msg/LaserScan", "scan"),
        param("frame_id", "laser"),
    ),
    "an estimator that republishes odometry": facts(
        topic("subscribes", "nav_msgs/msg/Odometry", "odom"),
        topic("publishes", "nav_msgs/msg/Odometry", "odom_filtered"),
    ),
}


@pytest.mark.parametrize("name", LOOK_ALIKES)
def test_a_look_alike_gets_no_role(name):
    assert roles(LOOK_ALIKES[name]) == set()


def test_the_same_controller_on_arm_joints_is_found():
    assert roles(trajectory_controller("shoulder_pan", "elbow_flex")) == {
        "arm.trajectory_action",
        "arm.trajectory_topic",
    }


OWN_DRIVERS = {
    "base.own_driver_twist": param("wheel_radius", 0.1),
    "base.own_driver_twist_with_odometry": topic("publishes", "nav_msgs/msg/Odometry", "odom"),
    "base.own_driver_twist_with_wheel_states": topic("publishes", "sensor_msgs/msg/JointState", "drive_state"),
}


def driver_reads(name, *more):
    """What the brick reads on a driver of its own kind that also holds `more`. The id of an entry tells its place."""
    [brick] = [one for one in BRICKS if one["id"] == name]
    [hit] = recognize.run_brick(brick, facts(topic("subscribes", TWIST, "cmd_vel"), OWN_DRIVERS[name], *more))
    return hit.reads


@pytest.mark.parametrize("timeout", safety.TIMEOUTS)
@pytest.mark.parametrize("name", OWN_DRIVERS)
def test_every_driver_of_the_robot_itself_gives_its_time_out_and_its_speed(name, timeout):
    found = driver_reads(name, param(timeout, 0.4), param("max_linear_speed", 0.8))
    assert found == {"command_timeout": ["x2.parameter"], "speed_limit": ["x3.parameter"]}


@pytest.mark.parametrize("name", OWN_DRIVERS)
def test_other_limits_of_the_same_driver_are_not_taken_for_them(name):
    """A servo of the arm that waits for commands, a step, a turn and a motor speed: none is the limit of the base."""
    others = ("incoming_command_timeout", "velocity_timeout_ms", "max_velocity_step", "max_vel_theta", "max_speed_rpm")
    assert driver_reads(name, *(param(one, 0.75) for one in others)) == {}
    assert driver_reads(name, param("max_speed", 0.8) | {"package": "other"}) == {}


def export(**parameters):
    """A parameter export as the reader gives it: names and values, no package and no node."""
    listed = [{"kind": "parameter", "name": name, "value": value, "package": None} for name, value in parameters.items()]
    return facts(*listed)


DRONE = {"SYS_AUTOSTART": 4001, "MPC_XY_VEL_MAX": 1.0}


@pytest.mark.parametrize("height_source", [0, 3])
def test_a_drone_whose_ekf2_runs_tells_where_it_is(height_source):
    """An export lists only the parameters in use, so EKF2's own are there only while EKF2 runs."""
    assert "base.flight_odometry" in roles(export(**DRONE, EKF2_HGT_REF=height_source))


@pytest.mark.parametrize(
    "parameters",
    [
        DRONE | {"EKF2_EN": 0, "LPE_EN": 1},  # another estimator
        {"EKF2_HGT_REF": 1},  # a list of parameters that is no export of a whole drone
    ],
)
def test_an_export_without_a_running_ekf2_does_not(parameters):
    assert "base.flight_odometry" not in roles(export(**parameters))


def drone_reads(**more):
    [brick] = [one for one in BRICKS if one["id"] == "flight.px4_position_setpoint"]
    [hit] = recognize.run_brick(brick, export(**DRONE, **more))
    return hit.reads


def test_the_height_of_the_geofence_is_the_altitude_limit():
    assert drone_reads(GF_MAX_VER_DIST=3.0) == {"speed_limit": ["x1.parameter"], "altitude_limit": ["x2.parameter"]}


@pytest.mark.parametrize("meters, status", [(3.0, "confirmed"), (0.0, "conflict")])
def test_a_geofence_of_zero_is_no_limit_so_it_gives_no_value(meters, status):
    [brick] = [one for one in BRICKS if one["id"] == "flight.px4_position_setpoint"]
    [read] = [one for one in brick["reads"] if one["fact"] == "altitude_limit"]
    found = export(**DRONE, GF_MAX_VER_DIST=meters)
    fact, _ = manifest.settle(found, [(found["facts"][2], read)], "base.altitude_limit")
    assert fact["status"] == status


def test_no_other_height_or_distance_of_px4_is():
    others = {"GF_MAX_HOR_DIST": 5.0, "MIS_TAKEOFF_ALT": 2.5, "RTL_RETURN_ALT": 30.0, "LNDMC_ALT_MAX": -1.0}
    assert drone_reads(**others) == {"speed_limit": ["x1.parameter"]}


def started(*nodes):
    """Launch nodes that start for sure, each as (package, program, {setting: value})."""
    listed = [
        {"package": package, "program": program, "settings": [{"name": k, "value": v} for k, v in settings.items()]}
        for package, program, settings in nodes
    ]
    return facts() | {"launch_nodes": listed}


REALSENSE = ("realsense2_camera", "realsense2_camera_node")


@pytest.mark.parametrize("settings", [{}, {"enable_depth": True, "colorizer.enable": False}, {"enable_color": False}])
def test_a_realsense_camera_gives_a_depth_picture(settings):
    assert "sensor.depth_image" in roles(started((*REALSENSE, settings)))


@pytest.mark.parametrize(
    "found",
    [
        started((*REALSENSE, {"enable_depth": False})),
        started((*REALSENSE, {"enable_depth": "false"})),
        started((*REALSENSE, {"colorizer.enable": True})),  # the depth becomes a picture in colors
        started((*REALSENSE, {})) | {"facts": facts(param("enable_depth", False, "camera"))["facts"]},
        started(("depthimage_to_laserscan", "depthimage_to_laserscan_node", {})),
        started(("usb_cam", "usb_cam_node_exe", {})),
    ],
)
def test_a_camera_without_a_depth_picture_gives_none(found):
    assert "sensor.depth_image" not in roles(found)
