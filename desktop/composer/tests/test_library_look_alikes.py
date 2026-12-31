"""The committed bricks on made-up look-alikes: what resembles an ability and is none stays silent."""

import pytest

from hive_composer import library
from hive_composer.library import recognize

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
