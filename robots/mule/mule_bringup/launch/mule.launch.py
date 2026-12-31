"""The real mule, on its own computer:
    ros2 launch mule_bringup mule.launch.py
The simulated mule, in the room that already runs (hive_sim_arena, room.launch.py, ROS domain 11):
    ros2 launch mule_bringup mule.launch.py sim:=true controller_domain:=11"""

from pathlib import Path

import xacro
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, OpaqueFunction
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node

ROBOT = "mule_01"
CLOCK = "/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock"
# Gazebo's motion sensor gives the exact heading, and our programs never get the simulator's perfect positions. So the
# simulated position filter takes only the turning rate from it, which has noise. The real sensor's heading counts.
ONLY_TURNING_RATE = {"imu0_config": [value == 11 for value in range(15)]}
# Until every robot's description has arrived, the simulated world stands still. The usual waiting times are too short.
# But ROS can lose an answer, and only after the last of these times the spawner asks again. The longest answer took 5.4 s.
PATIENCE = ["--controller-manager-timeout", "90", "--switch-timeout", "25", "--service-call-timeout", "30"]


def start(context):
    def value(name):
        return LaunchConfiguration(name).perform(context)

    sim = {"true": True, "false": False}[value("sim")]
    domain = value("domain")
    controller_domain = value("controller_domain") or domain
    config = Path(get_package_share_directory("mule_bringup")) / "config"
    urdf = Path(get_package_share_directory("mule_description")) / "urdf" / "mule.urdf.xacro"
    controllers, driving = str(config / "controllers.yaml"), str(config / "driving.yaml")
    description = xacro.process_file(
        str(urdf), mappings={"name": ROBOT, "sim": value("sim"), "controllers": controllers}
    ).toxml()

    def program(package, executable, in_domain=domain, parameters=(), **more):
        return Node(
            package=package,
            executable=executable,
            namespace=ROBOT,
            additional_env={"ROS_DOMAIN_ID": in_domain},
            parameters=[*parameters, {"use_sim_time": sim}],
            output="screen",
            **more,
        )

    def spawner(name):
        arguments = [name, "-c", f"/{ROBOT}/controller_manager", *PATIENCE]
        return program("controller_manager", "spawner", controller_domain, name=f"start_{name}", arguments=arguments)

    frames = [("/tf", "tf"), ("/tf_static", "tf_static")]
    # The simulated wheel board stands between the obstacle stop and the wheels. The real one is behind the wheel controller.
    to_board = [("diff_drive_controller/cmd_vel", "cmd_vel_checked")] if sim else []
    programs = [
        program(
            "robot_state_publisher",
            "robot_state_publisher",
            parameters=[{"robot_description": description, "frame_prefix": f"{ROBOT}/", "publish_frequency": 60.0}],
            remappings=frames,
        ),
        program(
            "twist_mux",
            "twist_mux",
            name="twist_mux",
            parameters=[driving],
            remappings=[("cmd_vel_out", "cmd_vel_mux")],
        ),
        program(
            "nav2_collision_monitor",
            "collision_monitor",
            name="collision_monitor",
            parameters=[driving],
            remappings=[*frames, *to_board],
        ),
        program("nav2_lifecycle_manager", "lifecycle_manager", name="collision_monitor_starter", parameters=[driving]),
        program(
            "robot_localization",
            "ekf_node",
            name="position_filter",
            parameters=[driving, *([ONLY_TURNING_RATE] if sim else [])],
            remappings=frames,
        ),
        program(
            "laser_filters",
            "scan_to_scan_filter_chain",
            name="scan_filter",
            parameters=[driving],
            remappings=[*frames, ("scan", "scan_raw"), ("scan_filtered", "scan")],
        ),
        spawner("joint_state_broadcaster"),
        spawner("diff_drive_controller"),
    ]
    if not sim:
        # The micro-ROS agent runs as a service of its own. Port and speed of the LiDAR depend on its model.
        return [
            *programs,
            program(
                "controller_manager",
                "ros2_control_node",
                parameters=[controllers],
                remappings=[("~/robot_description", "robot_description"), ("imu_sensor_broadcaster/imu", "imu/data")],
            ),
            spawner("imu_sensor_broadcaster"),
            program(
                "rplidar_ros",
                "rplidar_node",
                parameters=[{"serial_port": "/dev/lidar", "frame_id": f"{ROBOT}/laser", "scan_frequency": 10.0}],
                remappings=[("scan", "scan_raw")],
            ),
        ]

    sensors = {"config_file": str(config / "bridge.yaml")}
    place = ["-x", value("x"), "-y", value("y"), "-Y", value("yaw")]
    programs += [
        program("hive_sim_arena", "wheel_board", name="wheel_board"),
        program("ros_gz_bridge", "parameter_bridge", name="gazebo_bridge", parameters=[sensors]),
        program("ros_gz_sim", "create", arguments=["-topic", f"/{ROBOT}/robot_description", "-name", ROBOT, *place]),
    ]
    if controller_domain != domain:
        # In the domain of the Gazebo server the clock is there already, and two are one too many. A program of its own,
        # because the bridge does not read its file when it also gets a topic as an argument.
        programs.append(program("ros_gz_bridge", "parameter_bridge", name="clock_bridge", arguments=[CLOCK]))
        for file, source, target in (("to_mule", controller_domain, domain), ("from_mule", domain, controller_domain)):
            arguments = ["--from", source, "--to", target, str(config / f"{file}.yaml")]
            programs.append(Node(package="domain_bridge", executable="domain_bridge", name=file, arguments=arguments))
    return programs


def generate_launch_description():
    arguments = {
        "sim": ("false", "true: simulated motors, and bridges in place of the sensor drivers"),
        "domain": ("12", "ROS domain of the mule's programs"),
        "controller_domain": ("", "simulation: ROS domain of the Gazebo server. Empty: the same as domain"),
        "x": ("0.0", "simulation: start place in the world, meters"),
        "y": ("-0.5", "simulation: start place in the world, meters"),
        "yaw": ("0.0", "simulation: start direction, radians"),
    }
    return LaunchDescription(
        [
            *(DeclareLaunchArgument(name, default_value=v, description=d) for name, (v, d) in arguments.items()),
            OpaqueFunction(function=start),
        ]
    )
