"""A condition on the action around a node decides about the node. Written by the matcher: a node without `hangs_on` counts as
surely started, and a skill may be granted on it."""

import pytest
from hive_composer.read import pipeline

import hive_models.clean_copy

PACKAGE = """<package format="3"><name>own</name><version>1.0.0</version><description>x</description>
<maintainer email="nobody@example.org">x</maintainer><license>MIT</license></package>
"""
LAUNCH = """from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, GroupAction, IncludeLaunchDescription, TimerAction
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import ComposableNodeContainer, LoadComposableNodes, Node
from launch_ros.descriptions import ComposableNode

def generate_launch_description():
    inner = {inner}
    return LaunchDescription([DeclareLaunchArgument("sim"), {outer}])
"""
IF = 'condition=IfCondition(LaunchConfiguration("sim"))'
NODE = 'Node(package="own", executable="drive", name="drive")'
PART = 'ComposableNode(package="own", plugin="own::Drive", name="drive")'
INCLUDE = 'IncludeLaunchDescription(PythonLaunchDescriptionSource("launch/part.launch.py"))'
CONTAINER = 'ComposableNodeContainer(package="rclcpp_components", executable="component_container", name="box", namespace="", '


@pytest.fixture
def launched(tmp_path, monkeypatch):
    """What the launch file starts. `inner` is a variable of the launch file."""
    monkeypatch.setattr(hive_models.clean_copy, "scan", lambda program, folder: [])

    def nodes(outer, inner=None):
        def fetch(repo, commit, folder):
            (folder / "launch").mkdir(parents=True)
            (folder / "package.xml").write_text(PACKAGE)
            (folder / "launch" / "up.launch.py").write_text(LAUNCH.format(inner=inner, outer=outer))

        message = {"schema": "hive.intake/v1", "robot_id": "rover-01", "not_provided": ["deploy_config"], "by": "Tester",
                   "inputs": [{"kind": "code", "repo": "https://example.org/made-up/r", "commit": "1" * 40, "path": "."}]}
        return pipeline.read(message, tmp_path, "betterleaks", "Made Up", fetcher=fetch).facts["launch_nodes"]
    return nodes


@pytest.mark.parametrize("outer, inner", [
    (f"GroupAction([{NODE}], {IF})", None),
    (f"GroupAction({IF}, actions=[{NODE}])", None),
    (f"GroupAction([inner], {IF})", NODE),
    (f"GroupAction([GroupAction([{NODE}])], {IF})", None),
    (f"TimerAction(period=2.0, actions=[{NODE}], {IF})", None),
    (f"GroupAction([{INCLUDE}], {IF})", None),
    (f'LoadComposableNodes(target_container="box", composable_node_descriptions=[{PART}], {IF})', None),
    (f"{CONTAINER}composable_node_descriptions=[{PART}], {IF})", None),
    (f"{CONTAINER}composable_node_descriptions=[inner], {IF})", PART)])
def test_what_stands_in_a_conditional_action_hangs_on_its_condition(launched, outer, inner):
    found = launched(outer, inner)
    assert found and all(one.get("hangs_on") for one in found), [(one["what"], one.get("hangs_on")) for one in found]


def test_a_group_without_a_condition_changes_nothing(launched):
    assert [one.get("hangs_on") for one in launched(f"GroupAction([{NODE}])")] == [None]
