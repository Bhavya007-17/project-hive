import importlib.util
from pathlib import Path

import pytest
from launch import LaunchContext
from launch.actions import DeclareLaunchArgument

FILE = Path(__file__).parents[1] / "launch" / "flight.launch.py"


@pytest.fixture
def gui():
    spec = importlib.util.spec_from_file_location("flight_launch", FILE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    parts = module.generate_launch_description().entities
    return next(part for part in parts if isinstance(part, DeclareLaunchArgument) and part.name == "gui")


@pytest.mark.parametrize("value", ["true", "false"])
def test_window_or_no_window(gui, value):
    context = LaunchContext()
    context.launch_configurations["gui"] = value
    gui.execute(context)


@pytest.mark.parametrize("value", ["ture", "1", ""])
def test_a_typing_error_does_not_mean_no_window(gui, value):
    context = LaunchContext()
    context.launch_configurations["gui"] = value
    with pytest.raises(RuntimeError, match="gui"):
        gui.execute(context)
