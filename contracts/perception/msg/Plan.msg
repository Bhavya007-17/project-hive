# A path or a claimed spot that the Executive writes down before a robot moves. It is never a fact.
# Made by the Executive, never used twice. The same id again changes the state only.
string plan_id
# List perception:plan_kind.
string kind
# List perception:plan_state.
string state
# The robot that will move or stand there. While its path is active, it is the robot that moves.
string robot_id
# Task it belongs to, for example t4.
string task_id
# The spot, or the points of the path in order.
PoseInHive[] poses
# Half the width to keep free along the path: the robot's outline plus its margin.
float32 half_width_m
# Lower end of the space it needs. 0 for ground robots.
float32 z_min_m
# Upper end of the space it needs.
float32 z_max_m
# On the desktop's steady clock. After this it counts as expired.
float64 valid_until_mono_s
# Older plan this one replaces. Empty when none.
string replaces
