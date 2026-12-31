# Rover start

`ros2 launch rover_bringup rover.launch.py` starts all programs of the rover. `sim:=true` swaps the motor plug-ins for simulated ones and the sensor drivers for bridges to Gazebo. The launch file that owns the world starts Gazebo and the bridge for `/clock`.

| Argument | Meaning | Default |
|---|---|---|
| `sim` | `true`: simulation, `false`: the real rover | `false` |
| `domain` | ROS domain of the rover's programs. In the simulation the Gazebo server runs in the same one, because the simulated controllers live in the server | `11` |
| `x`, `y`, `yaw` | start place in the simulation | `0.0`, `0.5`, `0.0` |
| `arm_port`, `arm_calibration`, `arm_bridge` | real rover only: serial port of the arm, digest of its calibration, path of the maker's `servo_bridge.cjs`. The arm's driver does not start without them | empty |

- `config/controllers.yaml`: wheels, arm and gripper. `max_deceleration_reverse` must stay: without it the wheels stood still only 1.09 s after the last command when driving backward at 0.3 m/s. Backward is now limited to 0.1 m/s, because the LiDAR sees nothing near the floor behind the rover. `tf_frame_prefix_enable: false` must stay too: without it the wheel odometry names its frames `rover_01/rover_01/...`, and the position filter ignores it without a word.
- `config/driving.yaml`: the way of a motion command, and the position filter.
  - `autonomous/cmd_vel` goes through twist_mux (`cmd_vel_mux`) and the collision monitor to `diff_drive_controller/cmd_vel`. The monitor stops the rover when something is in the zone in front, slows it down before that, and stops it when the LiDAR data is older than 0.5 s.
  - Only in the simulation the collision monitor sends to `cmd_vel_checked`, and `wheel_board` of `hive_sim_arena` passes that on after a re-arm, see [`sim`](../../../sim/README.md#the-wheels-start-locked). So `sim:=true` needs `hive_sim_arena` built. On the real rover the wheel board itself does this, behind the wheel controller.
  - `cloud_filter` takes the points on the rover itself out of `unilidar/cloud`, so that no part of it stops it. The result is `unilidar/cloud_filtered`, for the collision monitor only.
  - `position_filter` takes the speed from the wheels and the turning rate from the motion sensor, and writes `odometry/filtered` and the frame `rover_01/odom`. No compass.
  - The zones fit the rover with the arm folded and nothing in the jaws. `test/test_settings.py` compares them with the model.
- `config/bridge.yaml` and `scripts/gray_picture`, simulation only: Gazebo's sensors on the topics of the real drivers, and the orders of the grip helper to Gazebo (`grip/...`). The gray picture is made from a color one, because Gazebo's own gray format takes only the red channel.
- What the rover's programs send is best effort or reliable as `contracts/gateway/topics.json` says. Two differ: the controllers send `joint_states` and `diff_drive_controller/odom` reliable and have no setting for it.

`ros2 launch rover_bringup arm_planner.launch.py` starts MoveIt for arm and gripper, on the desktop and not on the rover. `config/rover.srdf` names the parts that may touch and the place of the folded arm. `config/arm_planner.yaml` has the planners and the speeds: a tenth of what the arm's maker allows, as `arm.speed_share` in `contracts/package/examples/package--rover-01.json` says. The arm makes straight joint motions only.

`sim:=false` was never run. It does not start the LiDAR and the wrist camera yet, and says so in its log. The motor drivers, the motion sensor of the wheel board (`RosbotImuSensor`, set up like the mule's) and the sensor drivers belong to other tasks.
