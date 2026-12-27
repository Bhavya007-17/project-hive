"""Reads where the drone really is, straight from Gazebo. Only the checks use this, never a flight."""

import math
import threading

from gz.msgs10.pose_v_pb2 import Pose_V
from gz.transport13 import Node

from hive_sim_drone.drone import NAME


class Truth:
    def __init__(self, world="hive_arena"):
        self.track = []  # (time, x, y, z, tilt)
        self.arrived = threading.Event()
        self.node = Node()
        if not self.node.subscribe(Pose_V, f"/world/{world}/dynamic_pose/info", self._read):
            raise RuntimeError("Gazebo's places cannot be read")
        if not self.arrived.wait(20):
            raise RuntimeError(f"Gazebo does not tell where {NAME} is")

    def _read(self, message):
        for pose in message.pose:
            if pose.name == NAME:
                stamp, p, q = message.header.stamp, pose.position, pose.orientation
                tilt = math.acos(max(-1.0, min(1.0, 1 - 2 * (q.x**2 + q.y**2))))
                self.track.append((stamp.sec + stamp.nsec / 1e9, p.x, p.y, p.z, tilt))
                self.arrived.set()

    def between(self, begin_s, end_s):
        return [row for row in self.track if begin_s <= row[0] <= end_s]

    def now(self):
        return self.track[-1]
