"""Shows that the folder is set up. Put your own tests beside this file."""

import cv2
import numpy as np
import open3d

import hive_filters
from hive_common import pages


def test_everything_can_be_imported():
    red = np.uint8([[[0, 0, 255]]])  # OpenCV orders colors blue, green, red
    assert cv2.cvtColor(red, cv2.COLOR_BGR2HSV).tolist() == [[[0, 255, 255]]]
    assert len(open3d.geometry.PointCloud(open3d.utility.Vector3dVector(np.zeros((3, 3)))).points) == 3
    assert hive_filters.__doc__
    assert (pages.FOLDER / "perception/observation.schema.json").is_file()
