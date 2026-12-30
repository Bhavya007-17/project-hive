# Rover model

One model for the real rover and the simulation: `urdf/rover.urdf.xacro`. The switch `sim:=true` swaps the motor plug-ins and adds `urdf/simulation.xacro` with the simulated sensors. The simulated jaws also have no lower limit, because Gazebo places the rover with all joints at 0 and would throw them out of a forbidden place. The planner keeps the limit. Nothing else changes.

All sizes are named values at the top of the file. Each one is marked:

- `CAD`: replace it when the CAD is final, about January 18.
- `MEASURE`: measure it on the real rover.
- `GUESS`: nobody wrote this number down. Replace it by CAD or a measurement.

## Frames and joints

- `base_link` lies on the floor in the middle of the four wheels.
- The arm is the open [SO-ARM-102](https://github.com/roboninecom/SO-ARM102). Lengths, limits, masses and speeds of its five joints come from the maker's model, commit `3ea4f9c`, and so do the directions: `joint_1` turns the arm (plus is to the right), `joint_2` leans the upper arm (0 is upright, plus is backward), `joint_3` bends the elbow, `joint_4` bends the wrist, `joint_5` rolls the hand.
- With `joint_4` = `joint_2` + `joint_3` and `joint_5` = 0 the jaws are level. No joint turns level jaws to the side.
- `gripper_joint` is the gap between the jaws in meters, 0.056 to 0.141.
- `gripper` is the middle of the grip, 138 mm ahead of `joint_5` (a guess: 6.5 mm stay free behind the box).
- `unilidar_lidar` is the mount face of the LiDAR, where the real driver counts from. The simulated LiDAR counts from `unilidar_eye`, 44.5 mm above it, and labels its cloud so.

## What the guesses mean

- The arm starts folded, over the rover's own deck behind its base. There is no rest for it in the model, the motors hold it. On the real rover it needs one, or it falls when the power goes.
- The LiDAR stands 0.25 m high and 0.15 m left of the arm. Lower or nearer it would see the folded arm. Folded, the wrist camera sticks out 11 mm behind the deck, and a held box 15 mm (worked out from the model). `site/notes/rover.md` wants the folded arm inside the outline of the base.
- The shapes for collisions are plain boxes around the parts. The printed parts and the cables are not in them.

## Test

`tools/test-ros.sh rover_description`

The real motor plug-ins are named in the model, but nothing here has run on real motors. The maker's driver looks for other joint names (`base_to_link1` to `link4_to_link5`, `clamp1`) and ends with an error when the model has none of them. Its jaws travel 0 to 41.5 mm each, so they open to 139 mm, not 141 mm. It sends no effort.
