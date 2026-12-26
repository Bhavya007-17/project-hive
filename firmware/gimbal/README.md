# Gimbal firmware

Runs on a Raspberry Pi Pico 2 on the drone. Two servos keep the down camera level. A motion sensor on the camera's plate measures where the camera really points.

PX4 can only report the angle it asked a servo for, not the angle the camera has. Hive needs the real one to know which piece of floor a picture shows. That is why the gimbal has its own small controller.

- **Sensor:** BNO085 on the camera plate. **Servos:** two small servos on their own 5 V supply.
- **Talks to:** the drone's Raspberry Pi 5 over USB.

## What it must do

- Keep the camera pointing straight down while the drone tilts.
- Send the measured angle with a time stamp.
- Hold the middle position and say so when the sensor is silent.

## What is here already

First we figure out what to write, see [`TASK.md`](TASK.md). That goes into `plan.md` in this folder.

A frame that builds: the pin table in `include/pins.h`, one rule in `lib/rules` with its test in `test/test_rules`, and a `src/main.cpp` that sends no pulse. Everything that decides something goes into `lib/`, without a board call. Everything that touches a pin stays in `src/`.

## Test

`pio test -e native` runs the control loop against a model of the servos. `pio run` builds for the board.
