# Position of the drone for the desktop bus, on /drone_01/odometry at 30 Hz.
# The drone's gateway fills it from the MAVLink message ODOMETRY. Proposed: nav_msgs/Odometry has no reset counter.
nav_msgs/Odometry odometry  # pose in drone_01/odom, speed in drone_01/base_link, ROS axes, both with their error
uint8 reset_counter  # rises when the position jumps to a new origin; the reader must place the drone again
int8 quality  # 0 to 100 percent, 0 = not given, -1 = failed (as in MAVLink)
