"""Shows that the folder is set up. Put your own tests beside this file."""

import foxglove
from foxglove import messages

import hive_map
from hive_common import pages


def test_everything_can_be_imported():
    assert hive_map.__doc__ and foxglove.start_server
    assert messages.SceneUpdate and messages.FrameTransform
    assert (pages.FOLDER / "perception/belief.schema.json").is_file()
