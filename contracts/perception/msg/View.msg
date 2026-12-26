# One kept picture. The file is on the desktop, so only its path travels.
# For example p204.
string picture_id
# The watch that asked for it. Empty for other pictures.
string watch_id
# Robot that took it.
string robot_id
# Stream name in that robot's package.
string stream
# List perception:camera_kind. A reader never asks a mono picture for color.
string camera_kind
# List perception:keyframe_reason.
string reason
# When it was taken.
builtin_interfaces/Time captured_at
# Camera in the common frame at that moment, in metres.
geometry_msgs/Pose camera_pose
# The map that pose belongs to.
string map_session
# Path inside the mission folder, for example pictures/p204.jpg.
string file
# Depth picture of the same moment. Empty when there is none.
string depth_file
# Objects, robots and zones that lie in the picture.
string[] shows
