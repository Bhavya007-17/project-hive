# A pose in the common frame "hive": the ROS 2 form of hive.pose/v1. NaN means not known.
# The map this pose belongs to. Empty: the map of the open mission.
string map_session
# Forward from the home base origin.
float64 x_m
# Left of the home base origin.
float64 y_m
# Up from the floor.
float64 z_m
# Heading, counted from the x direction towards y.
float64 yaw_rad
# Error along x, one standard deviation.
float64 sigma_x_m
# Error along y, one standard deviation.
float64 sigma_y_m
# Error in height, one standard deviation.
float64 sigma_z_m
# Error of the heading, one standard deviation.
float64 sigma_yaw_rad
