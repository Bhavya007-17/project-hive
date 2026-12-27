# Rover start

`ros2 launch rover_bringup rover.launch.py` starts all programs of the rover. `sim:=true` swaps the motor plug-ins for simulated ones and the sensor drivers for bridges to Gazebo. The launch file that owns the world starts Gazebo and the bridge for `/clock`.

| Argument | Meaning | Default |
|---|---|---|
| `sim` | `true`: simulation, `false`: the real rover | `false` |
| `domain` | ROS domain of the rover's programs. In the simulation the Gazebo server runs in the same one, because the simulated controllers live in the server | `11` |
| `x`, `y`, `yaw` | start place in the simulation | `0.0`, `0.5`, `0.0` |

- `config/controllers.yaml`: wheels, arm and gripper. `max_deceleration_reverse` must stay: without it the wheels stood still only 1.09 s after the last command when driving backward.
- `config/twist_mux.yaml`: the one input `autonomous/cmd_vel`.
- `config/bridge.yaml` and `scripts/gray_picture`, simulation only: Gazebo's sensors on the topics of the real drivers. The gray picture is made from a color one, because Gazebo's own gray format takes only the red channel.

`ros2 launch rover_bringup arm_planner.launch.py` starts MoveIt for arm and gripper, on the desktop and not on the rover. `config/rover.srdf` names the parts that may touch, `config/arm_planner.yaml` the planners. The arm makes straight joint motions only. MoveIt knows the limits of each joint but not the range of the elbow (97 to 150 degrees between upper arm and forearm), so the caller has to check the planned path, as `sim/rover/hive_sim_rover/planned_arm.py` does.

`sim:=false` was never run. The motor drivers, the motion sensor of the wheel board (`RosbotImuSensor`, set up like the mule's) and the sensor drivers belong to other tasks.
