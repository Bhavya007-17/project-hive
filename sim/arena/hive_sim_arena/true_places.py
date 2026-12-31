"""Gazebo's true places. Only the tests, the scorer and the rover's grip helper read them, never a program of a robot."""

import json
import math
import os
import signal
import subprocess
import threading
from typing import NamedTuple

from hive_sim_arena.rooms import BOX_NAMES, WORLD


class Place(NamedTuple):
    """The middle of a box, the point on the floor under the middle of the mule, or the drone's base_link, in the world.

    The tilt is the angle between straight up and the thing's own up, 0 to pi. A box may lie on any of its sides, so
    there it is the angle to the nearest of its six sides, and its yaw is that of a side that points sideways.
    """

    x_m: float
    y_m: float
    z_m: float
    yaw_rad: float
    tilt_rad: float


class TruePlaces:
    """with TruePlaces() as truth: truth.of("mule_01"). Reads the Gazebo of the environment's GZ_PARTITION.

    on_places(at_s, places) is called in another thread for every message. at_s is simulation time."""

    def __init__(self, world=WORLD, env=None, on_places=None):
        self.topic = f"/world/{world}/dynamic_pose/info"
        self.env = os.environ | (env or {})
        self.on_places = on_places
        self.at_s = None
        self.places = {}
        self.in_use = False  # inside the with block

    def __enter__(self):
        self.reader = subprocess.Popen(
            ["gz", "topic", "--echo", "--json-output", "--topic", self.topic],
            env=self.env,
            stdout=subprocess.PIPE,
            text=True,
            start_new_session=True,
        )
        self.thread = threading.Thread(target=self._read, daemon=True)
        self.thread.start()
        self.in_use = True
        return self

    def __exit__(self, *_):
        self.in_use = False
        try:
            os.killpg(self.reader.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass  # it has ended by itself
        self.reader.wait(timeout=10)
        self.thread.join(timeout=10)

    def of(self, name):
        """The Place of a model, or None as long as it is not there. After the with block it is the last one.

        RuntimeError when no more places come although the with block still runs: then the last one is old."""
        if self.in_use and not self.thread.is_alive():
            raise RuntimeError(f"gz topic has ended, so there are no new true places. The last are from {self.at_s} s")
        return self.places.get(name)

    def _read(self):
        for line in self.reader.stdout:
            at_s, self.places = read(json.loads(line))
            self.at_s = at_s  # after the places: who reads at_s and then of() never gets a time newer than them
            if self.on_places:
                self.on_places(self.at_s, self.places)


def read(message):
    """(simulation time, {name: Place}). JSON leaves out zeros."""
    stamp = message["header"]["stamp"]
    places = {}
    for pose in message.get("pose", []):
        # models come before their links, and a link must not hide a model of the same name
        places.setdefault(pose["name"], place(pose))
    return int(stamp.get("sec", 0)) + stamp.get("nsec", 0) * 1e-9, places


def place(pose):
    x, y, z = (pose.get("position", {}).get(axis, 0.0) for axis in "xyz")
    turn = pose.get("orientation", {})
    qx, qy, qz, qw = (turn.get(axis, 0.0) for axis in "xyzw")
    ahead = (1 - 2 * (qy * qy + qz * qz), 2 * (qx * qy + qw * qz))  # its own x axis, seen from above
    left = (2 * (qx * qy - qw * qz), 1 - 2 * (qx * qx + qz * qz))  # its own y axis
    ups = (2 * (qx * qz - qw * qy), 2 * (qy * qz + qw * qx), 1 - 2 * (qx * qx + qy * qy))  # how far each axis points up
    up = ups[2]
    if pose["name"] in BOX_NAMES:
        up = max(map(abs, ups))
        if abs(ups[0]) == up:
            ahead = left
    return Place(x, y, z, math.atan2(ahead[1], ahead[0]), math.acos(max(-1.0, min(1.0, up))))
