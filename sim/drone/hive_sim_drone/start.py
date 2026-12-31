"""Launch parts of the simulated drone: the model in a running world and the bridges in place of the sensor drivers."""

from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from hive_sim_arena.rooms import DRONE_START, WORLD
from launch.actions import IncludeLaunchDescription, RegisterEventHandler, Shutdown
from launch.event_handlers import OnProcessExit
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import Node

from hive_sim_drone.drone import HEIGHT_ON_GROUND_M, NAME

FRONT, DOWN = f"/{NAME}/front", f"/{NAME}/down"
# Gazebo's own names. They exist in the simulation only
BODY_SENSOR = f"/world/{WORLD}/model/{NAME}/link/base_link/sensor/imu_sensor/imu"
GIMBAL = f"/model/{NAME}/gimbal"


def model_and_bridges(domain, then=None):
    """then: launch parts that start when the drone stands in the world."""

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

    def after_spawn(event, _):
        return then if event.returncode == 0 else Shutdown(reason="the drone did not get into the world")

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
                f"{BODY_SENSOR}@sensor_msgs/msg/Imu[gz.msgs.IMU",
                f"{GIMBAL}/roll@std_msgs/msg/Float64]gz.msgs.Double",
                f"{GIMBAL}/pitch@std_msgs/msg/Float64]gz.msgs.Double",
                f"/{NAME}/joint_states@sensor_msgs/msg/JointState[gz.msgs.Model",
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
        node(
            "hive_sim_drone",
            "gimbal",
            "gimbal",
            output="screen",
            remappings=[("body_sensor", BODY_SENSOR), ("roll", f"{GIMBAL}/roll"), ("pitch", f"{GIMBAL}/pitch")],
            on_exit=Shutdown(reason="the gimbal's program has ended"),
        ),
        # Gazebo gives the distance in meters. The RealSense gives whole millimeters, and so does our list of topics
        node(
            "depth_image_proc",
            "convert_metric_node",
            "drone_depth",
            remappings=[("image_raw", f"{FRONT}/depth/meters"), ("image", f"{FRONT}/depth/image_rect_raw")],
        ),
    ]
