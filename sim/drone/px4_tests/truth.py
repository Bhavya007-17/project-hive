"""Where the drone really is in Gazebo, and how its down camera is turned. Only the tests use this, never a flight script."""

import json
import math
import threading

from hive_sim_arena.true_places import TruePlaces, read

from hive_sim_drone.drone import NAME

CAMERA_PLATE = "gimbal_pitch_link"


class Truth(TruePlaces):
    """with Truth() as truth: keeps all places of the drone, as the scorer takes them."""

    def __init__(self):
        super().__init__()
        self.track = []  # (time on Gazebo's clock, {name: Place})
        self.plate = []  # (time, turn of the camera's plate on the body as a quaternion, its tilt in the world)
        self.arrived = threading.Event()

    def __enter__(self):
        super().__enter__()
        if not self.arrived.wait(20):
            self.__exit__()
            raise RuntimeError(f"Gazebo does not tell where {NAME} is")
        return self

    def _read(self):
        """Reads as TruePlaces does, and the plate too: a Place of a link says nothing about its tilt in the world."""
        for line in self.reader.stdout:
            message = json.loads(line)
            self.at_s, self.places = read(message)
            turns = {pose["name"]: quaternion(pose.get("orientation", {})) for pose in message.get("pose", [])}
            if NAME in turns:
                self.track.append((self.at_s, {NAME: self.places[NAME]}))
                on_body = turns[CAMERA_PLATE]
                _, x, y, _ = product(turns[NAME], on_body)
                self.plate.append((self.at_s, on_body, math.acos(max(-1.0, 1 - 2 * (x * x + y * y)))))
                self.arrived.set()

    def drone(self):
        """All (time, place) of the drone so far."""
        return [(when, places[NAME]) for when, places in self.track]


def quaternion(turn):
    """w, x, y, z of a message of Gazebo in JSON, which leaves out zeros, or of a ROS message."""
    return tuple(turn.get(axis, 0.0) if isinstance(turn, dict) else getattr(turn, axis) for axis in "wxyz")


def product(p, q):
    """The turn q on top of the turn p."""
    (a, b, c, d), (w, x, y, z) = p, q
    return (
        a * w - b * x - c * y - d * z,
        a * x + b * w + c * z - d * y,
        a * y - b * z + c * w + d * x,
        a * z + b * y - c * x + d * w,
    )


def told(checks):
    """The scorer's checks in one line."""
    return "; ".join(f"{check.text}{'' if check.ok else ' <- WRONG: ' + check.name}" for check in checks)
