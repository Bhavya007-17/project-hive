# One thing Hive believes, with who saw it and when. The ROS 2 form of hive.belief/v1.
# What it is about, for example box_17.
string subject
# List perception:property. Empty when this is a relation.
string property
# List perception:relation. Empty when this is a property.
string relation
# The word for a property (red), or the other thing of a relation (mule-01/deck). Empty for pose and size.
string value
# List perception:belief_state. A proof takes only "observed".
string state
# From 0 to 1.
float32 confidence
# When the newest supporting sensor data was taken.
builtin_interfaces/Time captured_at
# Age of that data at the moment of the answer.
float32 age_s
# Robots whose sensors support it.
string[] seen_by
# Observations it rests on, newest first. A proof names them.
string[] observation_ids
# Rule and version that made it, for example carried_on@1.
string derived_by
