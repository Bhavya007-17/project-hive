"""A launch file may import an action under another name. Found by library in the recheck of T03."""

from hive_composer.read import parse

HEAD = "from launch import LaunchDescription\nfrom launch.actions import GroupAction\n"
NODE = "(package='own', executable='drive', name='drive')"


def launch(tmp_path, imports, body):
    (tmp_path / "package.xml").write_text('<package format="3"><name>own</name></package>', "utf-8")
    text = f"{HEAD}{imports}\ndef generate_launch_description():\n    return LaunchDescription([{body}])\n"
    (tmp_path / "a.launch.py").write_text(text, "utf-8")
    return parse.read_folder(tmp_path).launch


def test_a_group_namespace_under_another_name_is_not_dropped(tmp_path):
    (node,) = launch(
        tmp_path,
        "from launch_ros.actions import Node, PushRosNamespace as Push",
        f"GroupAction([Push('left'), Node{NODE}])",
    )
    assert node.namespace.strip("/") == "left" or node.group


def test_a_node_under_another_name_is_not_lost(tmp_path):
    assert len(launch(tmp_path, "from launch_ros.actions import Node as RosNode", f"RosNode{NODE}")) == 1
