"""Look-alikes that got a role until the review of all bricks on 2027-01-02. Each one stands beside the real thing, which keeps its role."""

import pytest

from .test_library_drivers import (ARM, BRICKS, FIX, FORWARD, JOINTS, REALSENSE, RECEIVER, SIX, STAMPED_POSE, STARTED, TWIST, WIRE, chain, controller,
                                   gives, has, made, names, serves, takes)
from .test_library_look_alikes import DRONE, both, companion, drone_reads, export, roles

SCAN, EMPTY = "sensor_msgs/msg/LaserScan", "std_srvs/srv/Empty"
DIFF, BICYCLE = "diff_drive_controller/DiffDriveController", "bicycle_steering_controller/BicycleSteeringController"
BROADCASTER, ODOMETRY = "joint_state_broadcaster/JointStateBroadcaster", "nav_msgs/msg/Odometry"


# Drones

@pytest.mark.parametrize("group", ["all/arm", "all/takeoff", "all/land", "all/go_to"])
def test_a_command_for_a_whole_swarm_gives_no_role(group):
    """The server of a swarm offers one service for all of its drones. Hive commands one robot."""
    kind = {"arm": "Arm", "takeoff": "Takeoff", "land": "Land", "go_to": "GoTo"}[group.partition("/")[2]]
    assert roles(made(depends=["crazyflie_interfaces"], server=[serves(group, message_type=f"crazyflie_interfaces/srv/{kind}")])) == set()


@pytest.mark.parametrize("brick, real, other, wrong", [
    ("flight.trigger_land", "land", "takeoff", ["cancel_land", "enable_land", "is_land", "drone/abort_land"]),
    ("flight.trigger_takeoff", "take_off", "land", ["cancel_takeoff", "abort_takeoff", "enable_take_off"]),
])
def test_a_service_about_landing_or_taking_off_is_not_the_one_that_does_it(brick, real, other, wrong):
    assert names(brick, made(driver=[serves(real), serves(other)])) == {real}
    for name in wrong:
        assert names(brick, made(driver=[serves(name), serves(other)])) == set(), name


def test_px4_that_is_told_to_ignore_targets_takes_none():
    assert "base.position_setpoint" in roles(export(**DRONE, MAV_FWDEXTSP=1))
    assert "base.position_setpoint" not in roles(export(**DRONE, MAV_FWDEXTSP=0))
    assert "base.position_setpoint" in roles(both(export(**DRONE), companion(MAV_FWDEXTSP=0))), "a file of the computer on the drone"


def test_the_radio_mode_of_a_gimbal_does_not_arm_a_drone():
    assert "base.flight_arm" in roles(export(**DRONE, COM_RC_IN_MODE=3))
    assert "base.flight_arm" not in roles(export(**DRONE, MNT_RC_IN_MODE=1))


def test_a_drone_that_sinks_slower_than_it_climbs_has_both_limits():
    assert drone_reads(MPC_Z_VEL_MAX_UP=2.0, MPC_Z_VEL_MAX_DN=0.5) == {
        "speed_limit": ["x1.parameter"], "vertical.speed_limit": ["x2.parameter", "x3.parameter"]}


# Sensors

def test_a_scan_of_a_simulator_with_a_port_is_none_of_a_driver():
    driver = [gives(SCAN, "scan"), WIRE]
    assert names("sensor.driver_laser_scan", made(driver=driver)) == {"scan"}
    assert names("sensor.driver_laser_scan", made(bridge=[*driver, gives("rosgraph_msgs/msg/Clock", "/clock")])) == set()
    assert names("sensor.driver_laser_scan", made(bridge=driver, depends=["rclcpp", "gz-transport13"])) == set()


def test_a_board_that_starts_another_motor_has_no_lidar():
    motor = [serves("start_motor", message_type=EMPTY), serves("stop_motor", message_type=EMPTY), WIRE]
    assert names("sensor.lidar_motor_service", made(driver=[*motor, gives(SCAN, "scan")])) == {"start_motor"}
    assert names("sensor.lidar_motor_service", made(brush=motor)) == set()
    assert names("sensor.lidar_motor_service", made(brush=motor, lidar=[gives(SCAN, "scan")])) == set()


@pytest.mark.parametrize("name", ["gps_position_fused", "gps/filtered", "fused/fix"])
def test_a_place_that_is_mixed_from_several_sensors_is_none_of_the_receiver(name):
    assert names("sensor.driver_gnss", made(driver=[gives(FIX, name), WIRE])) == set()


@pytest.mark.parametrize("name", ["base_station/fix", "rtk_base/fix", "gnss_base/gps", "reference_station/fix"])
def test_the_receiver_that_stands_beside_the_field_is_none_of_the_robot(name):
    assert names("sensor.driver_gnss", made(driver=[gives(FIX, name), WIRE])) == set()
    assert names("sensor.driver_gnss", made(driver=[gives(FIX, "base/gps/fix"), WIRE])) == {"base/gps/fix"}, "the receiver of the base"


def test_a_program_that_makes_one_echo_of_several_is_no_lidar():
    driver = [gives(SCAN, "scan"), WIRE]
    assert names("sensor.driver_laser_scan", made(driver=[*driver, takes("sensor_msgs/msg/MultiEchoLaserScan", "echoes")])) == set()


@pytest.mark.parametrize("box", ["box", "landing_box", "dock", "station", "hangar"])
def test_the_box_that_a_drone_lands_in_does_not_fly(box):
    for brick, name, other in (("flight.trigger_land", "land", "takeoff"), ("flight.trigger_takeoff", "takeoff", "land")):
        assert names(brick, made(driver=[serves(f"{box}/{name}"), serves(f"{box}/{other}")])) == set()
        assert names(brick, made(driver=[serves(f"boxer/{name}"), serves(f"boxer/{other}")])) == {f"boxer/{name}"}


@pytest.mark.parametrize("group", ["teach", "teaching_arm", "demonstrator"])
def test_the_small_arm_that_a_person_moves_is_not_the_arm(group):
    small = [gives(JOINTS, f"{group}/joint_states"), gives(STAMPED_POSE, f"{group}/tool_pose"), WIRE]
    real = [gives(JOINTS, "left/joint_states"), gives(STAMPED_POSE, "left/tool_pose"), WIRE]
    for brick in ("arm.driver_joint_state", "arm.driver_tool_pose"):
        assert names(brick, made(driver=small)) == set() and len(names(brick, made(driver=real))) == 1


def started(brick, settings, listed=()):
    package, program = {**STARTED, "sensor.ouster_imu": ("ouster_ros", "os_driver"), "sensor.ouster_points": ("ouster_ros", "os_driver"),
                        "sensor.realsense_depth": REALSENSE, "sensor.realsense_image": REALSENSE, "sensor.realsense_info": REALSENSE,
                        "sensor.usb_cam_image": ("usb_cam", "usb_cam_node_exe")}[brick]
    return made([(package, program, settings)], other=list(listed))


RECORDING = [("sensor.realsense_image", "rosbag_filename", "/data/a.bag"), ("sensor.realsense_info", "rosbag_filename", "/data/a.bag"),
             ("sensor.realsense_depth", "rosbag_filename", "/data/a.bag"), *((one, "svo.svo_path", "/data/a.svo") for one in STARTED if ".zed_" in one)]
SIMULATED = [(one, "simulation.sim_enabled", value) for one in STARTED if ".zed_" in one for value in (True, "true", "on")]
NOT_SENT = [("sensor.ouster_imu", "proc_mask", "PCL|SCAN"), ("sensor.ouster_points", "proc_mask", "IMU|SCAN"), ("sensor.usb_cam_image", "pixel_format", "mjpeg")]
SENT = [("sensor.ouster_imu", "proc_mask", "IMU|PCL"), ("sensor.ouster_points", "proc_mask", "IMU|PCL|SCAN"), ("sensor.usb_cam_image", "pixel_format", "mjpeg2rgb"),
        ("sensor.realsense_depth", "rosbag_filename", "''"), ("sensor.zed_image", "svo.svo_path", "live"), ("sensor.zed_depth", "simulation.sim_enabled", False)]


def color(brick):
    """RealSense gives color only where a file of the robot says so."""
    return [has("enable_color", True)] if brick in ("sensor.realsense_image", "sensor.realsense_info") else []


@pytest.mark.parametrize("brick, setting, value", RECORDING + SIMULATED + NOT_SENT)
def test_a_driver_that_plays_back_or_simulates_or_sends_nothing_gives_no_role(brick, setting, value):
    assert names(brick, started(brick, {}, color(brick))) != set()
    assert names(brick, started(brick, {setting: value}, color(brick))) == set(), "in the launch file"
    assert names(brick, started(brick, {}, [*color(brick), has(setting, value)])) == set(), "in a parameter file"


@pytest.mark.parametrize("brick, setting, value", SENT)
def test_the_same_setting_that_leaves_the_device_on_changes_nothing(brick, setting, value):
    assert names(brick, started(brick, {setting: value})) == names(brick, started(brick, {})) != set()
    assert names(brick, started(brick, {}, [has(setting, value)])) == names(brick, started(brick, {}))


@pytest.mark.parametrize("setting, value", [("enable_depth", "no"), ("colorizer.enable", "on")])
def test_a_depth_picture_that_a_word_switches_off_is_off(setting, value):
    assert names("sensor.realsense_depth", started("sensor.realsense_depth", {}, [has(f"camera.{setting}", value)])) == set()


def test_the_converter_of_ublox_gives_nothing_without_the_program_that_has_the_receiver():
    converter = STARTED["sensor.ublox_dgnss_fix"]
    assert names("sensor.ublox_dgnss_fix", made([(*converter, {}), RECEIVER])) != set()
    assert names("sensor.ublox_dgnss_fix", made([(*converter, {})])) == set()


# Arms

WHEELS = [{"kind": "joint", "value": f"{one}_wheel", "joint_type": "continuous", "axis": [0, 1, 0], "parent": "base_link", "child": f"{one}_tire"}
          for one in ("left", "right")]


def broadcaster(*more):
    """A broadcaster beside an arm controller, with the model of an arm on wheels."""
    return controller(BROADCASTER, has("arm_ctl.type", FORWARD, "controller_manager"), has("joints", SIX, "arm_ctl"), *chain(*SIX), *WHEELS, *more)


@pytest.mark.parametrize("more, fits", [
    ([], True),
    ([has("joints", SIX)], True),
    ([has("joints", [*SIX, "left_wheel", "right_wheel"])], True),
    ([has("use_local_topics", False)], True),
    ([has("joints", ["left_wheel", "right_wheel"])], False),
    ([has("use_local_topics", True)], False),  # then it publishes under its own name
])
def test_a_broadcaster_gives_the_arm_only_when_it_lists_the_arm_under_the_common_name(more, fits):
    assert (names("arm.joint_state_broadcaster", broadcaster(*more)) != set()) is fits


def test_a_broadcaster_under_its_own_name_gives_no_wheel_state_either():
    wheels = has("left_wheel_names", ["left_wheel"], "base_ctl")
    assert names("base.wheel_state_broadcaster", controller(BROADCASTER, wheels)) != set()
    assert names("base.wheel_state_broadcaster", controller(BROADCASTER, wheels, has("use_local_topics", True))) == set()


@pytest.mark.parametrize("brick", ["arm.driver_joint_state", "arm.driver_tool_pose"])
@pytest.mark.parametrize("program", [
    [gives(JOINTS, "leader/joint_states"), gives(STAMPED_POSE, "ee_pose"), WIRE],  # the arm that a person holds
    [gives(JOINTS, "control/joint_states"), gives(STAMPED_POSE, "ee_pose"), WIRE],
    [gives(JOINTS, "target/joint_states"), gives(STAMPED_POSE, "tool_pose"), WIRE],  # a planner that shows its plan
    [gives(JOINTS, "joint_states"), gives(STAMPED_POSE, "tool_pose"), has("device", "cuda")],
])
def test_a_leader_arm_and_a_planner_are_no_arm(brick, program):
    assert names(brick, made(other=program)) == set()


@pytest.mark.parametrize("brick", ["arm.driver_joint_state", "arm.driver_tool_pose"])
def test_the_name_of_a_controller_before_the_joints_changes_nothing(brick):
    assert names(brick, made(driver=[gives(JOINTS, "arm_controller/joint_states"), *ARM[1:]])) != set()


@pytest.mark.parametrize("brick, kind, setting, real, wrong", [
    ("arm.pose_broadcaster", "pose_broadcaster/PoseBroadcaster", "pose_name", ["tcp_pose", "$(var tf_prefix)tcp_pose", "left_tool"],
     ["base_mocap", "wheel_pose", "stool"]),
    ("arm.wrench_broadcaster", "force_torque_sensor_broadcaster/ForceTorqueSensorBroadcaster", "sensor_name", ["tcp_fts_sensor", "tool_ft", "wrist"],
     ["push_handle", "wheel_force", "left_foot"]),
])
def test_a_pose_and_a_force_sensor_elsewhere_are_none_of_the_tool(brick, kind, setting, real, wrong):
    for name in real:
        assert names(brick, controller(kind, has(setting, name))) != set(), name
    for name in wrong:
        assert names(brick, controller(kind, has(setting, name), has("frame_id", "map"))) == set(), name


def test_the_force_sensor_may_tell_its_place_by_its_frame():
    kind = "force_torque_sensor_broadcaster/ForceTorqueSensorBroadcaster"
    assert names("arm.wrench_broadcaster", controller(kind, has("sensor_name", "ft1"), has("frame_id", "fanuc_flange"))) != set()
    assert names("arm.wrench_broadcaster", controller(kind, has("sensor_name", "ft1"))) == set()


def test_a_program_that_switches_the_motors_of_the_wheels_gives_no_role():
    asks = serves("wheel_motors/set_dxl_torque", "calls", "std_srvs/srv/SetBool")
    assert roles(made(depends=["rclcpp"], manager=[asks])) == set()


def test_the_activation_of_a_gripper_needs_a_gripper_beside_it():
    kind, gripper = "robotiq_controllers/RobotiqActivationController", has("g_ctl.type", "position_controllers/GripperActionController", "controller_manager")
    assert names("gripper.robotiq_activation", controller(kind, gripper)) != set()
    assert names("gripper.robotiq_activation", controller(kind)) == set()


# Bases

@pytest.mark.parametrize("brick, kind, wheels", [
    ("base.diff_drive_odometry", DIFF, has("left_wheel_names", ["left_wheel"])),
    ("base.bicycle_odometry", BICYCLE, has("steering_joints_names", ["steer"])),
])
def test_a_controller_that_works_the_way_out_of_the_commands_gives_no_odometry(brick, kind, wheels):
    """With open_loop it says that it moved because it was told to, also when a wheel is blocked."""
    assert names(brick, controller(kind, wheels)) == names(brick, controller(kind, wheels, has("open_loop", False))) != set()
    assert names(brick, controller(kind, wheels, has("open_loop", True))) == set()
    assert names(brick, controller(kind, wheels, has("open_loop", True, "other_ctl"))) != set()


@pytest.mark.parametrize("setting, blind, real", [("open_loop", True, False), ("odom.open_loop", True, False), ("use_pulse_counters", False, True),
                                                  ("use_encoders", False, True), ("use_wheel_encoder", False, True)])
def test_a_driver_that_works_the_way_out_of_the_commands_gives_no_odometry(setting, blind, real):
    driver = [takes(TWIST, "cmd_vel"), gives(ODOMETRY, "odom")]
    assert names("base.own_driver_odometry", made(driver=[*driver, has(setting, real)])) == {"odom"}
    assert names("base.own_driver_odometry", made(driver=[*driver, has(setting, blind)])) == set()


@pytest.mark.parametrize("message_type", [TWIST, "geometry_msgs/msg/TwistStamped"])
def test_a_game_pad_may_drive_with_both_types(message_type):
    assert names("base.joystick", made(teleop=[takes("sensor_msgs/msg/Joy", "joy"), gives(message_type, "cmd_vel")])) == {"joy"}


def test_a_mecanum_base_gives_the_limits_of_its_controller():
    brick = BRICKS["base.mecanum_command"]
    assert {"speed_limit", "turn_rate_limit", "acceleration_limit"} <= {one["fact"] for one in brick["reads"]}
