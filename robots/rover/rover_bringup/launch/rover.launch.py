"""All programs of the rover. sim:=true swaps the motor plug-ins for simulated ones and the sensor drivers for bridges."""

from pathlib import Path

import xacro
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, LogInfo, OpaqueFunction
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node

NAME = "rover_01"
CONTROLLERS = ["joint_state_broadcaster", "diff_drive_controller", "arm_controller", "gripper_controller"]
TF = [("/tf", "tf"), ("/tf_static", "tf_static")]
# ROS can lose an answer, and only after the last of these times the spawner asks again. The longest answer took 5.4 s.
WAIT = ["--controller-manager-timeout", "90", "--switch-timeout", "25", "--service-call-timeout", "30"]


def start(context):
    def value(name):
        return LaunchConfiguration(name).perform(context)

    sim = {"true": True, "false": False}[value("sim").lower()]
    config = Path(get_package_share_directory("rover_bringup")) / "config"
    controllers, driving = str(config / "controllers.yaml"), str(config / "driving.yaml")
    model = Path(get_package_share_directory("rover_description")) / "urdf" / "rover.urdf.xacro"
    arm = {name: value(name) for name in ("arm_port", "arm_calibration", "arm_bridge")}
    urdf = xacro.process_file(
        str(model), mappings={"sim": str(sim).lower(), "namespace": NAME, "controllers_file": controllers, **arm}
    ).toxml()

    def node(package, executable, *, parameters=(), **options):
        return Node(
            package=package,
            executable=executable,
            namespace=NAME,
            additional_env={"ROS_DOMAIN_ID": value("domain")},
            parameters=[*parameters, {"use_sim_time": sim}],
            **options,
        )

    # The simulated wheel board stands between the obstacle stop and the wheels. The real one is behind the wheel controller.
    to_board = [("diff_drive_controller/cmd_vel", "cmd_vel_checked")] if sim else []
    programs = [
        node(
            "robot_state_publisher",
            "robot_state_publisher",
            parameters=[{"robot_description": urdf, "publish_frequency": 60.0, "frame_prefix": f"{NAME}/"}],
            remappings=TF,
        ),
        node(
            "twist_mux",
            "twist_mux",
            name="twist_mux",
            parameters=[driving],
            remappings=[("cmd_vel_out", "cmd_vel_mux")],
        ),
        node(
            "pcl_ros",
            "filter_crop_box_node",
            name="cloud_filter",
            parameters=[driving],
            remappings=[*TF, ("input", "unilidar/cloud"), ("output", "unilidar/cloud_filtered")],
        ),
        node(
            "nav2_collision_monitor",
            "collision_monitor",
            name="collision_monitor",
            parameters=[driving],
            remappings=[*TF, *to_board],
        ),
        node("nav2_lifecycle_manager", "lifecycle_manager", name="collision_monitor_starter", parameters=[driving]),
        node("robot_localization", "ekf_node", name="position_filter", parameters=[driving], remappings=TF),
        node(
            "controller_manager",
            "spawner",
            arguments=[*CONTROLLERS, *([] if sim else ["imu_sensor_broadcaster"]), "-c", f"/{NAME}/controller_manager", *WAIT],
        ),
    ]
    if sim:
        place = [part for axis, key in (("-x", "x"), ("-y", "y"), ("-Y", "yaw")) for part in (axis, value(key))]
        programs += [
            node("hive_sim_arena", "wheel_board", name="wheel_board", output="screen"),
            node("ros_gz_sim", "create", arguments=["-topic", f"/{NAME}/robot_description", "-name", NAME, *place]),
            node("ros_gz_bridge", "parameter_bridge", name="bridge", parameters=[{"config_file": str(config / "bridge.yaml")}]),
            node("rover_bringup", "gray_picture"),
        ]
    else:
        programs += [
            node(
                "controller_manager",
                "ros2_control_node",
                parameters=[controllers],
                remappings=[("~/robot_description", "robot_description"), ("imu_sensor_broadcaster/imu", "imu/data")],
            ),
            LogInfo(msg="This file does not start the LiDAR and the wrist camera of the real rover yet. "
                    "Without the LiDAR's points the obstacle stop lets no motion command through."),
        ]
    return programs


def generate_launch_description():
    arguments = {
        "sim": ("false", "true: simulated motors and bridges. false: the real rover"),
        "domain": ("11", "ROS domain of the rover's programs, in the simulation also the one of the Gazebo server"),
        "x": ("0.0", "start place in the simulation, meters"),
        "y": ("0.5", "start place in the simulation, meters"),
        "yaw": ("0.0", "start direction in the simulation, radians"),
        "arm_port": ("", "real rover only: serial port of the arm. Its driver does not start without these three"),
        "arm_calibration": ("", "real rover only: digest of the arm's calibration"),
        "arm_bridge": ("", "real rover only: path of the servo_bridge.cjs of the arm's maker"),
    }
    return LaunchDescription(
        [DeclareLaunchArgument(name, default_value=default, description=text) for name, (default, text) in arguments.items()]
        + [OpaqueFunction(function=start)]
    )
