"""The committed bricks on made-up look-alikes: what resembles an ability and is none stays silent."""

import pytest

from hive_composer import library
from hive_composer.describe import manifest
from hive_composer.library import recognize
from hive_composer.match import find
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
    "base.own_driver_twist": [param("wheel_radius", 0.1)],
    "base.own_driver_twist_with_odometry": [topic("publishes", "nav_msgs/msg/Odometry", "odom")],
    "base.own_driver_twist_on_wheels": [param("wheel_radius", 0.1), topic("publishes", "nav_msgs/msg/Odometry", "odom")],
    "base.own_driver_twist_to_wheel_commands": [topic("publishes", "base_msgs/msg/Drive", "cmd_drive"),
                                                topic("publishes", "sensor_msgs/msg/JointState", "drive_state")],
}


def driver_reads(name, *more):
    """What the brick reads on a driver of its own kind that also holds `more`. The id of an entry tells its place."""
    [brick] = [one for one in BRICKS if one["id"] == name]
    [hit] = recognize.run_brick(brick, facts(topic("subscribes", TWIST, "cmd_vel"), *more, *OWN_DRIVERS[name]))
    return hit.reads


@pytest.mark.parametrize("timeout", safety.TIMEOUTS)
@pytest.mark.parametrize("name", OWN_DRIVERS)
def test_every_driver_of_the_robot_itself_gives_its_time_out_and_its_speed(name, timeout):
    found = driver_reads(name, param(timeout, 0.4), param("max_linear_speed", 0.8))
    assert found == {"command_timeout": ["x1.parameter"], "speed_limit": ["x2.parameter"]}


@pytest.mark.parametrize("name", OWN_DRIVERS)
def test_other_limits_of_the_same_driver_are_not_taken_for_them(name):
    """A servo of the arm that waits for commands, a step, a turn and a motor speed: none is the limit of the base."""
    others = ("incoming_command_timeout", "velocity_timeout_ms", "max_velocity_step", "max_vel_theta", "max_speed_rpm")
    assert driver_reads(name, *(param(one, 0.75) for one in others)) == {}
    assert driver_reads(name, param("max_speed", 0.8) | {"package": "other"}) == {}


def test_a_mecanum_base_gives_the_time_out_of_its_own_controller():
    """As in clearpath_control: `reference_timeout`. The same word at another controller is not the time-out of this one."""
    [brick] = [one for one in BRICKS if one["id"] == "base.mecanum_command"]
    controller = [param("ctl.type", "mecanum_drive_controller/MecanumDriveController", "controller_manager"),
                  param("front_left_wheel_command_joint_name", "front_left_wheel_joint")]
    [hit] = recognize.run_brick(brick, facts(*controller, param("reference_timeout", 0.1)))
    assert hit.reads == {"command_timeout": ["x2.parameter"]}
    [hit] = recognize.run_brick(brick, facts(*controller, param("reference_timeout", 2.0, "steering")))
    assert hit.reads == {}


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


FILTER = ("laser_filters", "scan_to_scan_filter_chain", {})
RPLIDAR = ("rplidar_ros", "rplidar_node", {})


def scans(found):
    """Each brick that gives the scan, with the topic it publishes."""
    return {
        brick["id"]: hit.endpoint["name"]
        for brick in BRICKS
        if brick["role"] == "sensor.laser_scan"
        for hit in recognize.run_brick(brick, found)
    }


RPLIDAR_BRICKS = {"rplidar_composition": "sensor.rplidar_scan", "rplidar_node": "sensor.rplidar_node_scan"}


@pytest.mark.parametrize("program", RPLIDAR_BRICKS)
def test_the_slamtec_driver_gives_a_scan(program):
    settings = {"serial_port": "/dev/lidar", "scan_frequency": 10.0}
    assert scans(started(("rplidar_ros", program, settings))) == {RPLIDAR_BRICKS[program]: "scan"}


@pytest.mark.parametrize("driver", [RPLIDAR, ("sllidar_ros2", "sllidar_node", {})])
def test_behind_a_filter_only_the_cleaned_scan_counts(driver):
    assert scans(started(driver, FILTER)) == {"sensor.filtered_scan": "scan_filtered"}


OWN_SCAN = topic("publishes", "sensor_msgs/msg/LaserScan", "depth_scan")


@pytest.mark.parametrize(
    "found",
    [
        started(("rplidar_ros", "rplidar_client", {})),
        started((*RPLIDAR[:2], {"topic_name": "front"})),  # it publishes under another name
        started(("rplidar_ros", "rplidar_composition", {"topic_name": None})),  # a name that nobody can read
        started(RPLIDAR) | {"facts": facts(param("topic_name", "front", "laser"))["facts"]},
        started(FILTER),  # no LiDAR: in a simulation, or behind a camera
        started(RPLIDAR, FILTER, ("depthimage_to_laserscan", "depthimage_to_laserscan_node", {})),
        started(RPLIDAR, FILTER) | {"facts": facts(OWN_SCAN)["facts"]},  # which of the two scans goes in?
    ],
)
def test_a_scan_whose_source_or_name_is_open_gives_no_role(found):
    assert scans(found) == {}


def test_the_topic_of_another_sensor_changes_nothing():
    found = started(RPLIDAR) | {"facts": facts(param("topic_name", "ft_data", "force_torque_sensor_broadcaster"))["facts"]}
    assert scans(found) == {"sensor.rplidar_node_scan": "scan"}


def unread(package):
    """What the reader says of the setting `topic_name` when it cannot read its value."""
    return {"id": "topic_name.parameter", "name": "topic_name", "package": package, "type": "text", "why": "no_value"}


@pytest.mark.parametrize("program", RPLIDAR_BRICKS)
def test_a_copy_of_the_driver_gives_a_scan_though_its_own_default_is_unread(program):
    """Its code says `declare_parameter("topic_name", std::string("scan"))`."""
    found = started(("rplidar_ros", program, {})) | {"unclear": [unread("rplidar_ros")]}
    assert scans(found) == {RPLIDAR_BRICKS[program]: "scan"}


@pytest.mark.parametrize("program", RPLIDAR_BRICKS)
def test_a_name_that_the_robot_or_a_changed_copy_gives_keeps_the_scan_open(program):
    node = ("rplidar_ros", program, {})
    assert scans(started(node) | {"unclear": [unread("bringup")]}) == {}
    found = started(node)
    found["launch_nodes"][0]["settings"] = [{"file": "src/rplidar_ros/config/a1.yaml"}]
    assert scans(found) == {}
    found["launch_nodes"][0]["settings"] = [{"file": "src/bringup/config/rplidar_ros.yaml"}]
    assert scans(found) == {RPLIDAR_BRICKS[program]: "scan"}


def test_another_filter_changes_nothing():
    found = started(RPLIDAR, ("laser_filters", "scan_to_cloud_filter_chain", {}))
    assert scans(found) == {"sensor.rplidar_node_scan": "scan"}


def mule(*nodes, **copies):
    """What the scan of a robot is that starts these programs: (package, program, {from: to}). `copies` are packages in
    its own workspace with their version."""
    def line(number, quote):
        return {"kind": "code_line", "input": "code1", "file": "a.launch.py", "lines": [number, number], "quote": quote}

    packages = [{"name": "bringup", "version": "0.1.0", "programs": [], "source": line(1, "bringup"),
                 "depends": [{"name": name, "tag": "exec_depend", "source": line(2, name)} for name, *_ in nodes]}]
    packages += [{"name": name, "version": version, "programs": [], "source": line(3, name), "depends": []}
                 for name, version in copies.items()]
    launched = [{"id": program, "what": "node", "package": package, "program": program, "name": program,
                 "namespace": "mule_01", "settings": [], "source": line(4, program),
                 "renames": [{"from": old, "to": new, "source": line(5, old)} for old, new in renames.items()]}
                for package, program, renames in nodes]
    code = {"id": "code1", "kind": "code", "path": ".", "content_hash": "sha256:" + "4" * 64}
    read = {"robot": "Mule", "gaps": [], "unclear": [], "inputs": [code], "packages": packages, "facts": [],
            "launch_nodes": launched}
    matches = find.match(read, library.load(drafts=True), "wheeled_base", ros_distro="jazzy")["matches"]
    return next(one for one in matches if one["role"] == "sensor.laser_scan")


LIDAR = ("rplidar_ros", "rplidar_node", {"scan": "scan_raw"})


def test_the_cleaned_scan_of_the_mule_binds_under_its_new_name():
    found = mule(LIDAR, ("laser_filters", "scan_to_scan_filter_chain", {"scan": "scan_raw", "scan_filtered": "scan"}))
    assert (found["level"], found["brick"], found["endpoint"]["name"]) == ("L4", "sensor.filtered_scan", "/mule_01/scan")


def test_a_program_that_the_release_does_not_hold_binds_only_from_a_copy_that_does():
    found = mule(LIDAR)
    assert found["level"] == "L1" and "released as 2.1.0, the brick knows 2.1.4" in str(found["tried"])
    found = mule(LIDAR, rplidar_ros="2.1.4")
    assert (found["level"], found["brick"], found["endpoint"]["name"]) == (
        "L3", "sensor.rplidar_node_scan", "/mule_01/scan_raw")
    assert mule(("rplidar_ros", "rplidar_composition", {}))["level"] == "L4"
