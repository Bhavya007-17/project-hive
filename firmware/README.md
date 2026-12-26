# Firmware

Code for the small controllers on the robots.

**Nobody writes firmware yet, because the boards aren't here.** By January 19 each folder gets a `plan.md`: what the board has to do, which open firmware we start from, and what's left to write. The code in the folders is just a frame that builds.

| Folder | Board | What it does |
|---|---|---|
| [`wheels/`](wheels/) | Raspberry Pi Pico 2 | Turns speed commands into wheel speeds on the rover and the mule, reads the encoders, brakes and latches when something is wrong |
| [`arm/`](arm/) | Teensy 4.1 | Moves the three large joints J1 to J3 of the rover's arm |
| [`gimbal/`](gimbal/) | Raspberry Pi Pico 2 | Keeps the drone's down camera level and reports its real angle |

The drone's flight controller runs PX4 without changes of ours. Its settings are in [`../robots/drone/`](../robots/drone/).

## Rules

- PlatformIO builds every folder: `pio run` for the board, `pio test -e native` for the tests on your laptop.
- Keep the logic (control loops, limits, latches) in plain C++ without board calls, so the tests run on a laptop.
- Every pin is in one file, `include/pins.h`. The pin table in the README and the wiring drawing say the same.
- No motion after power-up. The board starts stopped and waits for a command to arm.
- When commands stop, the motors stop. The time limit is in the README of the folder.
- Nobody flashes a board that sits in a robot without a person beside it who knows that robot.
