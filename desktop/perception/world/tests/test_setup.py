"""Shows that the folder is set up. Put your own tests beside this file."""

import sqlite3

import numpy as np

import hive_world
from hive_common import pages


def test_everything_can_be_imported():
    assert hive_world.__doc__ and sqlite3.connect(":memory:")
    assert np.__version__.startswith("1.")  # ROS 2 Jazzy is built for numpy 1
    assert (pages.FOLDER / "perception/observation.schema.json").is_file()
