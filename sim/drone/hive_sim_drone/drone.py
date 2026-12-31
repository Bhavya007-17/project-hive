"""Numbers of the drone that the launch file and the flights share. The model in drone_description must agree (tested)."""

NAME = "drone_01"

HEIGHT_ON_GROUND_M = 0.134  # base_link above the floor when the drone stands on its feet

WORK_HEIGHT_M = 2.25  # base_link above the floor
SPEED_ACROSS_MPS = 0.8  # guess, from task s9: the drone never flies faster. PX4's own limits are 1.0 and 0.5
# The goal that the drone follows sets off at once, and the drone gets about 15 % faster than the goal to catch up.
# Measured: 0.92 m/s after a goal at 0.8 m/s, 0.80 at 0.7, 0.78 at 0.68.
GOAL_SPEED_ACROSS_MPS = 0.68
SPEED_UP_DOWN_MPS = 0.4  # from task s9, as a limit too
GOAL_SPEED_UP_DOWN_MPS = 0.34  # slower than the limit for the same reason
TURN_SPEED_RADPS = 0.5  # guess: half of what PX4 allows itself in its own flight modes (MPC_YAWRAUTO_MAX, 60 degrees/s)
