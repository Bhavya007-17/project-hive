# One named area on the floor or in the air.
# For example home_base or home_base.slot_rover.
string name
# List perception:zone_type.
string zone_type
# List perception:zone_source.
string source
# Margin that made the outline larger. Empty when none did.
string margin_id
# Robot this slot or keep-out belongs to. Empty for a shared zone.
string robot_id
# Outline in the common frame, counter-clockwise, in metres. z is not used.
geometry_msgs/Point32[] corners
# Lower end. 0 for a floor zone.
float32 z_min_m
# Upper end. Only the drone reads it.
float32 z_max_m
