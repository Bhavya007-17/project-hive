# Rover model

One model for the real rover and the simulation: `urdf/rover.urdf.xacro`. The switch `sim:=true` swaps the motor plug-ins and adds `urdf/simulation.xacro` with the simulated sensors. Nothing else changes.

All sizes are named values at the top of the file. Each one is marked:

- `CAD`: replace it when the CAD is final, about January 18.
- `MEASURE`: measure it on the real rover.
- `GUESS`: nobody wrote this number down. Replace it by CAD or a measurement.

## Frames and joints

- `base_link` lies on the floor in the middle of the four wheels.
- `joint_1` turns the turret, `joint_2` leans the upper arm (0 is upright, plus is forward), `joint_4` turns the gripper.
- `joint_3` is the angle of the forearm against the floor (0 is level, plus is down), not against the upper arm. The crank and its rod work that way. `elbow_level_joint` and `wrist_level_joint` are passive and keep the wrist flange level.
- `gripper_joint` is the gap between the jaws in meters.
- `gripper` is the middle of the grip, 120 mm below the wrist flange.
- `unilidar_lidar` is the mount face of the LiDAR, where the real driver counts from. The simulated LiDAR counts from `unilidar_eye`, 44.5 mm above it, and labels its cloud so.

## Test

`tools/test-ros.sh rover_description`

The real motor plug-ins are named in the model, but nothing here has run on real motors.
