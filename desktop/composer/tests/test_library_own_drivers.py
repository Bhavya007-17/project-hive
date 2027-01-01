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


WHEELS = {"kind": "parameter", "name": "wheel_diameter", "value": 0.05, "node": "base", "package": "base"}


def found(*listed, depends=()):
    """Every role with the types and names of the topics that fill it."""
    made = [{"id": f"x{at}.{one['kind']}", "status": "confirmed", "sources": [SOURCE]} | one for at, one in enumerate(listed)]
    package = {"name": "base", "depends": [{"name": one, "tag": "depend"} for one in depends], "programs": []}
    facts = {"facts": made, "packages": [package], "launch_nodes": []}
    topics = {one["id"]: one for one in made}
    return {(brick["role"], topics[hit.interface[0]]["message_type"], topics[hit.interface[0]]["value"])
            for brick in BRICKS for hit in recognize.run_brick(brick, facts)}


@pytest.mark.parametrize("more", [WHEELS, gives(ODOMETRY, "odom"), gives(JOINTS, "wheel_states")])
@pytest.mark.parametrize("name", ["cmd_vel", "commands/velocity", "/base/commands/velocity"])
@pytest.mark.parametrize("message_type", [TWIST, STAMPED])
def test_an_own_driver_is_found_with_the_type_that_it_takes(message_type, name, more):
    commands = {one for one in found(takes(message_type, name), more) if one[0] == "base.velocity_command"}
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


@pytest.mark.parametrize("more", [WHEELS, gives(ODOMETRY, "odom"), gives(JOINTS, "wheel_states")])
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
    assert not {one for one in found(taken, sent, more) if one[0] == "base.velocity_command"}


@pytest.mark.parametrize("library_of_gazebo", ["gz-transport13", "gz_transport_vendor", "ignition-transport11", "gz-msgs10"])
@pytest.mark.parametrize("command", [takes(STAMPED, "cmd_vel"), takes(TWIST, "commands/velocity"), takes(TWIST, "cmd_vel")])
def test_a_bridge_to_a_simulator_is_no_driver(command, library_of_gazebo):
    both = [command, gives(ODOMETRY, "odom")]
    assert found(*both, depends=["rclcpp", library_of_gazebo]) == set()
    assert found(*both, depends=["rclcpp", "ros_gz_sim"]) != set(), "a driver whose package can also start Gazebo"


@pytest.mark.parametrize(
    "command", [takes(TWIST, "commands/velocity_limit"), takes(TWIST, "subcommands/velocity"), takes(STAMPED, "twist"),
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
