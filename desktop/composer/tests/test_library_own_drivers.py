"""The robot's own driver on made-up facts: both types of a velocity command, both names, and who only looks like it."""

import pytest

from hive_composer import library
from hive_composer.library import recognize

SOURCE = {"kind": "code_line", "input": "code1", "file": "a.cpp", "lines": [1, 1], "quote": "x"}
BRICKS = [one for one in library.load(drafts=True).bricks.values() if one["id"].startswith("base.own_driver")]
TWIST, STAMPED = "geometry_msgs/msg/Twist", "geometry_msgs/msg/TwistStamped"
ODOMETRY, JOINTS = "nav_msgs/msg/Odometry", "sensor_msgs/msg/JointState"


def takes(message_type, name, package="base"):
    return {"kind": "topic", "direction": "subscribes", "message_type": message_type, "value": name, "package": package}


def gives(message_type, name, package="base"):
    return takes(message_type, name, package) | {"direction": "publishes"}


BUMPER = gives("base_msgs/msg/Bumper", "bumper")  # what it touches, or a wheel that hangs in the air: a driver of wheels tells it
WHEELS = {"kind": "parameter", "name": "wheel_diameter", "value": 0.05, "node": "base", "package": "base"}


def found(*listed, depends=()):
    """Every role with the types and names of the topics that fill it."""
    made = [{"id": f"x{at}.{one['kind']}", "status": "confirmed", "sources": [SOURCE]} | one for at, one in enumerate(listed)]
    package = {"name": "base", "depends": [{"name": one, "tag": "depend"} for one in depends], "programs": []}
    facts = {"facts": made, "packages": [package], "launch_nodes": []}
    topics = {one["id"]: one for one in made}
    return {(brick["role"], topics[hit.interface[0]]["message_type"], topics[hit.interface[0]]["value"])
            for brick in BRICKS for hit in recognize.run_brick(brick, facts)}


@pytest.mark.parametrize("more", [[WHEELS], [gives(ODOMETRY, "odom"), BUMPER]])
@pytest.mark.parametrize("name", ["cmd_vel", "commands/velocity", "/base/commands/velocity"])
@pytest.mark.parametrize("message_type", [TWIST, STAMPED])
def test_an_own_driver_is_found_with_the_type_that_it_takes(message_type, name, more):
    commands = {one for one in found(takes(message_type, name), *more) if one[0] == "base.velocity_command"}
    assert commands == {("base.velocity_command", message_type, name)}


@pytest.mark.parametrize("command", [takes(STAMPED, "cmd_vel"), takes(TWIST, "commands/velocity")])
def test_such_a_driver_also_gives_the_odometry(command):
    assert ("base.odometry", ODOMETRY, "odom") in found(command, gives(ODOMETRY, "odom"))


def test_the_programs_around_a_driver_do_not_count():
    """As at a Kobuki: docking, keyboard and wandering send commands, each from a package of its own."""
    around = [gives(TWIST, "commands/velocity", "docking"), takes(ODOMETRY, "odom", "docking"),
              gives(TWIST, "cmd_vel", "keyboard"), gives(TWIST, "commands/velocity", "walker")]
    assert found(*around) == set()
    driver = [takes(TWIST, "commands/velocity"), gives(ODOMETRY, "odom")]
    assert found(*driver, *around) == found(*driver) != set()


@pytest.mark.parametrize("more", [[WHEELS], [gives(ODOMETRY, "odom"), BUMPER], [gives(JOINTS, "wheel_states")]])
@pytest.mark.parametrize(
    "taken, sent",
    [
        (takes(STAMPED, "cmd_vel"), gives(STAMPED, "commands/velocity")),
        (takes(STAMPED, "cmd_vel"), gives(STAMPED, "base_controller/reference")),
        (takes(TWIST, "cmd_vel"), gives(STAMPED, "base_controller/reference")),
        (takes(STAMPED, "cmd_vel"), gives(TWIST, "smoothed")),
        (takes(TWIST, "commands/velocity"), gives(TWIST, "cmd_vel")),
    ],
)
def test_a_program_that_passes_the_command_on_is_no_driver(taken, sent, more):
    assert not {one for one in found(taken, sent, *more) if one[0] == "base.velocity_command"}


PORT = WHEELS | {"name": "serial_port", "value": "/dev/ttyUSB0"}


@pytest.mark.parametrize("more", [[WHEELS, gives(ODOMETRY, "odom")], [WHEELS, gives(JOINTS, "joint_states")],
                                  [WHEELS | {"name": "encoder_resolution"}, gives("sensor_msgs/msg/Imu", "imu")]])
@pytest.mark.parametrize("measured", ["vel_raw", "wheel_odometry", "odom/twist", "actual_velocity", "measured_vel", "/base/current_speed",
                                      "wheel_feedback", "state/velocity", "estimated/vel"])
@pytest.mark.parametrize("message_type", [TWIST, STAMPED])
def test_a_driver_on_a_port_may_also_tell_the_speed_that_it_measured(message_type, measured, more):
    """The Rosmaster X3 has only the last of these three: the counts of its encoder and an IMU."""
    assert ("base.velocity_command", TWIST, "cmd_vel") in found(takes(TWIST, "cmd_vel"), gives(message_type, measured), *more, PORT)


@pytest.mark.parametrize("more", [[WHEELS, gives(JOINTS, "joint_states")], [WHEELS, gives(ODOMETRY, "odom")]])
@pytest.mark.parametrize("sent", ["crawler/velocity", "brawn_vel", "factual_twist", "currents", "understated"])
def test_a_word_that_only_holds_the_word_of_a_measured_speed_is_none(sent, more):
    assert not {one for one in found(takes(TWIST, "cmd_vel"), gives(TWIST, sent), *more, PORT) if one[0] == "base.velocity_command"}


@pytest.mark.parametrize("more", [[WHEELS, gives(JOINTS, "joint_states")], [WHEELS, gives(ODOMETRY, "odom")]])
@pytest.mark.parametrize("sent", ["cmd_vel_raw", "raw_cmd_vel", "command/current", "vel_out", "control_vel", "odom_cmd"])
def test_a_command_with_such_a_word_in_its_name_is_still_passed_on(sent, more):
    assert not {one for one in found(takes(TWIST, "cmd_vel"), gives(TWIST, sent), *more, PORT) if one[0] == "base.velocity_command"}


@pytest.mark.parametrize("name", ["gimbal/cmd_vel", "/robot/arm/cmd_vel", "ptz_cmd_vel", "left_arm/cmd_vel", "arm2/commands/velocity",
                                  "cmd_vel_head", "conveyor/cmd_vel", "panTilt/cmd_vel", "leftArm/cmd_vel", "robotHead/cmd_vel", "PTZ/cmd_vel", "Gimbal/cmd_vel"])
@pytest.mark.parametrize("more", [WHEELS, WHEELS | {"name": "encoder_resolution"}, gives(ODOMETRY, "odom"), gives("a_msgs/msg/WheelCommand", "wheel_cmd")])
def test_the_speed_of_another_part_is_none_of_the_base(name, more):
    assert found(takes(TWIST, name), more, PORT) == set()


@pytest.mark.parametrize("name", ["/robot/base/cmd_vel", "harmony/cmd_vel", "cmd_vel_nav", "ahead/cmd_vel", "mower/cmd_vel", "robotHarmony/cmd_vel"])
def test_a_name_that_only_holds_the_word_of_such_a_part_still_counts(name):
    assert found(takes(TWIST, name), WHEELS) == {("base.velocity_command", TWIST, name)}


@pytest.mark.parametrize("name", ["gimbal_encoder_resolution", "arm.encoder_cpr", "lidar_encoder_ticks", "pan.motor.encoder_ppr"])
def test_the_encoder_of_another_part_is_no_sign_of_wheels(name):
    assert found(takes(TWIST, "cmd_vel"), WHEELS | {"name": name}) == set()


@pytest.mark.parametrize("name", ["encoder_cpr", "left_encoder_ticks", "encoder_resolution"])
def test_the_counts_of_an_encoder_are_a_sign_of_wheels_beside_a_port_and_a_measured_speed(name):
    """All that the Rosmaster X3 shows: it has no setting for the size of a wheel and sends no odometry. A gimbal has an encoder too."""
    count, more = WHEELS | {"name": name}, [PORT, gives("sensor_msgs/msg/Imu", "imu"), gives(TWIST, "vel_raw")]
    assert found(takes(TWIST, "cmd_vel"), count, *more) == {("base.velocity_command", TWIST, "cmd_vel")}
    assert found(takes(TWIST, "cmd_vel"), count) == found(takes(TWIST, "cmd_vel"), count, *more[:2]) == set()


def test_a_driver_may_call_its_command_control_vel():
    assert found(takes(TWIST, "control_vel"), WHEELS) == {("base.velocity_command", TWIST, "control_vel")}
    assert found(takes(TWIST, "control_vel")) == set()


@pytest.mark.parametrize("library_of_gazebo", ["gz-transport13", "gz_transport_vendor", "ignition-transport11", "gz-msgs10"])
@pytest.mark.parametrize("command", [takes(STAMPED, "cmd_vel"), takes(TWIST, "commands/velocity"), takes(TWIST, "cmd_vel")])
def test_a_bridge_to_a_simulator_is_no_driver(command, library_of_gazebo):
    both = [command, gives(ODOMETRY, "odom"), BUMPER]
    assert found(*both, depends=["rclcpp", library_of_gazebo]) == set()
    assert found(*both, depends=["rclcpp", "ros_gz_sim"]) != set(), "a driver whose package can also start Gazebo"


@pytest.mark.parametrize(
    "command", [takes(TWIST, "commands/velocity_limit"), takes(TWIST, "subcommands/velocity"), takes(STAMPED, "filtered_twist"),
                takes("geometry_msgs/msg/TwistWithCovarianceStamped", "cmd_vel")]
)
def test_another_name_or_type_is_no_velocity_command(command):
    assert found(command, gives(ODOMETRY, "odom"), WHEELS) == set()


@pytest.mark.parametrize("more", [WHEELS, gives(ODOMETRY, "odom"), gives(JOINTS, "platform/motors/cmd")])
@pytest.mark.parametrize("message_type", [TWIST, STAMPED])
def test_beside_the_hardware_of_ros2_control_it_is_not_the_topic_that_turns_the_wheels(message_type, more):
    """As in clearpath_hardware_interfaces: there the lights take the command, and a controller drives the wheels."""
    both = [takes(message_type, "platform/cmd_vel"), more]
    assert not {one for one in found(*both, depends=["hardware_interface"]) if one[0] == "base.velocity_command"}


# The program counts, not the package. Each made-up program here stands in a file of its own.

LASER = "sensor_msgs/msg/LaserScan"
OWN_CODE = [one for one in library.load(drafts=True).bricks.values() if one["id"].startswith(("base.own_driver", "sensor.driver_"))]


def has(name, value="/dev/ttyUSB0"):
    return {"kind": "parameter", "name": name, "value": value, "node": "base", "package": "base"}


def found_in(made_of=None, **programs):
    """Every role with the name of its topic, in one package with these programs. `made_of`: the files that it names."""
    made = [{"id": f"x{at}.{one['kind']}", "status": "confirmed", "sources": [SOURCE | {"file": f"{program}.cpp"}]} | one
            for at, (program, one) in enumerate((program, one) for program, listed in programs.items() for one in listed)]
    known = programs if made_of is None else made_of
    package = {"name": "base", "depends": [], "programs": [{"name": one, "files": [f"{one}.cpp"]} for one in known]}
    facts = {"facts": made, "packages": [package], "launch_nodes": []}
    topics = {one["id"]: one for one in made}
    return {(brick["role"], topics[hit.interface[0]]["value"]) for brick in OWN_CODE for hit in recognize.run_brick(brick, facts)}


COMMAND, SCAN = ("base.velocity_command", "cmd_vel"), ("sensor.laser_scan", "scan")


@pytest.mark.parametrize("name", ["serial_port", "baud_rate", "can_interface", "port_name"])
def test_a_wire_to_something_is_no_sign_of_wheels(name):
    """A program for the lights has a serial port too, and it listens to the speed to blink when the robot turns."""
    assert found_in(lights=[takes(TWIST, "cmd_vel"), has(name)]) == set()


@pytest.mark.parametrize("beside", [has("serial_port"), has("wheel_radius", 0.05), gives(ODOMETRY, "odom"), gives(JOINTS, "wheel_states")])
def test_a_program_that_only_listens_is_no_driver_because_of_another_one_in_its_package(beside):
    assert COMMAND not in found_in(logger=[takes(TWIST, "cmd_vel")], other=[beside])
    assert COMMAND not in found_in(logger=[takes(TWIST, "cmd_vel")], other=[beside], made_of=["logger"])


@pytest.mark.parametrize("more", [[has("wheel_radius", 0.05)], [gives(ODOMETRY, "odom"), BUMPER]])
def test_a_driver_counts_beside_a_program_that_sends_commands(more):
    driver, teleop = [takes(TWIST, "cmd_vel"), *more], [gives(TWIST, "cmd_vel"), has("wheel_button", 3)]
    assert COMMAND in found_in(driver=driver, teleop=teleop)
    assert COMMAND not in found_in(driver=driver, teleop=teleop, made_of=["driver"]), "the sender may be a part of the driver"
    assert COMMAND not in found_in(driver=[*driver, *teleop])


def test_the_odometry_comes_from_the_program_that_drives():
    driver, filtered = [takes(TWIST, "cmd_vel"), gives(ODOMETRY, "odom"), BUMPER], [takes(ODOMETRY, "odom"), gives(ODOMETRY, "odom_filtered")]
    assert found_in(driver=driver, filter=filtered) == {COMMAND, ("base.odometry", "odom")}


@pytest.mark.parametrize("name", ["/twist", "base/twist", "cmd_twist", "twist_cmd"])
def test_another_name_of_the_command_needs_wheels_and_odometry(name):
    wheels, odometry = has("wheel_radius", 0.05), gives(ODOMETRY, "odom")
    assert ("base.velocity_command", name) in found_in(driver=[takes(TWIST, name), wheels, odometry])
    assert found_in(driver=[takes(TWIST, name), wheels]) == set()
    assert found_in(driver=[takes(TWIST, name), odometry]) == set()


@pytest.mark.parametrize("name", ["vel_raw", "twist_measured", "filtered_twist"])
def test_a_measured_speed_is_no_command(name):
    """As in the program of a Yahboom robot that makes the odometry out of the speed that its board measured."""
    assert found_in(odometry=[takes(TWIST, name), has("wheelbase", 0.25), gives(ODOMETRY, "odom_raw")]) == set()


@pytest.mark.parametrize("name", ["serial_port", "serial_baudrate", "device_ip", "hostname", "sensor_ip", "udp_port", "lidar_ip",
                                  "ip_address", "host_ip", "port"])
def test_a_scan_comes_from_the_program_that_is_wired_to_the_lidar(name):
    assert found_in(lidar=[gives(LASER, "scan"), has(name)]) == {SCAN}
    assert found_in(relay=[gives(LASER, "scan_filtered")], other=[has(name)]) == set()
    assert found_in(lidar=[gives(LASER, "scan"), has(name)], relay=[gives(LASER, "scan_low"), takes(LASER, "scan")]) == {SCAN}


@pytest.mark.parametrize("name", ["support_radius", "range_min", "transport", "description", "reported_frame"])
def test_a_word_that_only_holds_the_word_of_a_wire_is_none(name):
    assert found_in(maker=[gives(LASER, "scan"), has(name)]) == set()


@pytest.mark.parametrize("taken", [LASER, "sensor_msgs/msg/PointCloud2", "sensor_msgs/msg/Image"])
def test_a_scan_that_is_made_of_other_readings_is_no_scan_of_a_driver(taken):
    assert found_in(maker=[gives(LASER, "scan"), has("device_ip"), takes(taken, "points")]) == set()


@pytest.mark.parametrize("command", ["cmd_vel", "commands/velocity"])
def test_a_program_that_makes_the_clock_is_a_simulator(command):
    """As the one of Stretch in MuJoCo, that takes and sends the same as the driver of the real robot."""
    clock = gives("rosgraph_msgs/msg/Clock", "/clock")
    both = [takes(TWIST, command), gives(ODOMETRY, "odom"), has("wheel_radius", 0.05)]
    assert found_in(simulator=[*both, clock]) == set()
    assert ("base.velocity_command", command) in found_in(driver=both, simulator=[clock])


@pytest.mark.parametrize("name", ["cmd_vel_timeout_sec", "latch_cmd_duration", "max_seconds_uncommanded_travel"])
def test_the_time_without_a_command_is_read(name):
    """Kobuki, Create and the RoboClaw driver stop after that time, and each has its own word for it."""
    both = [takes(TWIST, "cmd_vel"), gives(ODOMETRY, "odom"), BUMPER, gives("base_msgs/msg/DriveCommand", "cmd_drive"),
            gives("rover_msgs/msg/MotorsCommand", "cmd_motors"), has("serial_port"), has("wheel_radius", 0.05)]
    made = [{"id": f"x{at}.{one['kind']}", "status": "confirmed", "sources": [SOURCE]} | one for at, one in enumerate([*both, has(name, 0.6)])]
    facts = {"facts": made, "packages": [{"name": "base", "depends": [{"name": "ugv_sdk", "tag": "depend"}], "programs": []}], "launch_nodes": []}
    drivers = [one for one in OWN_CODE if one["role"] == "base.velocity_command"]
    assert [hit.reads["command_timeout"] for one in drivers for hit in recognize.run_brick(one, facts)] == [["x7.parameter"]] * len(drivers)


def test_the_program_that_turns_the_speed_into_wheel_commands_takes_the_command():
    """As at the rover of JPL: one program works out the speed of each wheel, and another one turns the motors."""
    rover, motors = [takes(TWIST, "cmd_vel"), gives("base_msgs/msg/Drive", "/cmd_drive"), takes(JOINTS, "/drive_state")], gives(JOINTS, "/drive_state")
    command = gives("osr_interfaces/msg/CommandDrive", "/cmd_drive")
    assert found_in(rover=[rover[0], command, rover[2]], motors=[motors]) == found_in(rover=[rover[0], command]) == {COMMAND}
    assert found_in(rover=rover) == set(), "nothing shows that wheels follow"
    assert found_in(logger=[rover[0], rover[2]], motors=[motors, rover[1]]) == set()
    assert found_in(logger=[rover[0], gives("base_msgs/msg/Drive", "drive_report")], motors=[motors]) == set()


@pytest.mark.parametrize("name", ["wheel_odom_topic", "wheel_frame", "wheel_button", "left_wheel_topic"])
def test_a_name_of_something_else_is_no_sign_of_wheels(name):
    assert found_in(logger=[takes(TWIST, "cmd_vel"), has(name)]) == set()


def test_a_parameter_file_speaks_of_the_program_that_gets_it():
    """The launch file gives base.yaml to the driver and not to the logger. What it says to every node says it of none."""
    def read(node, started):
        kept = has("wheel_radius", 0.05) | {"id": "w.parameter", "status": "confirmed", "node": node, "sources": [
            {"kind": "param_file", "input": "code", "file": "bringup/config/base.yaml", "lines": [3, 3]}]}
        drives = {"id": "t.topic", "status": "confirmed", "sources": [SOURCE | {"file": "driver.cpp"}]} | takes(TWIST, "cmd_vel")
        listens = {"id": "l.topic", "status": "confirmed", "sources": [SOURCE | {"file": "logger.cpp"}]} | takes(TWIST, "cmd_vel_seen")
        place = {"input": "code", "file": "bringup/launch/a.launch.py", "lines": [5, 9], "kind": "code_line", "quote": "Node("}
        runs = {"id": "n", "what": "node", "package": "base", "program": started, "name": started, "arguments": [], "renames": [],
                "settings": [{"file": "config/base.yaml", "source": place}], "source": place}
        programs = [{"name": one, "files": [f"{one}.cpp"]} for one in ("driver", "logger")]
        facts = {"facts": [kept, drives, listens], "packages": [{"name": "base", "depends": [], "programs": programs, "source": place | {
            "file": "bringup/package.xml"}}], "launch_nodes": [runs], "inputs": [], "unclear": []}
        return {one for brick in OWN_CODE for hit in recognize.run_brick(brick, facts) for one in hit.interface}

    assert read("driver", "driver") == {"t.topic"}
    assert read("logger", "logger") == {"l.topic"}, "the file decides, not the name of the package"
    assert read("driver", "logger") == read("/**", "driver") == set()


# A robot on tracks: no file names a wheel, and the name of its odometry is only known while it runs.

def nameless(one, **more):
    """The same place in the code when its name is a variable: an open question, as the reader writes it."""
    return {key: value for key, value in one.items() if key not in ("value", "kind")} | {"why": "variable", "question": "Which name?"} | more


def found_with_open(sure: dict, open_ones: dict, depends=()):
    """Every role with the name of its topic, in one package with the programs of both."""
    made = [{"id": f"x{at}.{one['kind']}", "status": "confirmed", "sources": [SOURCE | {"file": f"{program}.cpp"}]} | one
            for at, (program, one) in enumerate((program, one) for program, listed in sure.items() for one in listed)]
    unclear = [{"id": f"open{at}.topic", "source": SOURCE | {"file": f"{program}.cpp"}} | one
               for at, (program, one) in enumerate((program, one) for program, listed in open_ones.items() for one in listed)]
    package = {"name": "base", "depends": [{"name": one, "tag": "depend"} for one in depends],
               "programs": [{"name": one, "files": [f"{one}.cpp"]} for one in sorted({*sure, *open_ones})]}
    facts = {"facts": made, "unclear": unclear, "packages": [package], "launch_nodes": []}
    topics = {one["id"]: one for one in made}
    return {(brick["role"], topics[hit.interface[0]]["value"]) for brick in OWN_CODE for hit in recognize.run_brick(brick, facts)}


OPEN_ODOMETRY = nameless(gives(ODOMETRY, "odom"))


def test_a_driver_whose_odometry_has_no_known_name_takes_the_speed():
    """The speed has a name and so it counts. The odometry has none, and a role without a topic is made up. Without a port it can
    be a program that works out where the robot will be, and without the library for a vehicle on the ground a boat or a drone."""
    tracks = {"tracks": [takes(TWIST, "cmd_vel"), has("port_name")]}
    for ground in (["ugv_sdk"], ["my_rover_msgs"]):
        assert found_with_open(tracks, {"tracks": [OPEN_ODOMETRY]}, ground) == {COMMAND}
        assert found_with_open({"tracks": [takes(TWIST, "cmd_vel")]}, {"tracks": [OPEN_ODOMETRY]}, ground) == set()
    for other in ([], ["libserial"], ["debugverse"]):
        assert found_with_open(tracks, {"tracks": [OPEN_ODOMETRY]}, other) == set()


@pytest.mark.parametrize("sure, open_ones, why", [
    ([takes(ODOMETRY, "odom")], [], "a recorder takes the speed and the odometry"),
    ([takes(ODOMETRY, "wheel/odom")], [OPEN_ODOMETRY], "a filter makes one odometry out of another one"),
    ([], [OPEN_ODOMETRY, nameless(takes(ODOMETRY, "odom"))], "a filter, and both names are open"),
    ([gives(TWIST, "cmd_vel_safe")], [OPEN_ODOMETRY], "a planner sends the speed on"),
    ([], [OPEN_ODOMETRY, nameless(gives(TWIST, "cmd_vel_safe"))], "a planner that sends it on under an open name"),
    ([takes("sensor_msgs/msg/Imu", "imu")], [OPEN_ODOMETRY], "a filter works it out from the speed and the turning"),
    ([gives("rosgraph_msgs/msg/Clock", "clock")], [OPEN_ODOMETRY], "a simulator gives the time"),
    ([], [OPEN_ODOMETRY | {"hangs_on": ["if_sim.parameter"]}], "it gives its odometry only under a condition that is open"),
    ([], [nameless(takes(ODOMETRY, "odom"))], "it takes an odometry under an open name"),
    ([], [nameless(gives("geometry_msgs/msg/PoseStamped", "pose"))], "it gives something else under an open name"),
    ([], [{key: value for key, value in OPEN_ODOMETRY.items() if key != "message_type"}], "the type is open as well"),
    ([], [{key: value for key, value in OPEN_ODOMETRY.items() if key != "direction"}], "nobody knows whether it gives or takes"),
], ids=lambda one: one if isinstance(one, str) else "")
def test_an_open_odometry_makes_no_driver_of_another_program(sure, open_ones, why):
    assert COMMAND not in found_with_open({"own": [takes(TWIST, "cmd_vel"), has("port_name"), *sure]}, {"own": open_ones}, ["ugv_sdk"]), why


def test_an_open_odometry_of_another_program_says_nothing():
    """A logger takes the speed, and the filter beside it in the same package gives an odometry."""
    logger = {"logger": [takes(TWIST, "cmd_vel"), has("port_name")]}
    assert found_with_open(logger, {"filter": [OPEN_ODOMETRY]}, ["ugv_sdk"]) == set()
    assert found_with_open(logger, {"logger": [], "unbuilt": [OPEN_ODOMETRY]}, ["ugv_sdk"]) == set()


@pytest.mark.parametrize("library_of_gazebo", ["gz-transport13", "ignition-msgs8"])
def test_a_bridge_to_a_simulator_with_an_open_odometry_is_no_driver(library_of_gazebo):
    bridge = {"bridge": [takes(TWIST, "cmd_vel"), has("port_name")]}
    assert found_with_open(bridge, {"bridge": [OPEN_ODOMETRY]}, ["ugv_sdk", library_of_gazebo]) == set()


# The third sign of a driver: the command for its motors, in a message of the robot's own. The name and the type both say so.

@pytest.mark.parametrize("command, name", [("rover_msgs/msg/MotorsCommand", "motors_command"), ("osr_interfaces/msg/CommandDrive", "/cmd_drive"),
                                           ("crawler_msgs/msg/WheelCommands", "base/wheel_cmd"), ("my_rover_msgs/msg/MotorCmd", "motor_commands")])
def test_a_driver_that_sends_its_motors_their_command_takes_the_speed(command, name):
    assert found_with_open({"parser": [takes(TWIST, "cmd_vel"), gives(command, name)]}, {}) == {COMMAND}


@pytest.mark.parametrize("walks", [[gives("unitree_go/msg/MotorCmd", "motor_cmd")], [gives("dog_msgs/msg/MotorCommands", "motor_cmd")],
                                   *([gives("dog_msgs/msg/MotorCommands", "motor_cmd"), takes(f"dog_msgs/msg/{state}", "state")] for state in
                                     ("MotorStateArray", "MotorStateStamped", "ImuStamped", "ImuData", "MotorFeedback")),
                                   *([gives("rover_msgs/msg/MotorCmd", "motor_cmd"), takes(state, "state")] for state in
                                     (JOINTS, "sensor_msgs/msg/Imu", "dog_msgs/msg/LowState", "dog_msgs/msg/MotorStates", "dog_msgs/msg/IMU"))])
def test_a_program_that_walks_is_no_driver(walks):
    """It takes the same speed and sends the same kind of message to the motors of its legs."""
    assert found_with_open({"policy": [takes(TWIST, "cmd_vel"), *walks]}, {}) == set()


def test_a_driver_with_a_command_for_its_wheels_may_read_their_state():
    listed = [takes(TWIST, "cmd_vel"), gives("osr_interfaces/msg/CommandDrive", "/cmd_drive"), takes(JOINTS, "/drive_state")]
    assert found_with_open({"rover": listed}, {}) == {COMMAND}


@pytest.mark.parametrize("more, why", [
    ([gives("rover_msgs/msg/MotorsState", "motors_command")], "the message is no command"),
    ([gives("rover_msgs/msg/MotorsCommand", "motors_state")], "the topic is no command"),
    ([gives("rover_msgs/msg/BrushMotorCommand", "brush_motor_command")], "the motor of a brush"),
    ([gives("rover_msgs/msg/MotorsCommand", "gripper/motors/state")], "another part"),
    ([gives("rover_msgs/msg/MotorCommand", "gimbal/motor_cmd")], "another part as well"),
    ([gives("rover_msgs/msg/DriveCommand", "winch/drive_cmd")], "the drive of a winch"),
    ([gives("platform_msgs/msg/Lights", "platform/mcu/_cmd_lights")], "the lights show where the robot goes"),
    ([gives("std_msgs/msg/String", "motors_command")], "a logger writes the command down as text"),
    ([takes("rover_msgs/msg/MotorsCommand", "motors_command")], "a recorder takes both"),
    ([gives("rover_msgs/msg/MotorsCommand", "motors_command"), gives(TWIST, "cmd_vel_safe")], "it sends the speed on"),
    ([gives("rover_msgs/msg/MotorsCommand", "motors_command"), gives("rosgraph_msgs/msg/Clock", "clock")], "a simulator"),
], ids=lambda one: one if isinstance(one, str) else "")
def test_another_message_makes_no_driver(more, why):
    assert COMMAND not in found_with_open({"own": [takes(TWIST, "cmd_vel"), *more]}, {}), why


def test_the_motors_of_another_program_say_nothing():
    motors = [gives("rover_msgs/msg/MotorsCommand", "motors_command")]
    assert found_with_open({"logger": [takes(TWIST, "cmd_vel")], "parser": motors}, {}) == set()


# A program that takes the speed and shows nothing else. The driver of a Waveshare rover is such a one: it writes to a port
# that stands fixed in its code. A recorder has the very same facts, so neither is a base, whatever wheels the model shows.

TURNING = [{"kind": "joint", "value": f"{side}_wheel_joint", "joint_type": "continuous", "parent": "base_link", "child": f"{side}_wheel",
            "package": "description"} for side in ("left", "right")]
SPEED = takes(TWIST, "cmd_vel")


@pytest.mark.parametrize("more, depends, why", [
    ([takes(JOINTS, "joint_states"), takes("std_msgs/msg/Float32MultiArray", "led_ctrl")], (), "the driver of the rover, or a recorder"),
    ([takes(ODOMETRY, "odom")], (), "a logger"),
    ([takes(ODOMETRY, "odom"), gives(ODOMETRY, "odom/filtered")], (), "a filter"),
    ([takes(TWIST, "cmd_vel_nav"), gives(TWIST, "cmd_vel_out")], (), "a multiplexer"),
    ([nameless(gives(TWIST, "out"))], (), "a multiplexer whose output has an open name"),
    ([gives(ODOMETRY, "odom"), BUMPER], ("gz-transport13",), "a bridge to a simulator"),
    ([gives(ODOMETRY, "odom"), BUMPER, gives("rosgraph_msgs/msg/Clock", "clock")], (), "a simulator"),
    ([takes("sensor_msgs/msg/Joy", "joy"), gives(TWIST, "cmd_vel")], (), "a program for a joystick"),
    ([gives("platform_msgs/msg/Lights", "platform/mcu/_cmd_lights")], (), "the lights, as at a Clearpath base"),
], ids=lambda one: one if isinstance(one, str) else "")
def test_the_only_program_that_takes_the_speed_is_no_driver_for_that(more, depends, why):
    open_ones = {"own": [one for one in more if "why" in one]}
    sure = {"own": [SPEED, *(one for one in more if "why" not in one)], "model": TURNING}
    assert COMMAND not in found_with_open(sure, open_ones, depends), why


def test_of_two_programs_that_take_the_speed_only_the_one_with_a_sign_counts():
    both = {"driver": [SPEED], "recorder": [SPEED, takes(JOINTS, "joint_states")], "model": TURNING}
    assert found_with_open(both, {}) == set()
    assert found_with_open(both | {"driver": [SPEED, has("port_name")]}, {"driver": [OPEN_ODOMETRY]}, ["ugv_sdk"]) == {COMMAND}


# Programs that take the speed and drive no wheels. Each shows a part of what a driver shows.

IMU = gives("sensor_msgs/msg/Imu", "imu/data")
ENCODER = WHEELS | {"name": "encoder_resolution", "value": 4096}
SEPARATION = WHEELS | {"name": "wheel_separation", "value": 0.3}


@pytest.mark.parametrize("name", ["predicted_odom", "odom_prediction", "fake_odom", "predicted/odom", "odometry_predicted"])
@pytest.mark.parametrize("more", [(), (SEPARATION,), (SEPARATION, PORT), (BUMPER,)], ids=["plain", "wheels", "wheels and port", "bumper"])
def test_a_program_that_works_out_where_the_robot_will_be_is_no_driver(name, more):
    assert found(takes(TWIST, "cmd_vel"), gives(ODOMETRY, name), *more) == set()


@pytest.mark.parametrize("name", ["odom", "/robot/odom", "wheel_odom", "odometry", "odom_raw", "base/odometry", "wheel/odometry", "chassis_odom"])
def test_the_odometry_of_a_driver_has_one_of_these_names(name):
    assert {one[0] for one in found(takes(TWIST, "cmd_vel"), gives(ODOMETRY, name), SEPARATION)} == {"base.velocity_command", "base.odometry"}


@pytest.mark.parametrize("more, why", [
    ([gives(ODOMETRY, "odom")], "a program that works out the way from the speed"),
    ([gives(ODOMETRY, "odom"), PORT], "a drone, a boat or a robot with legs on a wire"),
    ([gives(ODOMETRY, "odom"), PORT, IMU, gives(JOINTS, "joint_states")], "a robot with legs that tells its joints"),
    ([ENCODER], "a gimbal with an encoder"),
    ([ENCODER, PORT], "a gimbal on a port"),
    ([ENCODER, PORT, gives(JOINTS, "joint_states")], "a gimbal that tells its joints"),
    ([ENCODER, PORT, gives(JOINTS, "joint_states"), IMU], "a gimbal with an IMU"),
], ids=lambda one: one if isinstance(one, str) else "")
def test_a_speed_without_a_sign_of_wheels_is_none_of_a_wheeled_base(more, why):
    assert not {one for one in found(takes(TWIST, "cmd_vel"), *more) if one[0] == "base.velocity_command"}, why


@pytest.mark.parametrize("message_type", [TWIST, STAMPED])
@pytest.mark.parametrize("sent", ["vel_raw", "twist_raw", "base/state/vel", "estimated_speed", "measured_vel", "current_vel"])
def test_a_program_that_passes_the_speed_on_is_no_driver_for_its_wheels_and_its_port(sent, message_type):
    """A driver also tells what it measured itself: where it is, how its wheels stand or how it turns."""
    assert found(takes(TWIST, "cmd_vel"), gives(message_type, sent), SEPARATION, PORT) == set()


@pytest.mark.parametrize("message_type", [TWIST, STAMPED])
@pytest.mark.parametrize("measured", ["measured_vel", "actual_vel", "odom/twist", "wheel_feedback"])
def test_a_driver_without_a_port_may_tell_the_speed_that_it_measured(measured, message_type):
    assert ("base.velocity_command", TWIST, "cmd_vel") in found(takes(TWIST, "cmd_vel"), gives(message_type, measured), SEPARATION, gives(ODOMETRY, "odom"))


@pytest.mark.parametrize("sent", ["vel_raw", "base/state/vel", "estimated_speed", "current_vel", "vel_out", "cmd_vel_measured"])
def test_without_a_port_an_unsure_name_may_be_the_speed_passed_on(sent):
    listed = takes(TWIST, "cmd_vel"), gives(TWIST, sent), SEPARATION, gives(ODOMETRY, "odom")
    assert not {one for one in found(*listed) if one[0] == "base.velocity_command"}


def test_a_driver_with_wheels_may_keep_the_name_of_its_odometry_open():
    assert found_with_open({"own": [takes(TWIST, "cmd_vel"), SEPARATION]}, {"own": [OPEN_ODOMETRY]}) == {COMMAND}
