"""A frame that the robot's own code broadcasts has a place on the robot, so it contradicts nothing."""

import os

import pytest

from hive_composer.describe import disagree

from .test_break_parse import facts_of

pytestmark = pytest.mark.skipif(not os.environ.get("BETTERLEAKS"), reason="BETTERLEAKS is not set: the programs were NOT read")

URDF = '<robot name="own">\n<link name="base_link"/>\n</robot>\n'
PYTHON = """from geometry_msgs.msg import TransformStamped
from rclpy.node import Node
from sensor_msgs.msg import Image


class Camera(Node):
    def __init__(self):
        super().__init__('camera')
        self.out = self.create_publisher(Image, 'image', 10)
%s
    def tick(self):
        image = Image()
        image.header.frame_id = %s
        self.out.publish(image)
        t = TransformStamped()
        t.header.frame_id = 'base_link'
%s
"""
CPP = """#include <sensor_msgs/msg/image.hpp>
static const char * const LENS = "lens";
void Own::start() {
  out_ = this->create_publisher<sensor_msgs::msg::Image>("image", 10);
}
void Own::tick() {
  image.header.frame_id = "lens";
  out_->publish(image);
  geometry_msgs::msg::TransformStamped t;
  t.header.frame_id = base_;
%s
}
"""


def python(body, frame="'lens'", first=""):
    shifted = ["".join(f"        {line}\n" for line in part.splitlines()) for part in (first, body)]
    return {"own/own/camera.py": PYTHON % (shifted[0], frame, shifted[1])}


def read(files, tmp_path):
    """The facts, the frame entry (a fact or a question), and the frames that contradict the model."""
    facts = facts_of({"own/urdf/own.urdf": URDF, **files}, tmp_path)
    frame, = (one for one in [*facts["facts"], *facts["unclear"]] if one["id"].endswith("_frame.frame"))
    return facts, frame, [one for one in disagree.gaps(facts) if one["id"].endswith(".frame")]


@pytest.mark.parametrize("files, parent", [
    (python("t.child_frame_id = 'lens'\nself.tf.sendTransform(t)"), "base_link"),
    (python("t.child_frame_id = 'mast'\nself.tf.sendTransform(t)\nt.child_frame_id = 'lens'\nself.tf.sendTransform([t])"), "base_link"),
    (python("self.tf.sendTransform(self.t)", first="self.t.child_frame_id = 'lens'"), "{self.t.header.frame_id}"),
    ({"own/src/own.cpp": CPP % '  t.child_frame_id = "lens";\n  tf_->sendTransform(t);'}, "{base_}"),
    ({"own/src/own.cpp": CPP % "  t.child_frame_id = LENS;\n  tf_.sendTransform({other, t});"}, "{base_}"),
    ({"own/src/own.cpp": CPP % '  p->child_frame_id = "lens";\n  p->header.frame_id = "base_link";\n  tf_->sendTransform(*p);'}, "base_link"),
])
def test_a_frame_that_the_code_broadcasts_is_no_conflict_and_both_lines_are_its_source(tmp_path, files, parent):
    _, frame, conflicts = read(files, tmp_path)
    assert not conflicts and frame["parent"] == parent
    assert "frame_id" in frame["sources"][0]["quote"] and "sendTransform" in frame["sources"][1]["quote"]


@pytest.mark.parametrize("body", [
    "t.child_frame_id = 'mast'\nself.tf.sendTransform(t)",
    "t.child_frame_id = 'lens'",
    "t.child_frame_id = 'lens'\n# self.tf.sendTransform(t)",
    "t.child_frame_id = 'mast'\nself.tf.sendTransform(t)\nt.child_frame_id = 'lens'",
    "t.child_frame_id = self.side + '_lens'\nself.tf.sendTransform(t)",
    "t.child_frame_id = 'left_'\nt.child_frame_id += 'lens'\nself.tf.sendTransform(t)",
    "t.child_frame_id = self.side\nt.child_frame_id += 'lens'\nself.tf.sendTransform(t)",
    "if self.broadcast:\n    t.child_frame_id = 'lens'\n    self.tf.sendTransform(t)",
    "t.child_frame_id = 'mast'\nif self.front:\n    t.child_frame_id = 'lens'\nself.tf.sendTransform(t)",
    "if not self.broadcast:\n    return\nt.child_frame_id = 'lens'\nself.tf.sendTransform(t)",
])
def test_a_broadcast_of_another_frame_or_one_that_may_not_happen_leaves_the_conflict(tmp_path, body):
    _, frame, conflicts = read(python(body), tmp_path)
    assert len(conflicts) == 1 and "parent" not in frame and len(frame["sources"]) == 1


def test_a_frame_that_is_built_at_run_time_stays_a_question_also_when_the_code_broadcasts_it(tmp_path):
    body = "t.child_frame_id = self.frame\nself.tf.sendTransform(t)"
    facts, frame, conflicts = read(python(body, frame="self.frame"), tmp_path)
    assert frame in facts["unclear"] and frame["parent"] == "base_link" and not conflicts
    _, frame, _ = read(python(body, frame="self.other"), tmp_path / "other")
    assert "parent" not in frame
