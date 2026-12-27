# Rover start

`ros2 launch rover_bringup rover.launch.py` starts all programs of the rover. `sim:=true` swaps the motor plug-ins for simulated ones and the sensor drivers for bridges to Gazebo. Gazebo itself is started by the launch file that owns the world.

| Argument | Meaning | Default |
|---|---|---|
| `sim` | `true`: simulation, `false`: the real rover | `false` |
| `domain` | ROS domain of the rover's programs | `11` |
| `controller_domain` | ROS domain of the controllers in the simulation | the same as `domain` |
| `x`, `y`, `yaw` | start place in the simulation | `0.0`, `0.5`, `0.0` |

- `config/controllers.yaml`: wheels, arm and gripper. `max_deceleration_reverse` must stay: without it the wheels stood still only 1.09 s after the last command when driving backward.
- `config/twist_mux.yaml`: the one input `autonomous/cmd_vel`.
- `config/bridge.yaml` and `scripts/gray_picture`, simulation only: Gazebo's sensors on the topics of the real drivers. The gray picture is made from a color one, because Gazebo's own gray format takes only the red channel.

Not run yet: `sim:=false`. The three motor drivers and the sensor drivers belong to other tasks.
