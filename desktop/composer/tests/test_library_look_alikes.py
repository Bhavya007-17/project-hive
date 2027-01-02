"""The committed bricks on made-up look-alikes: what resembles an ability and is none stays silent."""

import pytest

from hive_composer import library
from hive_composer.describe import disagree, manifest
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


def trajectory_controller(*joints, in_a_row=False, moves="revolute"):
    """A controller and the model with its joints, one after another or side by side on the same part."""
    above = ["base_link", *(f"{one}_part" for one in joints)] if in_a_row else ["base_link"] * len(joints)
    model = [{"kind": "joint", "value": one, "joint_type": moves, "axis": [0, 1, 0], "parent": on, "child": f"{one}_part"}
             for one, on in zip(joints, above)]
    return facts(
        param("ctl.type", "joint_trajectory_controller/JointTrajectoryController", "controller_manager"),
        param("joints", list(joints)),
        *model,
    )


TWIST = "geometry_msgs/msg/Twist"
LOOK_ALIKES = {
    "steering servos of a rover": trajectory_controller("front_left", "front_right", "back_left", "back_right"),
    "a gripper on a trajectory controller": trajectory_controller("finger_1", "finger_2", in_a_row=True, moves="prismatic"),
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
    assert roles(trajectory_controller("shoulder", "elbow", "wrist", in_a_row=True)) == {
        "arm.trajectory_action",
        "arm.trajectory_topic",
    }


OWN_DRIVERS = {
    "base.own_driver_twist": [param("wheel_radius", 0.1)],
    "base.own_driver_twist_with_odometry": [topic("publishes", "nav_msgs/msg/Odometry", "odom"), topic("publishes", "base_msgs/msg/Bumper", "bumper")],
    "base.own_driver_twist_on_wheels": [param("wheel_radius", 0.1), topic("publishes", "nav_msgs/msg/Odometry", "odom")],
    "base.own_driver_twist_to_wheel_commands": [topic("publishes", "base_msgs/msg/DriveCommand", "cmd_drive")],
    "base.own_driver_twist_to_motor_commands": [topic("publishes", "rover_msgs/msg/MotorsCommand", "cmd_motors")],
    "base.own_driver_twist_on_a_port": [param("wheel_radius", 0.1), param("serial_port", "/dev/ttyUSB0"), topic("publishes", "nav_msgs/msg/Odometry", "odom")],
    "base.own_driver_twist_on_a_port_with_odometry": [topic("publishes", "nav_msgs/msg/Odometry", "odom"), param("serial_port", "/dev/ttyUSB0")],
}


def test_every_own_driver_stands_in_the_table():
    assert {one["id"] for one in BRICKS if one["id"].startswith("base.own_driver_twist")} == set(OWN_DRIVERS)


def driver_reads(name, *more):
    """What the brick reads on a driver of its own kind that also holds `more`. The id of an entry tells its place."""
    [brick] = [one for one in BRICKS if one["id"] == name]
    toy = {"name": "toy", "depends": [{"name": "ugv_sdk", "tag": "depend"}], "programs": []}
    [hit] = recognize.run_brick(brick, facts(topic("subscribes", TWIST, "cmd_vel"), *more, *OWN_DRIVERS[name]) | {"packages": [toy]})
    return hit.reads


@pytest.mark.parametrize("timeout", safety.TIMEOUTS)
@pytest.mark.parametrize("name", OWN_DRIVERS)
def test_every_driver_of_the_robot_itself_gives_its_time_out_and_its_speed(name, timeout):
    found = driver_reads(name, param(timeout, 0.4), param("max_linear_speed", 0.8))
    assert found == {"command_timeout": ["x1.parameter"], "speed_limit": ["x2.parameter"]}


@pytest.mark.parametrize("name", OWN_DRIVERS)
@pytest.mark.parametrize("prefix", ["base.", "driver.", "hunter_base.", "rover_driver.", "drive.wheels.", "robot.chassis."])
def test_a_driver_may_put_its_own_name_before_its_time_out(name, prefix):
    assert driver_reads(name, param(f"{prefix}command_timeout", 0.4)) == {"command_timeout": ["x1.parameter"]}


@pytest.mark.parametrize("name", OWN_DRIVERS)
@pytest.mark.parametrize("prefix", ["gripper.", "arm.", "arm_driver.", "left_gripper_1.", "base.arm.", "gripper.driver.", "lift.", "camera_driver.",
                                    "turret.", "charm."])
def test_the_time_out_of_another_part_is_not_the_one_of_the_base(name, prefix):
    assert driver_reads(name, param(f"{prefix}command_timeout", 0.5)) == {}


@pytest.mark.parametrize("name", OWN_DRIVERS)
def test_other_limits_of_the_same_driver_are_not_taken_for_them(name):
    """A servo of the arm that waits for commands, a step, a turn and a motor speed: none is the limit of the base."""
    others = ("incoming_command_timeout", "velocity_timeout_ms", "max_velocity_step", "max_vel_theta", "max_speed_rpm")
    assert driver_reads(name, *(param(one, 0.75) for one in others)) == {}
    elsewhere = {"package": "other", "sources": [SOURCE | {"file": "other/b.py"}]}
    assert driver_reads(name, param("max_speed", 0.8) | elsewhere) == {}


def test_a_mecanum_base_gives_the_time_out_of_its_own_controller():
    """As in clearpath_control: `reference_timeout`. The same word at another controller is not the time-out of this one."""
    [brick] = [one for one in BRICKS if one["id"] == "base.mecanum_command"]
    controller = [param("ctl.type", "mecanum_drive_controller/MecanumDriveController", "controller_manager"),
                  param("front_left_wheel_command_joint_name", "front_left_wheel_joint")]
    [hit] = recognize.run_brick(brick, facts(*controller, param("reference_timeout", 0.1)))
    assert hit.reads == {"command_timeout": ["x2.parameter"]}
    [hit] = recognize.run_brick(brick, facts(*controller, param("reference_timeout", 2.0, "steering")))
    assert hit.reads == {}


def controller_roles(kind, *settings):
    """The roles that a controller of this type gives, with the topic of each."""
    found = facts(param("ctl.type", kind, "controller_manager"), *settings)
    return {brick["role"]: hit.endpoint["name"] for brick in BRICKS for hit in recognize.run_brick(brick, found)}


def test_a_mecanum_base_gives_its_odometry_too():
    """As in clearpath_control: without the wheels it is no base, and a controller of another maker has other topics."""
    wheel = param("front_left_wheel_command_joint_name", "front_left_wheel_joint")
    given = {"base.velocity_command": "/ctl/reference", "base.odometry": "/ctl/odometry"}
    assert controller_roles("mecanum_drive_controller/MecanumDriveController", wheel) == given
    assert controller_roles("mecanum_drive_controller/MecanumDriveController") == {}
    assert controller_roles("other_mecanum_drive_controller/MecanumDriveController", wheel) == {}


def test_a_base_that_steers_like_a_bicycle_takes_a_speed_and_gives_its_odometry():
    """As the car of ros2_control_demos. Without the joint that steers nobody knows that it is set up for a base."""
    kind, steers = "bicycle_steering_controller/BicycleSteeringController", param("steering_joints_names", ["front_wheel_joint"])
    assert controller_roles(kind, steers) == {"base.velocity_command": "/ctl/reference", "base.odometry": "/ctl/odometry"}
    assert controller_roles(kind) == controller_roles("other/BicycleSteeringController", steers) == {}
    [brick] = [one for one in BRICKS if one["id"] == "base.bicycle_command"]
    said = facts(param("ctl.type", kind, "controller_manager"), steers, param("reference_timeout", 2.0), param("reference_timeout", 3.0, "other"))
    [hit] = recognize.run_brick(brick, said)
    assert hit.reads == {"command_timeout": ["x2.parameter"]}


def export(**parameters):
    """A parameter export as the reader gives it: names and values, no package and no node."""
    source = {"kind": "param_file", "input": "own", "file": "own.params", "lines": [1, 1], "quote": "x"}
    listed = [{"kind": "parameter", "name": name, "value": value, "package": None, "sources": [source]} for name, value in parameters.items()]
    return facts(*listed) | {"inputs": [{"id": "own", "kind": "param_file", "path": "own.params"}]}


def companion(**parameters):
    """The same names in a parameter file of the computer on the drone, or of a simulation."""
    source = {"kind": "param_file", "input": "code1", "file": "rig/config/sim.yaml", "lines": [1, 1], "quote": "x"}
    listed = [param(name, value, "/**") | {"sources": [source]} for name, value in parameters.items()]
    return facts(*listed) | {"inputs": [{"id": "code1", "kind": "code", "path": "."}]}


def both(one, other):
    """Two inputs of one drone."""
    second = [entry | {"id": f"y{entry['id']}"} for entry in other["facts"]]
    return one | {"facts": one["facts"] + second, "inputs": one["inputs"] + other["inputs"]}


DRONE = {"SYS_AUTOSTART": 4001, "MPC_XY_VEL_MAX": 1.0}


@pytest.mark.parametrize("height_source", [0, 3])
def test_a_drone_whose_ekf2_runs_tells_where_it_is(height_source):
    """An export lists only the parameters in use, so EKF2's own are there only while EKF2 runs."""
    assert "base.flight_odometry" in roles(export(**DRONE, EKF2_HGT_REF=height_source))


@pytest.mark.parametrize(
    "parameters",
    [
        DRONE | {"EKF2_HGT_REF": 1, "EKF2_EN": 0},  # switched off
        DRONE | {"EKF2_HGT_REF": 1, "EKF2_EN": 0, "LPE_EN": 1},  # another estimator
        {"EKF2_HGT_REF": 1},  # a list of parameters that is no export of a whole drone
    ],
)
def test_an_export_without_a_running_ekf2_does_not(parameters):
    assert "base.flight_odometry" not in roles(export(**parameters))


def test_a_drone_that_says_that_ekf2_is_on_tells_where_it_is():
    assert "base.flight_odometry" in roles(export(**DRONE, EKF2_HGT_REF=1, EKF2_EN=1))
    other = both(export(**DRONE, EKF2_HGT_REF=1), companion(EKF2_EN=0))  # what a simulation switches off is off there only
    assert "base.flight_odometry" in roles(other)


def test_only_the_export_of_the_drone_says_what_it_does():
    """A parameter file of the computer on the drone may have names of PX4 too, for a simulation or another drone."""
    everything = DRONE | {"EKF2_HGT_REF": 1, "RC_IN_MODE": 0, "MPC_LAND_SPEED": 0.7, "COM_OBL_RC_ACT": 0, "COM_RC_IN_MODE": 1}
    flight = {"base.flight_odometry", "base.position_setpoint", "base.flight_mode", "base.land_command", "base.flight_arm"}
    assert roles(export(**everything)) == flight
    assert roles(companion(**everything)) == set()
    assert "base.flight_odometry" not in roles(both(export(**DRONE), companion(**everything)))


def test_a_height_limit_out_of_another_file_is_not_the_one_of_the_drone():
    [brick] = [one for one in BRICKS if one["id"] == "flight.px4_position_setpoint"]
    [hit] = recognize.run_brick(brick, both(export(**DRONE), companion(GF_MAX_VER_DIST=50.0, MPC_Z_VEL_MAX_UP=9.0)))
    assert set(hit.reads) == {"speed_limit"}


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


def test_the_largest_tilt_in_air_is_the_tilt_limit_in_radians():
    """PX4 1.18.0 holds it in every mode. MPC_ACC_HOR does not count for position targets in Offboard, so it is no limit there."""
    other = {"MPC_TILTMAX_LND": 12.0, "MPC_MAN_TILT_MAX": 35.0, "MPC_ACC_HOR": 2.0}
    assert drone_reads(MPC_TILTMAX_AIR=20.0, **other) == {"speed_limit": ["x1.parameter"], "tilt_limit": ["x2.parameter"]}
    [brick] = [one for one in BRICKS if one["id"] == "flight.px4_position_setpoint"]
    [read] = [one for one in brick["reads"] if one["fact"] == "tilt_limit"]
    found = export(**DRONE, MPC_TILTMAX_AIR=20.0)
    fact, _ = manifest.settle(found, [(found["facts"][2], read)], "base.tilt_limit")
    assert fact["status"] == "confirmed" and fact["unit"] == "rad" and fact["value"] == pytest.approx(0.34907, abs=1e-5)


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
        started((*REALSENSE, {"enable_depth": "FALSE"})),  # a launch file reads the text as YAML does
        started((*REALSENSE, {"enable_depth": "off"})),
    ],
)
def test_a_camera_without_a_depth_picture_gives_none(found):
    assert "sensor.depth_image" not in roles(found)


USB = ("usb_cam", "usb_cam_node_exe")
IN_COLOR = ["yuyv", "yuyv2rgb", "uyvy", "uyvy2rgb", "rgb8", "mjpeg2rgb", "m4202rgb"]  # usb_cam, include/usb_cam/formats
GRAY = ["mono8", "mono16", "y102mono8", "MONO8", "L8", "l_int8", "GREY", "8UC1"]


@pytest.mark.parametrize("picture", IN_COLOR)
def test_a_usb_camera_gives_a_picture_in_color(picture):
    assert "sensor.color_image" in roles(started((*USB, {"pixel_format": picture})))
    assert disagree.shows(picture) != "gray"


@pytest.mark.parametrize("picture", GRAY)
def test_a_gray_picture_is_none_in_color(picture):
    assert "sensor.color_image" not in roles(started((*USB, {"pixel_format": picture})))
    in_a_file = started((*USB, {})) | {"facts": facts(param("pixel_format", picture, "usb_cam"))["facts"]}
    assert "sensor.color_image" not in roles(in_a_file)
    assert "sensor.camera_info" in roles(in_a_file)


def test_a_picture_format_that_nobody_can_read_shows_no_color():
    unknown = {"id": "pixel_format.parameter", "name": "pixel_format", "package": "rig", "type": "text", "why": "launch_argument"}
    assert "sensor.color_image" not in roles(started((*USB, {"pixel_format": None})) | {"unclear": [unknown]})


def test_a_question_whether_something_starts_hides_no_setting():
    """As in the workspace of a rover: a launch file of the navigation includes another one twice, and its camera gives color."""
    asked = {"id": "started_include.parameter", "package": "navigation", "type": "yes_no", "why": "other"}
    assert "sensor.color_image" in roles(started((*USB, {"pixel_format": "mjpeg2rgb"})) | {"unclear": [asked]})
    gray = started((*USB, {"pixel_format": "mono8"})) | {"unclear": [asked]}
    assert "sensor.color_image" not in roles(gray)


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


@pytest.mark.parametrize(
    "found",
    [
        started(("rplidar_ros", "rplidar_client", {})),
        started((*RPLIDAR[:2], {"topic_name": "front"})),  # it publishes under another name
        started(("rplidar_ros", "rplidar_composition", {"topic_name": None})),  # a name that nobody can read
        started(RPLIDAR) | {"facts": facts(param("topic_name", "front", "laser"))["facts"]},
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


def mule(*nodes, role="sensor.laser_scan", listed=(), **copies):
    """What gives this role on a robot that starts these programs: (package, program, {from: to}, more fields of the node).
    `listed` are facts of its own code. `copies` are packages in its own workspace with their version."""
    def line(number, quote):
        return {"kind": "code_line", "input": "code1", "file": "a.launch.py", "lines": [number, number], "quote": quote}

    packages = [{"name": "bringup", "version": "0.1.0", "programs": [], "source": line(1, "bringup"),
                 "depends": [{"name": name, "tag": "exec_depend", "source": line(2, name)} for name in sorted({one[0] for one in nodes})]}]
    packages += [{"name": name, "version": version, "programs": [], "source": line(3, name), "depends": []}
                 for name, version in copies.items()]
    launched = [{"id": f"{program}{at}", "what": "node", "package": package, "program": program, "name": f"{program}{at}",
                 "namespace": "mule_01", "settings": [], "source": line(4, program),
                 "renames": [{"from": old, "to": new, "source": line(5, old)} for old, new in renames.items()]} | dict(*more)
                for at, (package, program, renames, *more) in enumerate(nodes)]
    code = {"id": "code1", "kind": "code", "path": ".", "content_hash": "sha256:" + "4" * 64}
    unclear = [{"id": ident, "package": "bringup", "type": "text", "why": "launch_argument", "files": ["a.launch.py"],
                "question": f"What is {ident}?", "source": line(6, ident)}
               for ident in sorted({ident for node in launched for ident in node.get("hangs_on", ())})]
    read = {"robot": "Mule", "gaps": [], "unclear": unclear, "inputs": [code], "packages": packages, "facts": list(listed),
            "launch_nodes": launched}
    matches = find.match(read, library.load(drafts=True), "wheeled_base", ros_distro="jazzy")["matches"]
    return next(one for one in matches if one["role"] == role)


LIDAR = ("rplidar_ros", "rplidar_node", {"scan": "scan_raw"})
FRONT = ("rplidar_ros", "rplidar_composition", {})
REAR = ("rplidar_ros", "rplidar_composition", {"scan": "scan_rear"})
CLEANED = ("L4", "sensor.filtered_scan", "/mule_01/scan_filtered")


def what(match):
    return match["level"], match["brick"], match["endpoint"]["name"]


@pytest.mark.parametrize("driver, copies", [(FRONT, {}), (("sllidar_ros2", "sllidar_node", {}), {"sllidar_ros2": "1.0.1"})])
def test_behind_a_filter_only_the_cleaned_scan_counts(driver, copies):
    found = mule(driver, FILTER, **copies)
    assert what(found) == CLEANED and "made out of /mule_01/scan." in found["why"]


def test_the_cleaned_scan_of_the_mule_binds_under_its_new_name():
    renames = {"scan": "scan_raw", "scan_filtered": "scan"}
    found = mule((*FRONT[:2], {"scan": "scan_raw"}), (*FILTER[:2], renames))
    assert what(found) == ("L4", "sensor.filtered_scan", "/mule_01/scan")


def test_the_cleaned_scan_of_a_cleaned_scan_counts():
    found = mule(FRONT, FILTER, (*FILTER[:2], {"scan": "scan_filtered", "scan_filtered": "scan_clean"}))
    assert what(found) == ("L4", "sensor.filtered_scan", "/mule_01/scan_clean")


@pytest.mark.parametrize("nodes", [
    [(*FRONT, {"namespace": "front"}), FILTER],
    [(*FRONT[:2], {"scan": "scan_raw"}), FILTER],
    [(*FRONT[:2], {"scan": "scan_filtered"}), (*FILTER[:2], {"scan": "scan_filtered"})],  # it reads what it writes
    [LIDAR, (*FILTER[:2], {"scan": "scan_raw"})],  # no release has this program, so nothing may be there
    [FRONT, (*FILTER, {"hangs_on": ["use_filter.parameter"]})],
    [FRONT, (*FILTER[:2], {"scan": "{scan_topic}"})],
    [FRONT, FILTER, ("depthimage_to_laserscan", "depthimage_to_laserscan_node", {})],
    [FILTER],  # no LiDAR: in a simulation, or behind a camera
    [REAR, FRONT, FILTER, (*FILTER[:2], {"scan": "scan_left", "scan_filtered": "left_filtered"})],
])
def test_a_filter_that_does_not_surely_read_a_scan_that_fits_leaves_the_scan_open(nodes):
    found = mule(*nodes)
    assert found["level"] in ("L0", "L1") and found["gap"] == "match.sensor.laser_scan"


def test_a_filter_beside_the_scan_names_both():
    found = mule((*FRONT, {"namespace": "front"}), FILTER)
    said = str(found["tried"])
    assert "reads /front/scan" in said and "It reads /mule_01/scan, and what fits this role is at /front/scan." in said


def test_a_scan_of_the_robot_itself_changes_nothing_when_the_filter_reads_the_one_of_the_lidar():
    own = topic("publishes", "sensor_msgs/msg/LaserScan", "depth_scan") | {"id": "x1.topic", "status": "confirmed", "sources": [SOURCE], "package": "toy"}
    assert what(mule(FRONT, FILTER, listed=[own])) == CLEANED


@pytest.mark.parametrize("nodes, names", [
    ([FRONT, REAR], ("/mule_01/scan", "/mule_01/scan_rear")),
    ([REAR, FRONT], ("/mule_01/scan", "/mule_01/scan_rear")),
    ([REAR, FRONT, FILTER], ("/mule_01/scan_filtered", "/mule_01/scan_rear")),
    ([FRONT, ("sllidar_ros2", "sllidar_node", {"scan": "scan_rear"})], ("/mule_01/scan", "/mule_01/scan_rear")),
])
def test_two_lidars_leave_the_scan_open_and_the_gap_names_both(nodes, names):
    found = mule(*nodes, sllidar_ros2="1.0.1")
    assert found["level"] == "L1" and found["why"] == f"Several places fit, and nothing says which one counts: {', '.join(names)}."


@pytest.mark.parametrize("role, package, program, topics", [
    ("sensor.depth_image", *REALSENSE, ("/mule_01/front/depth/image_rect_raw", "/mule_01/rear/depth/image_rect_raw")),
    ("sensor.color_image", *USB, ("/front/image_raw", "/rear/image_raw")),
    ("sensor.camera_info", *USB, ("/front/camera_info", "/rear/camera_info")),
])
def test_two_cameras_leave_the_picture_open_and_the_gap_names_both(role, package, program, topics):
    private = package == REALSENSE[0]
    rear, front = ((package, program, {}, {"name": name} if private else {"namespace": name}) for name in ("rear", "front"))
    found = mule(rear, front, role=role)
    assert found["level"] == "L1" and found["why"] == f"Several places fit, and nothing says which one counts: {', '.join(topics)}."
    alone = mule(front, role=role)
    assert (alone["level"], alone["endpoint"]["name"]) == ("L4", topics[0])


def test_the_evidence_of_one_of_two_lidars_is_its_own_line():
    places = [hit.sources for brick in BRICKS if brick["id"] == "sensor.rplidar_scan" for hit in recognize.run_brick(
        brick, facts() | {"launch_nodes": [{"id": name, "package": FRONT[0], "program": FRONT[1], "source": SOURCE | {"quote": name}}
                                           for name in ("front", "rear")]})]
    assert [[one["quote"] for one in place] for place in places] == [["front"], ["rear"]]


def test_a_program_that_the_release_does_not_hold_binds_only_from_a_copy_that_does():
    found = mule(LIDAR)
    assert found["level"] == "L1" and "released as 2.1.0, the brick knows 2.1.4" in str(found["tried"])
    found = mule(LIDAR, rplidar_ros="2.1.4")
    assert (found["level"], found["brick"], found["endpoint"]["name"]) == (
        "L3", "sensor.rplidar_node_scan", "/mule_01/scan_raw")
    assert mule(("rplidar_ros", "rplidar_composition", {}))["level"] == "L4"
