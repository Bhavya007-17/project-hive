# Arm firmware

Runs on a Teensy 4.1 in the rover. It moves the three large joints J1 to J3 with stepper motors, reads an absolute encoder at each of them, and stops and locks when commands stop.

- **Starts from:** the Teensy firmware of [ar4_ros_driver](https://github.com/Annin-Robotics/ar4_ros_driver) (MIT).
- **Talks to:** the rover's computer over USB.
- **Not here:** the wrist joint J4 and the gripper. They are two bus servos on their own data line and use [feetech_ros2_driver](https://github.com/ros-physical-ai/feetech_ros2_driver) main branch (BSD-3-Clause).

## What it must do

- Know its pose at power-up from the encoders. No homing drive.
- Stop within 0.2 s when commands stop, and stay stopped until it is enabled again. The worm gears of J2 and J3 hold the arm.

## What is here already

First we figure out what to write, see [`TASK.md`](TASK.md). That goes into `plan.md` in this folder.

A frame that builds: the pin table in `include/pins.h`, one rule in `lib/rules` with its test in `test/test_rules`, and a `src/main.cpp` that sends no step. Everything that decides something goes into `lib/`, without a board call. Everything that touches a pin stays in `src/`.

## Test

`pio test -e native` runs the logic on a laptop. `pio run` builds for the board.
