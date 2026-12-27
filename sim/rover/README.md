# Rover practice

The rover in Gazebo, alone in a small world with one red box and a block as high as the mule's deck.

- `ros2 launch hive_sim_rover bench.launch.py` opens it with a window, `gui:=false` without one.
- `hive_sim_rover/rover.py` drives the rover and moves arm and gripper over the same topics and actions as on the real robot.
- `hive_sim_rover/planned_arm.py` lets MoveIt plan each arm motion, checks the whole path and then runs exactly this path.
- `hive_sim_rover/arm_geometry.py` works out the joints for a reach and a height. It refuses a reach over 411 mm and an elbow outside 97 to 150 degrees.

## Tests

`tools/test-ros.sh hive_sim_rover`

They start Gazebo without a window, one simulation at a time. They use the ROS domains 88 to 94: 88 driving and gripper, 89 sensors, 91 planned arm.
