# Mule start

`ros2 launch mule_bringup mule.launch.py` starts all programs of the mule. `sim:=true` swaps the motor plug-in for a simulated one and the sensor drivers for bridges to Gazebo. Gazebo itself is started by the launch file that owns the world, for example `ros2 launch hive_sim_arena room.launch.py`.

| Argument | Meaning | Default |
|---|---|---|
| `sim` | `true`: simulation, `false`: the real mule | `false` |
| `domain` | ROS domain of the mule's programs | `12` |
| `controller_domain` | ROS domain of the Gazebo server in the simulation, where the controllers run | the same as `domain` |
| `x`, `y`, `yaw` | start place in the simulation | `0.0`, `-0.5`, `0.0` |

- `config/controllers.yaml`: the four wheels. `max_deceleration_reverse` must stay, see the comment there.
- `config/driving.yaml`: the way of a command (`twist_mux`, then `collision_monitor`), the position filter and the filter that takes the mule itself out of the LiDAR scan.
- In the simulation the position filter takes only the turning rate from the motion sensor, not the heading. Gazebo's heading has no error, and our programs never get the simulator's perfect positions.
- `config/to_mule.yaml`, `config/from_mule.yaml`: what `domain_bridge` copies when `controller_domain` is not `domain`.

Run so far: the simulated mule standing still in the room, with all programs in one domain and with the controllers in a domain of their own. Its topics matched `contracts/gateway/topics.json` (`sim/arena/test/test_mule_topics.py`). That test was not run again since it also checks frames and silence.

Not run yet:

- driving, the stop at an obstacle, the stop after the last command, also backward
- `sim:=false`. It needs the wheel board, the LiDAR, and the packages `rosbot_hardware_interfaces` and `rplidar_ros`
