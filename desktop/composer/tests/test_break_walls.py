"""Launch files that get around the limits on what a job may write, or lie about how it ended. Needs gVisor, like
test_sandbox_walls.py, and runs in the same way."""

import pytest
from hive_composer.sandbox.box import JobFailed

from .test_sandbox_walls import BOX, code, nothing_left, ready, run  # noqa: F401

pytestmark = pytest.mark.sandbox


@pytest.mark.parametrize("name", ["hides_output", "many_files"])
def test_the_limit_on_the_output_counts_what_has_no_name_or_no_size(ready, code, name):  # noqa: F811
    with pytest.raises(JobFailed) as wrong:
        run(BOX, code, name)
    assert "unseen" not in str(wrong.value) and "made 5000" not in str(wrong.value)
    assert nothing_left()


def test_folders_in_folders_fail_the_job_and_nothing_else(ready, code):  # noqa: F811
    with pytest.raises(JobFailed) as wrong:
        run(BOX, code, "deep_folders")
    assert wrong.value.why == "output"


def test_robot_code_cannot_say_that_there_is_no_sandbox(ready, code):  # noqa: F811
    """After no_box the reading asks for no other file, so one launch file would keep all others from being expanded."""
    with pytest.raises(JobFailed) as wrong:
        run(BOX, code, "ends_as_no_box")
    assert wrong.value.why == "job"
