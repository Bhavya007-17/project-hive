"""The bricks for drivers and vendor controllers on made-up facts: each one fires on its pattern and on no look-alike."""

import fnmatch

import pytest

from hive_composer import library
from hive_composer.library import recognize

BRICKS = library.load(drafts=True).bricks
IMU, FIX, IMAGE = "sensor_msgs/msg/Imu", "sensor_msgs/msg/NavSatFix", "sensor_msgs/msg/Image"
JOINTS, TWIST, CLOCK = "sensor_msgs/msg/JointState", "geometry_msgs/msg/Twist", "rosgraph_msgs/msg/Clock"
POSE, STAMPED_POSE = "geometry_msgs/msg/Pose", "geometry_msgs/msg/PoseStamped"
TRIGGER = "std_srvs/srv/Trigger"


def topic(direction, message_type, name):
    return {"kind": "topic", "direction": direction, "message_type": message_type, "value": name}


def gives(message_type, name):
    return topic("publishes", message_type, name)


def takes(message_type, name):
    return topic("subscribes", message_type, name)


def serves(name, direction="serves", message_type=TRIGGER):
    return {"kind": "service", "direction": direction, "message_type": message_type, "value": name}


def has(name, value="/dev/ttyUSB0", node="ctl"):
    return {"kind": "parameter", "name": name, "value": value, "node": node}


def place(file):
    return {"kind": "code_line", "input": "code1", "file": file, "lines": [1, 1], "quote": "x"}


def made(nodes=(), depends=(), **programs):
    """Facts of one package with these programs, each in a file of its own, and with these launch nodes."""
    listed = [{"id": f"x{at}.{one['kind']}", "status": "confirmed", "package": "toy", "sources": [place(f"{program}.cpp")]} | one
              for at, (program, one) in enumerate((program, one) for program, parts in programs.items() for one in parts)]
    package = {"name": "toy", "depends": [{"name": one, "tag": "depend"} for one in depends],
               "programs": [{"name": one, "files": [f"{one}.cpp"]} for one in programs]}
    started = [{"package": package, "program": program, "source": place("a.launch.py"),
                "settings": [{"name": name, "value": value} for name, value in settings.items()]}
               for package, program, settings in nodes]
    return {"facts": listed, "packages": [package], "launch_nodes": started}


def names(brick, facts):
    """What fills the role of this brick: the names of its topics or services, or of the released endpoint."""
    values = {one["id"]: one.get("value") for one in facts["facts"]}
    released = (BRICKS[brick].get("endpoint") or {}).get("name")
    return {released or values[hit.interface[0]] for hit in recognize.run_brick(BRICKS[brick], facts)}


WIRE, COMMAND, WHEEL = has("serial_port"), takes(TWIST, "cmd_vel"), has("wheel_radius", 0.05)
ARM = [gives(JOINTS, "joint_states"), gives(STAMPED_POSE, "tool_pose"), has("robot_ip", "x")]

# Each made-up program gives the name on the right from the brick on the left.
FIRES = [
    ("sensor.driver_imu", [gives(IMU, "imu/data"), WIRE], "imu/data"),
    ("sensor.driver_imu", [gives(IMU, "imu/data"), has("uart.baudrate", 115200)], "imu/data"),
    ("sensor.driver_gnss", [gives(FIX, "gps/fix"), WIRE], "gps/fix"),
    ("sensor.driver_gnss", [gives(FIX, "rtk_position"), has("device_name")], "rtk_position"),
    ("base.driver_wheel_state", [gives(JOINTS, "joint_states"), COMMAND, WHEEL], "joint_states"),
    ("base.driver_wheel_state", [gives(JOINTS, "joint_states"), takes(TWIST, "commands/velocity"), has("wheel_left_joint_name", "l")],
     "joint_states"),
    ("base.driver_bumper", [gives("toy_msgs/msg/BumperEvent", "events/bumper"), COMMAND], "events/bumper"),
    ("base.driver_bumper", [gives("toy_msgs/msg/Cliff", "cliff"), COMMAND], "cliff"),
    ("arm.driver_tool_pose", ARM, "tool_pose"),
    ("arm.driver_tool_pose", [gives(JOINTS, "feedback/joint_states"), gives(POSE, "feedback/tcp_pose"), has("can_port")], "feedback/tcp_pose"),
    ("arm.driver_joint_state", ARM, "joint_states"),
    ("arm.driver_joint_state", [*ARM, takes(JOINTS, "control/joint_states")], "joint_states"),
    ("flight.trigger_takeoff", [serves("drone/takeoff"), serves("drone/land")], "drone/takeoff"),
    ("flight.trigger_land", [serves("~/takeoff"), serves("~/land")], "~/land"),
]
DRIVERS = sorted({brick for brick, _, _ in FIRES})


@pytest.mark.parametrize("brick, program, name", FIRES)
def test_a_driver_gives_what_it_publishes_or_serves(brick, program, name):
    assert names(brick, made(driver=program)) == {name}


# A program that looks like the driver of the brick and is none, each for another reason.
LOOKS_LIKE = [
    ("sensor.driver_imu", [gives(IMU, "imu/data")], "nothing shows a wire to an IMU"),
    ("sensor.driver_imu", [gives(IMU, "imu/filtered"), takes(IMU, "imu/data"), WIRE], "a filter"),
    ("sensor.driver_imu", [gives(IMU, "imu"), takes(IMAGE, "image"), WIRE], "motion worked out from pictures"),
    ("sensor.driver_imu", [gives(IMU, "imu"), has("transport", "udp")], "a word that only holds the word of a wire"),
    ("sensor.driver_gnss", [gives(FIX, "gps/fix")], "a made-up place, or one from elsewhere"),
    ("sensor.driver_gnss", [gives(FIX, "gps/filtered"), takes(FIX, "gps/fix"), WIRE], "a filter"),
    ("sensor.driver_gnss", [gives(FIX, "home_point"), WIRE], "the place where the drone took off"),
    ("sensor.driver_gnss", [gives(FIX, "gps/goal"), WIRE], "a place to go to"),
    ("sensor.driver_gnss", [gives(FIX, "global_position"), WIRE], "an estimate, nothing says that a receiver gives it"),
    ("base.driver_wheel_state", [gives(JOINTS, "joint_states"), COMMAND], "joints that may be those of an arm or a head"),
    ("base.driver_wheel_state", [gives(JOINTS, "joint_states"), WHEEL], "a program that only shows a model"),
    ("base.driver_wheel_state", [gives(JOINTS, "joint_states"), takes(JOINTS, "wheel_states"), COMMAND, WHEEL], "a program that passes joints on"),
    ("base.driver_wheel_state", [gives(JOINTS, "platform/motors/cmd"), COMMAND, WHEEL], "a command to the motors"),
    ("base.driver_bumper", [gives("toy_msgs/msg/BumperEvent", "events/bumper")], "a keyboard program for a test"),
    ("base.driver_bumper", [gives("toy_msgs/msg/BumperEvent", "bumper"), takes("toy_msgs/msg/BumperEvent", "raw"), COMMAND], "a filter"),
    ("base.driver_bumper", [gives("toy_msgs/msg/BumperSettings", "bumper"), COMMAND], "settings"),
    ("arm.driver_tool_pose", [gives(JOINTS, "joint_states"), gives(STAMPED_POSE, "tool_pose")], "a planner that shows its plan"),
    ("arm.driver_tool_pose", [gives(STAMPED_POSE, "tool_pose"), has("robot_ip")], "a tracker that sees a tool"),
    ("arm.driver_tool_pose", [gives(JOINTS, "joint_states"), gives(STAMPED_POSE, "target_tcp_pose"), has("robot_ip")], "a target"),
    ("arm.driver_tool_pose", [gives(JOINTS, "joint_states"), gives(STAMPED_POSE, "warm_position"), has("robot_ip")], "another word"),
    ("arm.driver_tool_pose", [takes(JOINTS, "joint_states"), *ARM], "a program that works the pose out of the joints"),
    ("arm.driver_joint_state", [gives(JOINTS, "joint_states"), has("robot_ip")], "may be the wheels of a base"),
    ("arm.driver_joint_state", [gives(JOINTS, "joint_states"), gives(STAMPED_POSE, "tool_pose")], "a planner that shows its plan"),
    ("arm.driver_joint_state", [gives(JOINTS, "leader_joint_states"), *ARM[1:]], "the arm that a person holds"),
    ("arm.driver_joint_state", [gives(JOINTS, "gripper_joint_states"), *ARM[1:]], "a gripper"),
    ("flight.trigger_takeoff", [serves("takeoff")], "a service without the one that lands"),
    ("flight.trigger_takeoff", [serves("takeoff", "calls"), serves("land", "calls")], "a remote control"),
    ("flight.trigger_takeoff", [serves("takeoff_check"), serves("land")], "a check"),
    ("flight.trigger_land", [serves("land")], "a service without the one that takes off"),
    ("flight.trigger_land", [serves("takeoff"), serves("island")], "another word"),
    ("flight.trigger_land", [serves("takeoff", "calls"), serves("land", "calls")], "a remote control"),
]


@pytest.mark.parametrize("brick, program, why", LOOKS_LIKE)
def test_a_program_that_only_looks_like_the_driver_gives_nothing(brick, program, why):
    assert names(brick, made(other=program)) == set(), why


@pytest.mark.parametrize("brick", DRIVERS)
def test_every_driver_brick_has_a_look_alike(brick):
    assert brick in {one for one, _, _ in LOOKS_LIKE}


@pytest.mark.parametrize("brick, program, name", FIRES)
def test_the_signs_of_a_driver_stand_in_one_program(brick, program, name):
    """Its topic in one program and the rest in another one is no driver."""
    topics = [one for one in program if one.get("value") == name]
    rest = [one for one in program if one not in topics]
    assert names(brick, made(one=topics, two=rest)) == set()


@pytest.mark.parametrize("brick, program, name", FIRES)
def test_a_simulator_is_no_driver(brick, program, name):
    assert names(brick, made(simulator=[*program, gives(CLOCK, "/clock")])) == set()
    assert names(brick, made(bridge=program, depends=["rclcpp", "gz-transport13"])) == set()
    assert names(brick, made(driver=program, depends=["rclcpp", "ros_gz_sim"])) == {name}, "its package can also start Gazebo"


# Released drivers: the launch file starts them, and the brick holds the name of the topic.

REALSENSE = ("realsense2_camera", "realsense2_camera_node")
ZED = ("zed_components", "stereolabs::ZedCamera")
STARTED = {
    "sensor.sick_safety_scan": ("sick_safetyscanners2", "sick_safetyscanners2_node"),
    "sensor.bno055_imu": ("bno055", "bno055"),
    "sensor.ublox_dgnss_fix": ("ublox_nav_sat_fix_hp_node", "ublox_nav_sat_fix_hp::UbloxNavSatHpFixNode"),
    "sensor.zed_image": ZED,
    "sensor.zed_info": ZED,
    "sensor.zed_depth": ZED,
    "sensor.mavros_imu": ("mavros", "mavros_node"),
    "sensor.mavros_gnss": ("mavros", "mavros_node"),
    "flight.mavros_land": ("mavros", "mavros_node"),
    "flight.mavros_odometry": ("mavros", "mavros_node"),
}

RECEIVER = ("ublox_dgnss_node", "ublox_dgnss::UbloxDGNSSNode", {})  # the program that talks to the u-blox receiver


@pytest.mark.parametrize("brick", STARTED)
def test_a_released_driver_gives_its_topic_when_a_launch_file_starts_it(brick):
    package, program = STARTED[brick]
    beside = [RECEIVER] if brick == "sensor.ublox_dgnss_fix" else []
    assert names(brick, made([(package, program, {}), *beside])) == {BRICKS[brick]["endpoint"]["name"]}
    assert names(brick, made([(package, "another_program", {}), *beside])) == set()
    assert names(brick, made([("another_package", program, {}), *beside])) == set()
    waits = made([(package, program, {}), *beside])
    waits["launch_nodes"][0]["hangs_on"] = ["a.parameter"]
    assert names(brick, waits) == set(), "nothing says that it starts"


OFF = [False, "false", "FALSE", "off", "no"]


@pytest.mark.parametrize("brick, setting, values", [
    ("sensor.zed_image", "video.publish_rgb", OFF),
    ("sensor.zed_info", "video.publish_rgb", OFF),
    ("sensor.zed_depth", "depth.publish_depth_map", OFF),
    ("sensor.zed_depth", "depth.depth_mode", ["NONE", "none"]),
    ("sensor.zed_depth", "depth.openni_depth_mode", [True, "true", "on"]),  # then it counts in millimeters
    ("sensor.bno055_imu", "ros_topic_prefix", ["", "imu/", "/bno055/"]),
])
def test_a_released_driver_that_is_told_otherwise_gives_nothing(brick, setting, values):
    for value in values:
        assert names(brick, made([(*STARTED[brick], {setting: value})])) == set(), f"{value!r} in the launch file"
        assert names(brick, made([(*STARTED[brick], {})], other=[has(setting, value)])) == set(), f"{value!r} in a parameter file"


MAVROS = ("mavros", "mavros_node")
PLUGINS = {"flight.mavros_land": "command", "flight.mavros_takeoff": "command", "flight.mavros_arming": "command", "flight.mavros_mode": "sys_status",
           "flight.mavros_odometry": "local_position", "sensor.mavros_imu": "imu", "sensor.mavros_gnss": "global_position"}


@pytest.mark.parametrize("brick", PLUGINS)
def test_mavros_gives_nothing_of_a_plugin_that_the_robot_leaves_out(brick):
    for setting, value in (("plugin_denylist", ["ftp", PLUGINS[brick]]), ("plugin_denylist", ["*"]), ("plugin_allowlist", ["ftp"])):
        assert names(brick, made([(*MAVROS, {setting: value})])) == set(), f"{setting} {value} in the launch file"
        assert names(brick, made([(*MAVROS, {})], other=[has(setting, value)])) == set(), f"{setting} {value} in a parameter file"
    others = made([(*MAVROS, {}), ("mavros", "mavros::uas::UAS", {"plugin_denylist": ["*"]})], other=[has("plugin_denylist", ["ftp", "px4flow"])])
    assert names(brick, others) == {BRICKS[brick]["endpoint"]["name"]}
    asked = {"id": "plugin_allowlist.parameter", "name": "plugin_allowlist", "files": ["uas.cpp"], "source": place("uas.cpp")}
    assert names(brick, made([(*MAVROS, {})]) | {"unclear": [asked | {"package": "mavros"}]}) != set(), "the code of MAVROS names the setting"
    assert names(brick, made([(*MAVROS, {})]) | {"unclear": [asked | {"package": "toy"}]}) == set(), "a list of the robot that nobody can read"


# MAVROS compares each word of its lists like the name of a file, small and big letters alike: fnmatch with FNM_CASEFOLD.
OTHERS = ["waypoint", "setpoint_*", "SETPOINT_*", "vision_pose", "vision_*", "*vision*", "*_estimate", "*odometry*", "*odom*", "gps_*", "*gps*", "camera",
          "cam*", "*cam*", "image_*", "companion_process_status", "esc_*", "sys_time", "sys_t*", "home_position", "log_*", "landing_target", "?gps", "r[ac]*"]
PX4_LIST = ["image_pub", "vibration", "distance_sensor", "rangefinder", "wheel_odometry"]
APM_LIST = ["actuator_control", "ftp", "hil", "altitude", "debug_value", "image_pub", "px4flow", "vibration", "vision_speed_estimate", "wheel_odometry"]


def leaves_out(name):
    """Words that leave this plugin out, each in another way."""
    return [name.title(), name.upper(), f"{name[0]}*", f"{name[:2].upper()}*", f"*{name[-3:]}", f"?{name[1:]}", f"{name[:-1]}?", f"*{name[1:3]}*", "**", "?*", "[a-z]*",
            "[!x]*", f"[xyz{name[0]}]{name[1:]}", f"{name[0]}[[:alpha:]]*", f"{name[0]}*{name[-1]}", f"{name[:2]}*[a-z]", f"\\{name}", f"{name[0]}\\{name[1:]}"]


@pytest.mark.parametrize("brick", PLUGINS)
def test_mavros_gives_nothing_of_a_plugin_that_a_pattern_leaves_out(brick):
    for word in leaves_out(PLUGINS[brick]):
        if "[:" not in word and "\\" not in word:  # Python knows neither
            assert fnmatch.fnmatchcase(PLUGINS[brick], word.lower()), f"{word} is no such pattern"
        assert names(brick, made([(*MAVROS, {"plugin_denylist": ["ftp", word]})])) == set(), f"{word} in the launch file"
        assert names(brick, made([(*MAVROS, {})], other=[has("plugin_denylist", ["ftp", word])])) == set(), f"{word} in a parameter file"


@pytest.mark.parametrize("brick", PLUGINS)
def test_a_pattern_for_other_plugins_changes_nothing(brick):
    others = [word for word in OTHERS if not fnmatch.fnmatchcase(PLUGINS[brick], word.lower())]
    assert len(others) == len(OTHERS)
    for listed in ([word] for word in others), (PX4_LIST, APM_LIST):
        for words in listed:
            assert names(brick, made([(*MAVROS, {"plugin_denylist": words})])) != set(), f"{words} in the launch file"
            assert names(brick, made([(*MAVROS, {})], other=[has("plugin_denylist", words)])) != set(), f"{words} in a parameter file"


@pytest.mark.parametrize("brick", PLUGINS)
def test_mavros_gives_what_a_plugin_gives_when_the_list_of_the_robot_names_it(brick):
    plugin = PLUGINS[brick]
    for listed in (["ftp", plugin], [plugin.upper()], ["*"]):
        assert names(brick, made([(*MAVROS, {"plugin_allowlist": listed})])) != set(), f"{listed} in the launch file"
        assert names(brick, made([(*MAVROS, {})], other=[has("plugin_allowlist", listed)])) != set(), f"{listed} in a parameter file"
    for listed in ([f"{plugin}_2"], [f"my_{plugin}"], f"[ftp, {plugin}]"):
        assert names(brick, made([(*MAVROS, {"plugin_allowlist": listed})])) == set(), f"{listed} in the launch file"
        assert names(brick, made([(*MAVROS, {})], other=[has("plugin_allowlist", listed)])) == set(), f"{listed} in a parameter file"
    both = [has("plugin_allowlist", [plugin]), has("plugin_allowlist", ["ftp"])]
    assert names(brick, made([(*MAVROS, {})], other=both)) == set(), "one of two lists leaves it out"
    unread = made([(*MAVROS, {"plugin_allowlist": ["ftp"]})])
    del unread["launch_nodes"][0]["settings"][0]["value"]
    assert names(brick, unread) == set(), "a list that the launch file works out"


@pytest.mark.parametrize("brick, settings", [
    ("sensor.zed_image", {"video.publish_rgb": True, "depth.depth_mode": "NONE"}),
    ("sensor.zed_depth", {"depth.depth_mode": "NEURAL", "depth.openni_depth_mode": False, "video.publish_rgb": False}),
    ("sensor.bno055_imu", {"ros_topic_prefix": "bno055/"}),
])
def test_a_setting_that_leaves_the_topic_on_changes_nothing(brick, settings):
    assert names(brick, made([(*STARTED[brick], settings)], other=[has(*one) for one in settings.items()])) != set()


@pytest.mark.parametrize("brick", ["sensor.realsense_image", "sensor.realsense_info"])
def test_a_realsense_camera_gives_color_only_where_the_robot_says_so(brick):
    """Some of these cameras have no color sensor, and the driver does not say which, so its own default is no proof."""
    started = [(*REALSENSE, {})]
    assert names(brick, made(started, other=[has("enable_color", True)])) == {BRICKS[brick]["endpoint"]["name"]}
    assert names(brick, made(started)) == set()
    assert names(brick, made(started, other=[has("enable_color", False)])) == set()
    assert names(brick, made(started, other=[has("enable_depth", True)])) == set()
    assert names(brick, made(other=[has("enable_color", True)])) == set()
    assert names(brick, made([(*REALSENSE, {"enable_color": "off"})], other=[has("enable_color", True)])) == set()


@pytest.mark.parametrize("word", ["Y8", "y16", "RAW8", "RAW10"])
def test_a_realsense_camera_with_a_gray_format_gives_no_color(word):
    listed = [has("enable_color", True), has("rgb_camera.color_format", word)]
    assert names("sensor.realsense_image", made([(*REALSENSE, {})], other=listed)) == set()
    listed[1] = has("rgb_camera.color_format", "RGB8")
    assert names("sensor.realsense_image", made([(*REALSENSE, {})], other=listed)) != set()


# Controllers of ros2_control.

def controller(kind, *more):
    return made(other=[has("ctl.type", kind, "controller_manager"), *more])


def chain(*joints):
    """A model with these joints, one after another and each on another axis, as in an arm."""
    above = ["base_link", *(f"{one}_part" for one in joints)]
    return [{"kind": "joint", "value": one, "joint_type": "revolute", "axis": [at % 2, 1 - at % 2, 0], "parent": on, "child": f"{one}_part"}
            for at, (one, on) in enumerate(zip(joints, above))]


FORWARD = "forward_command_controller/ForwardCommandController"
SIX = ["j1", "j2", "j3", "j4", "j5", "j6"]


def test_a_forward_controller_takes_the_positions_of_an_arm():
    assert names("arm.forward_position_command", controller(FORWARD, has("interface_name", "position"), has("joints", SIX), *chain(*SIX))) == {
        "/$controller/commands"}


@pytest.mark.parametrize("more, why", [
    ([has("joints", SIX), *chain(*SIX)], "nothing says what the numbers mean"),
    ([has("interface_name", "effort"), has("joints", SIX), *chain(*SIX)], "forces"),
    ([has("interface_name", "velocity"), has("joints", SIX), *chain(*SIX)], "speeds"),
    ([has("interface_name", "position", "other_ctl"), has("joints", SIX), *chain(*SIX)], "the word of another controller"),
    ([has("interface_name", "position"), has("joints", ["left", "right"])], "two joints that nobody knows"),
])
def test_a_forward_controller_of_something_else_is_none(more, why):
    assert names("arm.forward_position_command", controller(FORWARD, *more)) == set(), why


def test_the_scaled_controller_of_fanuc_offers_the_trajectory():
    kind = "fanuc_controllers/ScaledJointTrajectoryController"
    assert names("arm.fanuc_scaled_trajectory_action", controller(kind, has("joints", SIX))) == {"/$controller/follow_joint_trajectory"}
    assert names("arm.fanuc_scaled_trajectory_action", controller(kind)) == set()
    assert names("arm.fanuc_scaled_trajectory_action", controller(kind, has("joints", SIX, "other_ctl"))) == set()
    assert names("arm.fanuc_scaled_trajectory_action", controller("fanuc_controllers/FanucGPIOController", has("joints", SIX))) == set()
