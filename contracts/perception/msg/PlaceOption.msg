# One place where a robot could stand, hover or turn, and why.
# The robot it is for.
string robot_id
# Stream that would look from there, as named in the robot's package. Empty when nothing has to look.
string stream
# Where to go.
PoseInHive pose
# How far off it may stop and still do the job.
float32 tolerance_m
# How far off the heading may be.
float32 tolerance_yaw_rad
# LiDAR points or picture pixels to expect on each target, in the order of the question.
uint32[] expected
# Distance from its outline to the nearest thing, person or claimed path.
float32 clearance_m
# Length of a free path to it.
float32 path_length_m
# Zones it was tested against.
string[] zones_checked
# One plain sentence, for example: sees the front of box_17 from the side.
string reason
