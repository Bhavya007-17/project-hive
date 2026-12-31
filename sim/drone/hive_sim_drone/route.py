"""Where the drone should be at which time. Room frame: x forward, y left, z up. Meters, radians and seconds.

A yaw in the room is 0 along x and grows to the left.
"""

import math

from hive_sim_drone.drone import GOAL_SPEED_ACROSS_MPS, GOAL_SPEED_UP_DOWN_MPS, TURN_SPEED_RADPS


def travel_time_s(start, goal):
    """Shortest time for a straight line that keeps both speed limits."""
    across = math.dist(start[:2], goal[:2])
    return max(across / GOAL_SPEED_ACROSS_MPS, abs(goal[2] - start[2]) / GOAL_SPEED_UP_DOWN_MPS)


def place_at(start, goal, elapsed_s):
    """The place on the straight line after some seconds. Before the start and after the end it stands still."""
    total = travel_time_s(start, goal)
    part = 1.0 if total == 0 else min(max(elapsed_s / total, 0.0), 1.0)
    return tuple(a + (b - a) * part for a, b in zip(start, goal, strict=True))


def turn_time_s(start_rad, goal_rad):
    """Time for a turn the short way around."""
    return abs(math.remainder(goal_rad - start_rad, math.tau)) / TURN_SPEED_RADPS


def yaw_at(start_rad, goal_rad, elapsed_s):
    """The yaw after some seconds of turning the short way around. After the end it stays at the goal."""
    turn = math.remainder(goal_rad - start_rad, math.tau)
    turned = min(abs(turn), TURN_SPEED_RADPS * max(elapsed_s, 0.0))
    return start_rad + math.copysign(turned, turn)


def longest_silence_s(times_s, begin_s, end_s):
    """Longest time without a report between two moments. The time before the first and after the last one counts too."""
    moments = [begin_s, *(time_s for time_s in times_s if begin_s < time_s < end_s), end_s]
    return max(b - a for a, b in zip(moments, moments[1:], strict=False))


class Settled:
    """Tells when PX4 has found its position: over 3 s it changed by less than 1 cm while the drone stood still.

    PX4 calls its position valid earlier, but after some starts its height still sags by up to 0.2 m for a few seconds.
    """

    TIME_S, CHANGE_M = 3.0, 0.01

    def __init__(self):
        self.heard = []

    def hear(self, now_s, ned):
        self.heard.append((now_s, ned))
        while len(self.heard) > 1 and self.heard[1][0] <= now_s - self.TIME_S:
            self.heard.pop(0)
        if now_s - self.heard[0][0] < self.TIME_S:
            return False
        return all(max(axis) - min(axis) < self.CHANGE_M for axis in zip(*(ned for _, ned in self.heard), strict=True))


class Arrival:
    """Tells when the drone stands at a goal: near it, turned the right way and slow for a whole second.

    One moment is not enough, because the drone swings past a goal and stands still where it turns around.
    """

    NEAR_M, SLOW_MPS, HOLD_S = 0.05, 0.1, 1.0
    NEAR_RAD = 0.175  # M-at-tol-drone-yaw of contracts/executive/lists.json

    def __init__(self, goal, goal_yaw_rad):
        self.goal, self.goal_yaw_rad, self.since_s = goal, goal_yaw_rad, None

    def reached(self, reported_s, place, yaw_rad, speed_mps):
        """Give the time at which PX4 reported the place, not the time of asking. An old report proves no standing."""
        turned = abs(math.remainder(yaw_rad - self.goal_yaw_rad, math.tau)) <= self.NEAR_RAD
        if math.dist(place, self.goal) > self.NEAR_M or not turned or speed_mps > self.SLOW_MPS:
            self.since_s = None
            return False
        if self.since_s is None:
            self.since_s = reported_s
        return reported_s - self.since_s >= self.HOLD_S - 1e-9


class StartFrame:
    """Turns places in the room into PX4's north, east, down, from where the drone stood at the start.

    PX4 counts from an origin of its own tracking. What we know is the place in the room where the drone starts.
    """

    def __init__(self, room_place, room_yaw, ned, ned_yaw):
        self.room_place, self.ned = room_place, ned
        self.turn = ned_yaw + room_yaw  # heading of the room's x axis in PX4's frame, clockwise
        self.cos, self.sin = math.cos(self.turn), math.sin(self.turn)

    def to_ned(self, place):
        x, y, z = (a - b for a, b in zip(place, self.room_place, strict=True))
        return (self.ned[0] + x * self.cos + y * self.sin, self.ned[1] + x * self.sin - y * self.cos, self.ned[2] - z)

    def to_room(self, ned):
        north, east, down = (a - b for a, b in zip(ned, self.ned, strict=True))
        x, y = north * self.cos + east * self.sin, north * self.sin - east * self.cos
        return self.room_place[0] + x, self.room_place[1] + y, self.room_place[2] - down

    def to_ned_yaw(self, room_yaw):
        """PX4's heading grows to the right, the yaw in the room to the left."""
        return math.remainder(self.turn - room_yaw, math.tau)

    def to_room_yaw(self, ned_yaw):
        return math.remainder(self.turn - ned_yaw, math.tau)
