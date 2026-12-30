"""Joint angles of the rover's arm for a place of its grip point. Meters and radians, places in base_link."""

import math
import xml.etree.ElementTree as ET
from dataclasses import dataclass

ARM = ("joint_1", "joint_2", "joint_3", "joint_4", "joint_5")
FARTHEST_M = 0.42  # arm.reach in contracts/package/examples/package--rover-01.json, here from the joint_1 axis


class OutOfReach(ValueError):
    pass


@dataclass(frozen=True)
class Arm:
    x_m: float  # joint_1 axis in base_link
    y_m: float
    shoulder_ahead_m: float  # joint_2 ahead of the joint_1 axis
    shoulder_z_m: float
    upper_arm_m: float
    forearm_m: float  # joint_3 straight to joint_4
    forearm_rise_rad: float  # so far this line points up when the forearm is level
    hand_m: float  # joint_4 to the grip point
    limits_rad: dict

    @classmethod
    def from_urdf(cls, text):
        """Takes the sizes from the robot's description, so that they stand in one place only."""
        joints = {joint.get("name"): joint for joint in ET.fromstring(text).findall("joint")}
        missing = [name for name in ("arm_base_joint", *ARM, "grip_point_joint") if name not in joints]
        if missing:
            raise ValueError(f"the robot description has no {missing[0]}")

        def origin(name):
            return [float(part) for part in joints[name].find("origin").get("xyz").split()]

        def limits(name):
            limit = joints[name].find("limit")
            return float(limit.get("lower")), float(limit.get("upper"))

        base, one, two, three, four, five, grip = (origin(n) for n in ("arm_base_joint", *ARM, "grip_point_joint"))
        return cls(
            x_m=base[0] + one[0],
            y_m=base[1] + one[1],
            shoulder_ahead_m=two[0],
            shoulder_z_m=base[2] + one[2] + two[2],
            upper_arm_m=three[2],
            forearm_m=math.hypot(four[0], four[2]),
            forearm_rise_rad=math.atan2(four[2], four[0]),
            hand_m=five[0] + grip[0],
            limits_rad={name: limits(name) for name in ARM},
        )

    def joints_at(self, reach_m, z_m, joint_1_rad):
        """All five joints for level jaws with the grip point at this distance from the joint_1 axis and this height over
        the floor. The elbow points up."""
        if reach_m > FARTHEST_M:
            raise OutOfReach(f"reach {reach_m:.3f} m is more than the {FARTHEST_M} m that arm.reach allows")
        ahead = reach_m - self.hand_m - self.shoulder_ahead_m
        up = z_m - self.shoulder_z_m
        far = math.hypot(ahead, up)
        bend = (self.upper_arm_m**2 + self.forearm_m**2 - far**2) / (2 * self.upper_arm_m * self.forearm_m)
        if not -1 <= bend <= 1:
            raise OutOfReach(f"the arm is too short or too long for reach {reach_m:.3f} m at height {z_m:.3f} m")
        at_shoulder = math.acos((self.upper_arm_m**2 + far**2 - self.forearm_m**2) / (2 * self.upper_arm_m * far))
        lift = math.atan2(up, ahead) + at_shoulder  # of the upper arm, 0 is level
        forearm = lift - math.pi + math.acos(bend) - self.forearm_rise_rad  # the same for the forearm
        joint_2 = math.remainder(lift - math.pi / 2, math.tau)
        joints = {
            "joint_1": joint_1_rad,
            "joint_2": joint_2,
            "joint_3": math.remainder(forearm - joint_2, math.tau),
            "joint_4": math.remainder(forearm, math.tau),  # turns the gripper back to level
            "joint_5": 0.0,
        }
        for name, value in joints.items():
            low, high = self.limits_rad[name]
            if not low <= value <= high:
                raise OutOfReach(
                    f"reach {reach_m:.3f} m at height {z_m:.3f} m needs {name} at {value:.3f} rad, "
                    f"allowed are {low:.3f} to {high:.3f}"
                )
        return joints

    def joints_over(self, x_m, y_m, z_m):
        """Level jaws around this place. They point straight away from the joint_1 axis."""
        reach_m, bearing_rad = self.polar(x_m, y_m)
        return self.joints_at(reach_m, z_m, -bearing_rad)  # joint_1 plus turns right

    def polar(self, x_m, y_m):
        """Distance from the joint_1 axis and the direction toward a place, plus is left."""
        return math.hypot(x_m - self.x_m, y_m - self.y_m), math.atan2(y_m - self.y_m, x_m - self.x_m)
