"""Where the drone really is in Gazebo. Only test_hover, test_landings and test_search use this, never a flight script."""

import threading

from hive_sim_arena.true_places import TruePlaces

from hive_sim_drone.drone import NAME


class Truth(TruePlaces):
    """with Truth() as truth: keeps all places of the drone, as the scorer takes them."""

    def __init__(self):
        super().__init__(on_places=self._keep)
        self.track = []  # (time on Gazebo's clock, {name: Place})
        self.arrived = threading.Event()

    def __enter__(self):
        super().__enter__()
        if not self.arrived.wait(20):
            self.__exit__()
            raise RuntimeError(f"Gazebo does not tell where {NAME} is")
        return self

    def _keep(self, at_s, places):
        if NAME in places:
            self.track.append((at_s, {NAME: places[NAME]}))
            self.arrived.set()

    def drone(self):
        """All (time, place) of the drone so far."""
        return [(when, places[NAME]) for when, places in self.track]


def told(checks):
    """The scorer's checks in one line."""
    return "; ".join(f"{check.text}{'' if check.ok else ' <- WRONG: ' + check.name}" for check in checks)
