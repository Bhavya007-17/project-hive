# Rover start

`ros2 launch rover_bringup rover.launch.py` starts all programs of the rover. `sim:=true` swaps the motor plug-ins for simulated ones and the sensor drivers for bridges to Gazebo. The launch file that owns the world starts Gazebo and the bridge for `/clock`.

| Argument | Meaning | Default |
|---|---|---|
| `sim` | `true`: simulation, `false`: the real rover | `false` |
| `domain` | ROS domain of the rover's programs. In the simulation the Gazebo server runs in the same one, because the simulated controllers live in the server | `11` |
| `x`, `y`, `yaw` | start place in the simulation | `0.0`, `0.5`, `0.0` |

- `config/controllers.yaml`: wheels, arm and gripper. `max_deceleration_reverse` must stay: without it the wheels stood still only 1.09 s after the last command when driving backward at 0.3 m/s. Backward is now limited to 0.1 m/s, because the LiDAR sees nothing near the floor behind the rover. `tf_frame_prefix_enable: false` must stay too: without it the wheel odometry names its frames `rover_01/rover_01/...`, and the position filter ignores it without a word.
- `config/driving.yaml`: the way of a motion command, and the position filter.
  - `autonomous/cmd_vel` goes through twist_mux (`cmd_vel_mux`) and the collision monitor to `diff_drive_controller/cmd_vel`. The monitor stops the rover when something is in the zone in front, slows it down before that, and stops it when the LiDAR data is older than 0.5 s.
  - `cloud_filter` takes the points on the rover itself out of `unilidar/cloud`, because the LiDAR sees the folded arm. The result is `unilidar/cloud_filtered`, for the collision monitor only.
  - `position_filter` takes the speed from the wheels and the turning rate from the motion sensor, and writes `odometry/filtered` and the frame `rover_01/odom`. No compass.
  - The zones fit the rover with the arm folded. `test/test_settings.py` compares them with the model.
- `config/bridge.yaml` and `scripts/gray_picture`, simulation only: Gazebo's sensors on the topics of the real drivers. The gray picture is made from a color one, because Gazebo's own gray format takes only the red channel.

`ros2 launch rover_bringup arm_planner.launch.py` starts MoveIt for arm and gripper, on the desktop and not on the rover. `config/rover.srdf` names the parts that may touch, `config/arm_planner.yaml` the planners. The arm makes straight joint motions only. MoveIt knows the limits of each joint but not the range of the elbow (97 to 150 degrees between upper arm and forearm), so the caller has to check the planned path, as `sim/rover/hive_sim_rover/planned_arm.py` does.

`sim:=false` was never run. The motor drivers, the motion sensor of the wheel board (`RosbotImuSensor`, set up like the mule's) and the sensor drivers belong to other tasks.
