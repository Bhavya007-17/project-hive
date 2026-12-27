"""Joint angles of the rover's arm for a place of the gripper. Meters and radians, places in base_link."""

import math
import xml.etree.ElementTree as ET
from dataclasses import dataclass

ELBOW_MIN_RAD = math.radians(97)  # the crank and its rod are only checked between these two, docs/notes/rover.md
ELBOW_MAX_RAD = math.radians(150)
NEEDED_JOINTS = ("arm_base_joint", "joint_1", "joint_2", "joint_3", "joint_4", "elbow_level_joint", "wrist_level_joint")


class OutOfReach(ValueError):
    pass


def elbow_rad(joints):
    """Angle between upper arm and forearm. joint_3 counts against the floor, so no limit of a single joint holds it."""
    return math.pi / 2 + joints["joint_2"] - joints["joint_3"]


def check_elbow(path):
    """Refuses a path, a list of joint angles, on which the elbow leaves its range. The joints run straight from one
    place to the next, so the ends of each step are its extremes."""
    for step, joints in enumerate(path):
        if not ELBOW_MIN_RAD <= elbow_rad(joints) <= ELBOW_MAX_RAD:
            raise OutOfReach(
                f"step {step} of {len(path)} bends the elbow to {math.degrees(elbow_rad(joints)):.1f} degrees, "
                f"allowed are {math.degrees(ELBOW_MIN_RAD):.0f} to {math.degrees(ELBOW_MAX_RAD):.0f}"
            )


@dataclass(frozen=True)
class Arm:
    x_m: float  # joint_1 axis in base_link
    y_m: float
    shoulder_ahead_m: float
    shoulder_z_m: float
    upper_arm_m: float
    forearm_m: float
    limits_rad: dict

    @classmethod
    def from_urdf(cls, text):
        """Takes the sizes from the robot's description, so that they stand in one place only."""
        joints = {joint.get("name"): joint for joint in ET.fromstring(text).findall("joint")}
        missing = [name for name in NEEDED_JOINTS if name not in joints]
        if missing:
            raise ValueError(f"the robot description has no {missing[0]}")

        def origin(name):
            at = joints[name].find("origin")
            return [float(part) for part in at.get("xyz", "0 0 0").split()] if at is not None else [0.0, 0.0, 0.0]

        def limits(name):
            limit = joints[name].find("limit")
            return float(limit.get("lower")), float(limit.get("upper"))

        x, y, plate_z = origin("arm_base_joint")
        ahead, _, up = origin("joint_2")
        return cls(
            x_m=x,
            y_m=y,
            shoulder_ahead_m=ahead,
            shoulder_z_m=plate_z + up,
            upper_arm_m=origin("elbow_level_joint")[2],
            forearm_m=origin("wrist_level_joint")[0],
            limits_rad={name: limits(name) for name in ("joint_1", "joint_2", "joint_3", "joint_4")},
        )

    def joints_at(self, reach_m, flange_z_m, joint_1_rad, joint_4_rad=0.0):
        """All four joints for a wrist flange at this distance from the joint_1 axis and this height over the floor."""
        ahead = reach_m - self.shoulder_ahead_m
        up = flange_z_m - self.shoulder_z_m
        far = math.hypot(ahead, up)
        bend = (self.upper_arm_m**2 + self.forearm_m**2 - far**2) / (2 * self.upper_arm_m * self.forearm_m)
        elbow = math.acos(max(-1.0, min(1.0, bend)))
        if not ELBOW_MIN_RAD <= elbow <= ELBOW_MAX_RAD:
            raise OutOfReach(
                f"reach {reach_m:.3f} m at height {flange_z_m:.3f} m needs an elbow of {math.degrees(elbow):.0f} degrees, "
                f"allowed are {math.degrees(ELBOW_MIN_RAD):.0f} to {math.degrees(ELBOW_MAX_RAD):.0f}"
            )
        at_shoulder = math.asin(self.forearm_m * math.sin(elbow) / far)
        joint_2 = math.pi / 2 - math.atan2(up, ahead) - at_shoulder
        joints = {
            "joint_1": joint_1_rad,
            "joint_2": joint_2,
            "joint_3": math.pi / 2 + joint_2 - elbow,
            "joint_4": joint_4_rad,
        }
        for name, value in joints.items():
            low, high = self.limits_rad[name]
            if not low <= value <= high:
                raise OutOfReach(f"{name} would have to go to {value:.3f} rad, allowed are {low:.3f} to {high:.3f}")
        return joints

    def joints_over(self, x_m, y_m, flange_z_m, yaw_rad):
        """The gripper over this place, its jaws at two sides of a square box that stands with this yaw."""
        reach, joint_1 = self.polar(x_m, y_m)
        quarter = math.pi / 2
        joint_4 = (yaw_rad - joint_1 + quarter / 2) % quarter - quarter / 2  # a square box looks the same every 90 degrees
        return self.joints_at(reach, flange_z_m, joint_1, joint_4)

    def polar(self, x_m, y_m):
        """Distance from the joint_1 axis and the joint_1 angle toward a place."""
        return math.hypot(x_m - self.x_m, y_m - self.y_m), math.atan2(y_m - self.y_m, x_m - self.x_m)

    def flange(self, joints):
        """Distance from the joint_1 axis and height of the wrist flange."""
        two, three = joints["joint_2"], joints["joint_3"]
        reach = self.shoulder_ahead_m + self.upper_arm_m * math.sin(two) + self.forearm_m * math.cos(three)
        return reach, self.shoulder_z_m + self.upper_arm_m * math.cos(two) - self.forearm_m * math.sin(three)
