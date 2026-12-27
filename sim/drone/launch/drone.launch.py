"""Puts the drone into a running Gazebo world and starts PX4 and the drone's bridges."""

import tempfile
from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from hive_sim_arena.rooms import DRONE_START, WORLD
from hive_sim_drone import px4
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess, IncludeLaunchDescription, OpaqueFunction
from launch.actions import RegisterEventHandler, Shutdown
from launch.event_handlers import OnProcessExit
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node

NAME = "drone_01"
HEIGHT_ON_GROUND_M = 0.134  # base_link above the floor when the drone stands on its feet
FRONT, DOWN = f"/{NAME}/front", f"/{NAME}/down"


def start_px4(folder, on_exit):
    share = Path(get_package_share_directory("hive_sim_drone"))
    settings = px4.read_settings([share / "config" / "px4_simulation.yaml", share / "config" / "px4_flight.yaml"])
    build = px4.build_folder(folder)
    return ExecuteProcess(
        name="px4",
        cmd=[str(build / "bin" / "px4"), "-d", str(build / "etc")],
        # PX4 keeps changed settings in its folder. A new folder for each start means that only our files count
        cwd=tempfile.mkdtemp(prefix="hive_px4_"),
        additional_env=px4.environment(WORLD, NAME, settings),
        output="screen",
        on_exit=on_exit,
    )


def parts(context):
    domain = LaunchConfiguration("domain").perform(context)

    def node(package, executable, name, **more):
        more["parameters"] = [{"use_sim_time": True, **more.pop("parameters", {})}]
        return Node(package=package, executable=executable, name=name, additional_env={"ROS_DOMAIN_ID": domain}, **more)

    description = Path(get_package_share_directory("drone_description")) / "launch" / "description.launch.py"
    x, y, yaw = DRONE_START
    spawn = node(
        "ros_gz_sim",
        "create",
        "spawn_drone",
        output="screen",
        arguments=["-world", WORLD, "-name", NAME, "-topic", f"/{NAME}/robot_description"]
        + ["-x", str(x), "-y", str(y), "-z", str(HEIGHT_ON_GROUND_M + 0.01), "-Y", str(yaw)],
    )
    stop = Shutdown(reason="PX4 has ended")
    flight_controller = start_px4(LaunchConfiguration("px4").perform(context), stop)

    def after_spawn(event, _):
        return flight_controller if event.returncode == 0 else Shutdown(reason="the drone did not get into the world")

    return [
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(str(description)), launch_arguments={"sim": "true", "domain": domain}.items()
        ),
        spawn,
        RegisterEventHandler(OnProcessExit(target_action=spawn, on_exit=after_spawn)),
        node(
            "ros_gz_bridge",
            "parameter_bridge",
            "drone_bridge",
            arguments=[
                "/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock",
                f"{FRONT}/color/camera_info@sensor_msgs/msg/CameraInfo[gz.msgs.CameraInfo",
                f"{DOWN}/camera_info@sensor_msgs/msg/CameraInfo[gz.msgs.CameraInfo",
                f"{FRONT}/depth/image_rect_raw@sensor_msgs/msg/Image[gz.msgs.Image",
            ],
            remappings=[(f"{FRONT}/depth/image_rect_raw", f"{FRONT}/depth/meters")],
        ),
        node(
            "ros_gz_image",
            "image_bridge",
            "drone_pictures",
            arguments=[f"{FRONT}/color/image_raw", f"{DOWN}/image_raw"],
            parameters={"qos": "sensor_data"},
        ),
        # Gazebo gives the distance in meters. The RealSense gives whole millimeters, and so does our list of topics
        node(
            "depth_image_proc",
            "convert_metric_node",
            "drone_depth",
            remappings=[("image_raw", f"{FRONT}/depth/meters"), ("image", f"{FRONT}/depth/image_rect_raw")],
        ),
    ]


def generate_launch_description():
    return LaunchDescription(
        [
            DeclareLaunchArgument("domain", default_value="13", description="ROS domain of the drone"),
            DeclareLaunchArgument("px4", default_value=px4.default_folder(), description="folder of the built PX4"),
            OpaqueFunction(function=parts),
        ]
    )
