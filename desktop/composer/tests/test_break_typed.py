"""More places where a person can type a password that also stands in the code. The password is made up."""

import pytest

from .service.test_main import linux, needs_filter
from .test_break_password_whole import PASSWORD, PLANTED, Whole

pytestmark = [linux, needs_filter]


def firmware(**typed):
    return lambda said: said.update(firmware=said["firmware"] | typed)  # a new one: the made-up robots share theirs


TYPED = {
    "the version of the firmware": firmware(version=PASSWORD),
    "a word behind the version": firmware(version=f"1.18.0 {PASSWORD}"),
    "the board": firmware(build_target=f"px4_{PASSWORD}"),
    "the airframe": firmware(airframe=f"4001 {PASSWORD}"),
    "the name of the person": lambda said: said.update(by=PASSWORD),
    "the command entry": lambda said: said.update(command_entry=f"/fmu/in/{PASSWORD}"),
}


@pytest.mark.parametrize("place", TYPED)
def test_what_a_person_typed_goes_into_no_output(tmp_path, place):
    whole = Whole(tmp_path, "gray_camera_drone", PLANTED)
    with whole.running():
        run = whole.read(TYPED[place])
        assert {name for name in whole.everything() if not name.startswith("composer.sqlite")} == {"runs/c1/order.json"}
        assert run["state"] == "reviewing", (run, whole.log.read_text())
