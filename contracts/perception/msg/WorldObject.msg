# One object as shared perception knows it now.
# For example box_17.
string name
# List perception:object_class.
string object_class
# Where it is, or was last seen.
PoseInHive pose
# Longest side on the floor. NaN when not measured.
float32 length_m
# Shorter side on the floor. NaN when not measured.
float32 width_m
# Height. NaN when not measured.
float32 height_m
# LiDAR points on it. The floor check asks for at least 30 on each box.
uint32 lidar_points
# Every fact about it: pose, presence, color, relations.
Belief[] beliefs
# Words of the question this object does not fit or that nobody has checked, for example color.
string[] unmet
# Newest picture that shows it. Empty when only LiDAR saw it.
string picture_id
