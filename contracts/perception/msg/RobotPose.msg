# Where one robot is, and how sure that is.
# For example rover-01.
string robot_id
# Its base_link in the common frame.
PoseInHive pose
# List perception:frame_state.
string state
# Sensor time the pose belongs to.
builtin_interfaces/Time captured_at
# Sensor time of the last match with the map. Between matches only its own odometry counts.
builtin_interfaces/Time corrected_at
# Goes up by 1 when the correction jumps. Data placed with another number must be placed again.
uint32 frame_version
# Log entry of this place in the world store, for example o621. A proof cites it.
# Empty on /hive/world/robot_poses: the frame keeper does not know it. The store fills it in its answers.
string observation_id
