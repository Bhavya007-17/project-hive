# Mule start

`ros2 launch mule_bringup mule.launch.py` starts all programs of the mule. `sim:=true` swaps the motor plug-in for a simulated one and the sensor drivers for bridges to Gazebo. Gazebo itself is started by the launch file that owns the world, for example `ros2 launch hive_sim_arena room.launch.py`.

| Argument | Meaning | Default |
|---|---|---|
| `sim` | `true`: simulation, `false`: the real mule | `false` |
| `domain` | ROS domain of the mule's programs | `12` |
| `controller_domain` | ROS domain of the Gazebo server in the simulation, where the controllers run | the same as `domain` |
| `x`, `y`, `yaw` | start place in the simulation | `0.0`, `-0.5`, `0.0` |

- `config/controllers.yaml`: the four wheels. `max_deceleration_reverse`, `tf_frame_prefix_enable` and `position_feedback` must stay, see the comments there. Backward it drives at most 0.1 m/s.
- `config/driving.yaml`: the way of a command (`twist_mux`, then `collision_monitor`), the position filter and the filter that takes the mule itself out of the LiDAR scan.
- Only in the simulation the collision monitor sends to `cmd_vel_checked`, and `wheel_board` of `hive_sim_arena` passes that on to `diff_drive_controller/cmd_vel` after a re-arm, see [`sim`](../../../sim/README.md#the-wheels-start-locked). So `sim:=true` needs `hive_sim_arena` built. On the real mule the wheel board itself does this, behind the wheel controller.
- The position filter takes the speed from the wheels and the turning from the motion sensor. The wheels skid in a turn, so their turning rate stays out.
- In the simulation the position filter takes only the turning rate from the motion sensor, not the heading. Gazebo's heading has no error, and our programs never get the simulator's perfect positions.
- `config/bridge.yaml`, simulation only: Gazebo's motion sensor and LiDAR on the topics of the real drivers.
- `config/to_mule.yaml`, `config/from_mule.yaml`, simulation only: what `domain_bridge` copies when `controller_domain` is not `domain`.
- What the mule's programs send is best effort or reliable as `contracts/gateway/topics.json` says. One differs: `scan_filter` sends `scan` reliable and has no setting for it.

## What was run

| Check | What it shows | State |
|---|---|---|
| `test/test_bringup.py` | what the position filter takes from the wheels and the motion sensor, which side of `sim` uses the sensor's heading, that controller and filter name the same frames, and that description and controller have the same wheels. It reads the settings and starts no program | run |
| `test/test_command_way.py` | `twist_mux` and `collision_monitor` alone, with a pretend clock and pretend scans in ROS domain 82: a near wall and a silent scan stop the mule, and nothing moves it after the last command | run. It reads what comes out of the collision monitor, there are no wheels in it |
| `test/test_zones.py` | the stop zones and the scan filter in `driving.yaml` against the outline of the model, with the margins from `site/notes`. It starts no program | run |

`tools/test-ros.sh mule_bringup` runs these three and starts no simulation.

The simulated mule (`sim:=true`) is tested in `sim`:

| Check | What it shows | State |
|---|---|---|
| `sim/arena/test/test_mule_topics.py` | the topics of the standing mule against `contracts/gateway/topics.json` | run |
| `sim/arena/test/test_wheel_board.py` | it starts locked, drives after a re-arm, and stops and stays locked after `e_stop_trigger` and after the red button | run |
| `sim/arena/test/test_driving.py` | it drives a square, stops after the last command (forward, backward and in a turn) and stops before a wall | run |

Not run yet: `sim:=false`. It needs the wheel board, the LiDAR, and the packages `rosbot_hardware_interfaces` and `rplidar_ros`.
