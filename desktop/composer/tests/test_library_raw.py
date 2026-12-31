"""The raw layer readers on a made-up tree."""

from hive_composer.library import raw


def write(root, name, text):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def test_message_parts_skip_comments_and_constants(tmp_path):
    write(tmp_path, "toy/package.xml", "<package><name>toy_msgs</name></package>")
    write(tmp_path, "toy/srv/Go.srv", "uint8 FAST=1\nfloat32 speed_mps  # ahead\n---\nbool ok\n")
    [entry] = raw.entries(tmp_path, (raw.interfaces,))
    assert entry["id"] == "toy_msgs/srv/Go"
    assert entry["fields"] == [["float32 speed_mps"], ["bool ok"]]
    assert entry["file"] == "toy/srv/Go.srv"


def test_dds_topics_and_px4_parameters_name_their_line(tmp_path):
    write(
        tmp_path,
        "src/uxrce/dds_topics.yaml",
        "publications:\n\n  - topic: /fmu/out/pose\n    type: px4_msgs::msg::Pose\n",
    )
    write(
        tmp_path,
        "src/m/module.yaml",
        "parameters:\n  - group: M\n    definitions:\n      M_SPEED:\n        type: float\n        unit: m/s\n",
    )
    write(tmp_path, "src/m/params.c", "// x\nPARAM_DEFINE_INT32(M_OLD, 0);\n")
    found = {e["id"]: e for e in raw.entries(tmp_path, (raw.dds_topics, raw.px4_parameters))}
    assert found["px4_dds/fmu/out/pose/publications"]["line"] == 3
    assert found["px4_param/M_SPEED"]["line"] == 4 and found["px4_param/M_SPEED"]["unit"] == "m/s"
    assert found["px4_param/M_OLD"]["line"] == 2


def test_mavlink_messages_and_commands(tmp_path):
    write(
        tmp_path,
        "message_definitions/v1.0/common.xml",
        '<mavlink><enums><enum name="MAV_CMD"><entry value="21" name="MAV_CMD_NAV_LAND"/></enum></enums>\n'
        '<messages><message id="0" name="HEARTBEAT"><field type="uint8_t" name="type">t</field></message>'
        "</messages></mavlink>",
    )
    found = {e["id"]: e for e in raw.entries(tmp_path, (raw.mavlink,))}
    assert found["mavlink/MAV_CMD_NAV_LAND"]["number"] == 21
    assert found["mavlink/HEARTBEAT"]["fields"] == [["uint8_t type"]]


def test_the_committed_layer_names_a_place_for_every_entry():
    loaded = raw.load()
    assert len(loaded) > 500
    assert all(e["repo"] and len(e["commit"]) == 40 and e["file"] and e["line"] >= 1 and e["license"] for e in loaded)
    ids = {e["id"] for e in loaded}
    assert {
        "geometry_msgs/msg/Twist",
        "control_msgs/action/FollowJointTrajectory",
        "nav2_msgs/action/NavigateToPose",
        "px4_msgs/msg/VehicleCommand",
        "mavlink/HEARTBEAT",
        "controller/diff_drive_controller",
    } <= ids
