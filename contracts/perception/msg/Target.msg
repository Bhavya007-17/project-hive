# Something to look at, reach or stand beside.
# Object, robot part or zone, for example box_17 or mule-01/deck.
string name
# False: use its pose and size from the world store. True: use the pose and size below.
bool elsewhere
# Where it will be. Used for things that have not moved there yet, such as the mule's deck.
PoseInHive pose
# Size along its own x. Used when elsewhere is true.
float32 length_m
# Size along its own y. Used when elsewhere is true.
float32 width_m
# Height. Used when elsewhere is true.
float32 height_m
