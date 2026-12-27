# Wheel firmware

Runs on a Raspberry Pi Pico 2 in the rover and in the mule. It holds the speed of four wheels, sends back wheel speeds and the motion sensor's data, and stops the robot when something is wrong.

- **Starts from:** [linorobot2_hardware](https://github.com/linorobot/linorobot2_hardware), branch `jazzy`, commit 3d18632 (Apache-2.0). The stop and fault logic follows [rosbot-firmware](https://github.com/husarion/rosbot-firmware) 2.5.0 (Apache-2.0).
- **Talks to:** the robot's own computer over USB with micro-ROS.
- **Motors:** four 42PG-775 gear motors with encoders on two Cytron MDD20A drivers, 20 kHz PWM and direction.

## What it must do

- Brake and latch when no command has come for 0.2 s, when a wheel stalls, turns the wrong way or runs too fast, or when the red button is pressed. Keep the cause and send it.
- Leave the latch only on an arm command, and only when the red button is out, the wheels stand still and the last command is zero.

## What is here already

First we plan what to write: https://bhavya007-17.github.io/project-hive/#tasks/e1

A frame that builds: the pin table in `include/pins.h`, one rule in `lib/rules` with its test in `test/test_rules`, and a `src/main.cpp` that keeps every motor off. Everything that decides something goes into `lib/`, without a board call. Everything that touches a pin stays in `src/`.

## Test

`pio test -e native` runs the logic against a model of the motor. `pio run` builds for the board.
