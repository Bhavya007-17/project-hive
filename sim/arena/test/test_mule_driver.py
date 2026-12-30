"""When the mule's driver begins and when it gives up, with a made-up filter. No simulation runs here."""

from types import SimpleNamespace

import pytest
from hive_sim_arena.mule import Mule


class Pretend(Mule):
    """Its filter begins at 1.0 s and sends 50 positions a second, but none in the given times."""

    def __init__(self, silent):
        self.silent, self.at_s, self.sent = silent, 0.0, []
        self.place, self.speed, self.position_at = None, (0.0, 0.0), -1.0
        self.commands = SimpleNamespace(get_subscription_count=lambda: 1)
        self.executor_ = SimpleNamespace(spin_once=self.next_position)

    def next_position(self, timeout_sec):
        self.at_s += 0.02
        if self.at_s >= 1.0 and not any(begin <= self.at_s <= end for begin, end in self.silent):
            self.place, self.position_at = (0.0, 0.0, 0.0), self.at_s

    def now(self):
        return self.at_s

    def command(self, speed_mps, turn_radps):
        self.sent.append((self.at_s, speed_mps))

    def drive_for(self, duration_s):
        end_s = self.at_s + duration_s
        self.steer(lambda: (0.1, 0.0) if self.at_s < end_s else None)


@pytest.mark.parametrize("silent", [(1.01, 1.55), (2.0, 2.54)])
def test_the_skips_after_a_start_do_not_end_the_drive(silent):
    mule = Pretend([silent])
    mule.wait_until_ready()
    mule.drive_for(3.0)
    assert mule.sent[-1][1] == 0


def test_a_filter_that_falls_silent_ends_the_drive():
    mule = Pretend([(5.0, 99.0)])
    mule.wait_until_ready()
    with pytest.raises(RuntimeError, match="no fresh position"):
        mule.drive_for(10.0)
    assert mule.at_s == pytest.approx(5.5, abs=0.1)
