# Rover practice

The rover in Gazebo, alone in a small world with one red box and a block as high as the mule's deck.

- `ros2 launch hive_sim_rover bench.launch.py` opens it with a window, `gui:=false` without one.
- `hive_sim_rover/rover.py` drives the rover and moves arm and gripper over the same topics and actions as on the real robot.

## Tests

`tools/test-ros.sh hive_sim_rover`

They start Gazebo without a window, one simulation at a time. They use the ROS domains 88 to 94.
